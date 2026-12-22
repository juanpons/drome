// SPDX-License-Identifier: Apache-2.0

//! drome's use of containerd, through its gRPC API alone (ARCHITECTURE.md, "Starting and
//! restarting drome"): drome runs as an ordinary user in the group `containerd`, and everything
//! that needs root — namespaces, mounts, the rootfs, limits — is in the OCI spec it hands
//! containerd, whose shim applies it. drome's containers live in the namespace `drome`; only
//! `drome tool check --namespace` uses another (FS-954).
use std::collections::HashMap;
use std::path::Path;
use std::time::Duration;

use containerd_api::containers::v1::{self as containers, containers_client::ContainersClient};
use containerd_api::content::v1::{self as content, content_client::ContentClient};
use containerd_api::diff::v1::{self as diff, diff_client::DiffClient};
use containerd_api::images::v1::{self as images, images_client::ImagesClient};
use containerd_api::leases::v1::{self as leases, leases_client::LeasesClient};
use containerd_api::snapshots::v1::{self as snapshots, snapshots_client::SnapshotsClient};
use containerd_api::tasks::v1::{self as tasks, tasks_client::TasksClient};
use containerd_api::types::Descriptor;
pub use containerd_api::types::Mount;
use futures_util::StreamExt;
use hyper_util::rt::TokioIo;
use serde_json::Value;
use tonic::metadata::AsciiMetadataValue;
use tonic::transport::{Channel, Endpoint};
use tonic::{Code, Status};

pub const NAMESPACE: &str = "drome";
pub const SNAPSHOTTER: &str = "overlayfs";
const RUNTIME: &str = "io.containerd.runc.v2";
const SPEC_TYPE: &str = "types.containerd.io/opencontainers/runtime-spec/1/Spec";
const PROCESS_TYPE: &str = "types.containerd.io/opencontainers/runtime-spec/1/Process";

pub type Result<T> = std::result::Result<T, String>;

fn err(what: &str) -> impl Fn(Status) -> String + '_ {
    move |s| format!("containerd: {what}: {:?} {}", s.code(), s.message())
}

fn missing(s: &Status) -> bool {
    s.code() == Code::NotFound
}

/// How many deletions of a unit's task are asked, a second apart, before the unit is given up
/// (FS-980). Fixed, not an option.
pub const TASK_DELETIONS: u32 = 3;

/// What containerd answers when the shim's connection closes under a call.
fn closed() -> Status {
    Status::new(Code::Unknown, "ttrpc: closed")
}

/// A deletion of a unit's task made to fail (the seam "Removals", a test build only): before
/// containerd is asked, or once it has deleted the task.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DeleteFault {
    Before,
    After,
}

/// What sees each deletion of a unit's task that a removal asks.
pub trait TaskDeletions: Send + Sync {
    /// A deletion of `unit`'s task is about to be asked.
    fn asked(&self, _unit: &str) {}
    /// Whether this deletion is to fail, and how.
    fn fault(&self, _unit: &str) -> Option<DeleteFault> {
        None
    }
}

struct NoWatch;
impl TaskDeletions for NoWatch {}

/// The label naming the drome, by its state directory, that made a container, snapshot or lease.
pub const INSTANCE: &str = "drome.instance";
/// The label naming the run of that drome — one process — that made it, so that a start removes
/// what earlier runs left and never what it is making itself (OQ-20).
pub const RUN: &str = "drome.run";

/// This process's run, made at random once.
/// The label of a layer's extraction that names its drome's liveness socket (FS-865).
pub const ALIVE: &str = "drome.alive";

/// How long a drome is gone before another takes over the unpack it left (FS-865).
const TAKE_OVER_AFTER: Duration = Duration::from_secs(60);

/// How long a lease lasts that nothing deletes.
const LEASE: Duration = Duration::from_secs(3600);

/// This process's liveness name, once it listens there: a Unix socket in the abstract namespace,
/// `drome-alive-<run>`, which exists for as long as the process does and no longer, however the
/// process ends. Nothing is served on it: a connection is accepted and closed. None where it
/// could not be bound; this drome's extractions then carry no name, and are waited for as those
/// of a build before FS-865 are.
fn alive_name() -> Option<&'static str> {
    use std::os::linux::net::SocketAddrExt;
    static NAME: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    NAME.get_or_init(|| {
        let name = format!("drome-alive-{}", run());
        let addr = std::os::unix::net::SocketAddr::from_abstract_name(name.as_bytes()).ok()?;
        let listener = std::os::unix::net::UnixListener::bind_addr(&addr).ok()?;
        std::thread::Builder::new()
            .name("drome-alive".into())
            .spawn(move || {
                for stream in listener.incoming() {
                    drop(stream);
                }
            })
            .ok()?;
        Some(name)
    })
    .as_deref()
}

/// Whether the drome whose liveness name is `name` lives: its socket takes a connection. Only a
/// refused connection says it is gone; any other failure leaves it alive, and its unpack waited
/// for.
fn alive(name: &str) -> bool {
    use std::os::linux::net::SocketAddrExt;
    let Ok(addr) = std::os::unix::net::SocketAddr::from_abstract_name(name.as_bytes()) else { return true };
    match std::os::unix::net::UnixStream::connect_addr(&addr) {
        Ok(_) => true,
        Err(e) => e.kind() != std::io::ErrorKind::ConnectionRefused,
    }
}

pub fn run() -> &'static str {
    static RUN_ID: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    RUN_ID.get_or_init(|| format!("{:016x}", rand::random::<u64>()))
}

#[derive(Clone)]
pub struct Containerd {
    channel: Channel,
    /// containerd's namespace, which every request names: `NAMESPACE` but for `in_namespace`.
    namespace: AsciiMetadataValue,
    lease: Option<String>,
    /// Whether `lease` alone keeps the layers this client unpacks, until `release`
    /// (`leaving_nothing`).
    leaves_nothing: bool,
    /// `INSTANCE` and `RUN`, for every lease and unit snapshot it makes, once drome names itself.
    owner: HashMap<String, String>,
}

/// An image, resolved to what a unit's rootfs is made from.
#[derive(Clone, Debug)]
pub struct Image {
    pub name: String,
    /// The digest of its manifest for this host's platform, as `units()` reports it.
    pub digest: String,
    /// The chain id of its top layer: the snapshot a unit's rootfs is prepared from.
    pub chain_id: String,
    pub config: Value,
}

impl Containerd {
    pub async fn connect(address: &Path) -> Result<Containerd> {
        let path = address.to_path_buf();
        let channel = Endpoint::try_from("http://containerd")
            .unwrap()
            .connect_with_connector(tower::service_fn(move |_| {
                let path = path.clone();
                async move { Ok::<_, std::io::Error>(TokioIo::new(tokio::net::UnixStream::connect(path).await?)) }
            }))
            .await
            .map_err(|e| format!("containerd is not reachable at {}: {e}", address.display()))?;
        Ok(Containerd::on(channel))
    }

    fn on(channel: Channel) -> Containerd {
        Containerd { channel, namespace: AsciiMetadataValue::from_static(NAMESPACE), lease: None, leaves_nothing: false, owner: HashMap::new() }
    }

    /// The client of containerd's namespace `name`, in place of `NAMESPACE`.
    pub fn in_namespace(mut self, name: &str) -> Result<Containerd> {
        self.namespace = name.parse().map_err(|_| format!("{name:?} cannot name a namespace of containerd"))?;
        Ok(self)
    }

    /// The client that uses `image` and leaves nothing of its own in its namespace (FS-954): it
    /// holds one lease until `release`, and that lease alone keeps the layers it unpacks, which
    /// the image's config is not made to name. The image is looked for first, since a lease
    /// would make a namespace that does not exist.
    ///
    /// Of a process killed before `release`, the lease expires, and containerd then collects the
    /// layers nothing else keeps. A unit it had started is not collected, and keeps its layers,
    /// until someone removes its container.
    pub async fn leaving_nothing(self, image: &str) -> Result<Containerd> {
        self.leaving_nothing_for(image, LEASE).await
    }

    async fn leaving_nothing_for(mut self, image: &str, lasting: Duration) -> Result<Containerd> {
        self.image(image).await?;
        self.lease = Some(self.create_lease(lasting).await?);
        self.leaves_nothing = true;
        Ok(self)
    }

    /// Ends what a client `leaving_nothing` keeps, waiting for the collection that removes it.
    /// Layers something else keeps stay. Any other client keeps nothing this way.
    pub async fn release(self) -> Result<()> {
        let Some(id) = self.lease.clone().filter(|_| self.leaves_nothing) else { return Ok(()) };
        match LeasesClient::new(self.channel.clone()).delete(self.req(leases::DeleteRequest { id, sync: true })).await {
            Ok(_) => Ok(()),
            Err(s) if missing(&s) => Ok(()),
            Err(s) => Err(err("delete lease")(s)),
        }
    }

    /// The client of the drome `instance`, in this process's run: what it makes carries both.
    pub fn owned_by(mut self, instance: &str) -> Containerd {
        self.owner = HashMap::from([(INSTANCE.to_string(), instance.to_string()), (RUN.to_string(), run().to_string())]);
        self
    }

    /// A client that connects only when first used: for unit tests, which start no unit.
    #[cfg(test)]
    pub fn unconnected(address: &Path) -> Containerd {
        let path = address.to_path_buf();
        let channel = Endpoint::try_from("http://containerd").unwrap().connect_with_connector_lazy(tower::service_fn(move |_| {
            let path = path.clone();
            async move { Ok::<_, std::io::Error>(TokioIo::new(tokio::net::UnixStream::connect(path).await?)) }
        }));
        Containerd::on(channel)
    }

    fn req<T>(&self, msg: T) -> tonic::Request<T> {
        let mut r = tonic::Request::new(msg);
        r.metadata_mut().insert("containerd-namespace", self.namespace.clone());
        if let Some(lease) = &self.lease {
            r.metadata_mut().insert("containerd-lease", lease.parse().unwrap());
        }
        r
    }

    fn containers(&self) -> ContainersClient<Channel> {
        ContainersClient::new(self.channel.clone())
    }
    fn content(&self) -> ContentClient<Channel> {
        ContentClient::new(self.channel.clone()).max_decoding_message_size(64 << 20)
    }
    fn snapshots(&self) -> SnapshotsClient<Channel> {
        SnapshotsClient::new(self.channel.clone())
    }
    fn tasks(&self) -> TasksClient<Channel> {
        TasksClient::new(self.channel.clone())
    }

    /// Runs `f` under a lease, so content and snapshots made on the way are not collected
    /// before whatever will reference them exists. A client `leaving_nothing` runs it under the
    /// lease it holds.
    async fn leased<T, F, Fut>(&self, f: F) -> Result<T>
    where
        F: FnOnce(Containerd) -> Fut,
        Fut: std::future::Future<Output = Result<T>>,
    {
        if self.leaves_nothing {
            return f(self.clone()).await;
        }
        let id = self.create_lease(LEASE).await?;
        let under = Containerd { lease: Some(id.clone()), ..self.clone() };
        let out = f(under).await;
        let _ = LeasesClient::new(self.channel.clone())
            .delete(self.req(leases::DeleteRequest { id, sync: false }))
            .await;
        out
    }

    /// Creates a lease of this client's owner, which expires after `lasting`, and returns its id.
    async fn create_lease(&self, lasting: Duration) -> Result<String> {
        let id = format!("drome-{:016x}", rand::random::<u64>());
        let mut labels = self.owner.clone();
        labels.insert("containerd.io/gc.expire".to_string(), expire_in(lasting));
        LeasesClient::new(self.channel.clone())
            .create(self.req(leases::CreateRequest { id: id.clone(), labels }))
            .await
            .map_err(err("create lease"))?;
        Ok(id)
    }

    /// Has the lease this client holds keep the snapshots `keys`, there already or not yet.
    async fn hold_snapshots(&self, keys: &[String]) -> Result<()> {
        let id = self.lease.clone().unwrap_or_default();
        for key in keys {
            let resource = leases::Resource { id: key.clone(), r#type: format!("snapshots/{SNAPSHOTTER}") };
            LeasesClient::new(self.channel.clone())
                .add_resource(self.req(leases::AddResourceRequest { id: id.clone(), resource: Some(resource) }))
                .await
                .map_err(err("hold a layer"))?;
        }
        Ok(())
    }

    async fn read_blob(&self, digest: &str) -> Result<Vec<u8>> {
        let mut stream = self
            .content()
            .read(self.req(content::ReadContentRequest { digest: digest.into(), offset: 0, size: 0 }))
            .await
            .map_err(err("read content"))?
            .into_inner();
        let mut out = Vec::new();
        while let Some(part) = stream.next().await {
            out.extend(part.map_err(err("read content"))?.data);
        }
        Ok(out)
    }

    /// Writes a blob, or labels it if it is already there. Another writer of the same blob — a
    /// drome starting at the same moment — holds the same ingest ref while it writes, and
    /// containerd refuses every other writer of that ref, Unavailable, until it is done. As
    /// containerd's own client does, drome then waits and tries again: by then the blob is
    /// usually there, written by the other, and drome only adds its labels to it.
    async fn write_blob(&self, data: &[u8], labels: HashMap<String, String>) -> Result<Descriptor> {
        const GIVE_UP: Duration = Duration::from_secs(120);
        let digest = format!("sha256:{}", crate::canon::sha256(data));
        let desc = Descriptor { media_type: String::new(), digest: digest.clone(), size: data.len() as i64, annotations: HashMap::new() };
        let since = tokio::time::Instant::now();
        let mut wait = Duration::from_millis(10);
        loop {
            let exists = self.content().info(self.req(content::InfoRequest { digest: digest.clone() })).await;
            if exists.is_ok() {
                if !labels.is_empty() {
                    let info = content::Info { digest: digest.clone(), size: data.len() as i64, labels: labels.clone(), ..Default::default() };
                    let paths = labels.keys().map(|k| format!("labels.{k}")).collect();
                    self.content()
                        .update(self.req(content::UpdateRequest { info: Some(info), update_mask: Some(prost_types::FieldMask { paths }) }))
                        .await
                        .map_err(err("label content"))?;
                }
                return Ok(desc);
            }
            match self.write_new_blob(data, &digest, labels.clone()).await {
                Ok(()) => return Ok(desc),
                // Committed by another writer since: its labels are not this one's.
                Err(e) if e.code() == Code::AlreadyExists => continue,
                Err(e) if e.code() == Code::Unavailable && since.elapsed() < GIVE_UP => {
                    tokio::time::sleep(wait).await;
                    wait = (wait * 2).min(Duration::from_secs(1));
                }
                Err(e) => return Err(err("write content")(e)),
            }
        }
    }

    async fn write_new_blob(&self, data: &[u8], digest: &str, labels: HashMap<String, String>) -> std::result::Result<(), Status> {
        let reference = format!("drome-write-{}", &digest[7..]);
        let mut messages = Vec::new();
        const PIECE: usize = 1 << 20;
        let mut offset = 0;
        for piece in data.chunks(PIECE) {
            messages.push(content::WriteContentRequest {
                action: content::WriteAction::Write as i32,
                r#ref: reference.clone(),
                total: data.len() as i64,
                expected: digest.into(),
                offset: offset as i64,
                data: piece.to_vec(),
                labels: HashMap::new(),
            });
            offset += piece.len();
        }
        messages.push(content::WriteContentRequest {
            action: content::WriteAction::Commit as i32,
            r#ref: reference,
            total: data.len() as i64,
            expected: digest.into(),
            offset: data.len() as i64,
            data: vec![],
            labels,
        });
        let mut answers = self.content().write(self.req(futures_util::stream::iter(messages))).await?.into_inner();
        while let Some(m) = answers.next().await {
            m?;
        }
        Ok(())
    }

    /// Imports an image from its blobs — a config, one uncompressed layer, a manifest — under
    /// `name`, and unpacks it, unless an image of that name already points at that manifest.
    pub async fn import_image(&self, name: &str, blobs: &crate::image::Blobs) -> Result<Image> {
        if let Ok(found) = self.image(name).await {
            if found.1 == blobs.manifest_digest() {
                return self.unpacked(name).await;
            }
        }
        self.leased(|c| async move {
            let chain = format!("sha256:{}", crate::canon::sha256(&blobs.layer));
            let mut config_labels = HashMap::new();
            config_labels.insert(format!("containerd.io/gc.ref.snapshot.{SNAPSHOTTER}"), chain);
            c.write_blob(&blobs.layer, HashMap::new()).await?;
            c.write_blob(&blobs.config, config_labels).await?;
            let mut manifest_labels = HashMap::new();
            manifest_labels.insert("containerd.io/gc.ref.content.config".into(), blobs.config_digest());
            manifest_labels.insert("containerd.io/gc.ref.content.l.0".into(), blobs.layer_digest());
            let mut target = c.write_blob(&blobs.manifest, manifest_labels).await?;
            target.media_type = crate::image::MANIFEST.into();
            let image = images::Image { name: name.into(), target: Some(target), ..Default::default() };
            let mut client = ImagesClient::new(c.channel.clone());
            match client.create(c.req(images::CreateImageRequest { image: Some(image.clone()), ..Default::default() })).await {
                Ok(_) => {}
                Err(e) if e.code() == Code::AlreadyExists => {
                    client
                        .update(c.req(images::UpdateImageRequest { image: Some(image), ..Default::default() }))
                        .await
                        .map_err(err("update image"))?;
                }
                Err(e) => return Err(err("create image")(e)),
            }
            c.unpacked(name).await
        })
        .await
    }

    /// Whether containerd's namespace holds an image of this name.
    pub async fn has_image(&self, name: &str) -> bool {
        self.image(name).await.is_ok()
    }

    /// Imports an image drome fetched from a registry, as it was served — a config, layers of
    /// whatever compression, a manifest — under `name`, and unpacks it.
    pub async fn import_fetched(&self, name: &str, fetched: &crate::registry::Fetched) -> Result<Image> {
        self.leased(|c| async move {
            let config: Value = serde_json::from_slice(&fetched.config).map_err(|e| format!("image {name}: its config is not JSON: {e}"))?;
            let diff_ids: Vec<String> =
                config["rootfs"]["diff_ids"].as_array().into_iter().flatten().filter_map(|d| d.as_str().map(str::to_string)).collect();
            let top = chain_ids(&diff_ids).pop().ok_or_else(|| format!("image {name}: no layers"))?;
            let mut manifest_labels = HashMap::new();
            for (i, layer) in fetched.layers.iter().enumerate() {
                c.write_blob(layer, HashMap::new()).await?;
                manifest_labels.insert(format!("containerd.io/gc.ref.content.l.{i}"), format!("sha256:{}", crate::canon::sha256(layer)));
            }
            let mut config_labels = HashMap::new();
            config_labels.insert(format!("containerd.io/gc.ref.snapshot.{SNAPSHOTTER}"), top);
            let config_desc = c.write_blob(&fetched.config, config_labels).await?;
            manifest_labels.insert("containerd.io/gc.ref.content.config".into(), config_desc.digest);
            let mut target = c.write_blob(&fetched.manifest, manifest_labels).await?;
            target.media_type = fetched.media_type.clone();
            let image = images::Image { name: name.into(), target: Some(target), ..Default::default() };
            let mut client = ImagesClient::new(c.channel.clone());
            match client.create(c.req(images::CreateImageRequest { image: Some(image.clone()), ..Default::default() })).await {
                Ok(_) => {}
                Err(e) if e.code() == Code::AlreadyExists => {
                    client
                        .update(c.req(images::UpdateImageRequest { image: Some(image), ..Default::default() }))
                        .await
                        .map_err(err("update image"))?;
                }
                Err(e) => return Err(err("create image")(e)),
            }
            c.unpacked(name).await
        })
        .await
    }

    /// An image's target: its descriptor, and the manifest digest for this host's platform.
    async fn image(&self, name: &str) -> Result<(Descriptor, String)> {
        let image = ImagesClient::new(self.channel.clone())
            .get(self.req(images::GetImageRequest { name: name.into() }))
            .await
            .map_err(|s| if missing(&s) { format!("no image {name} in containerd's namespace {}", self.namespace.to_str().unwrap_or_default()) } else { err("get image")(s) })?
            .into_inner()
            .image
            .and_then(|i| i.target)
            .ok_or_else(|| format!("image {name} has no target"))?;
        let manifest = if image.media_type.contains("index") || image.media_type.contains("manifest.list") {
            let index: Value = serde_json::from_slice(&self.read_blob(&image.digest).await?)
                .map_err(|e| format!("image {name}: its index is not JSON: {e}"))?;
            let arch = crate::image::arch();
            index["manifests"]
                .as_array()
                .into_iter()
                .flatten()
                .find(|m| m["platform"]["os"] == "linux" && m["platform"]["architecture"] == arch)
                .and_then(|m| m["digest"].as_str())
                .map(str::to_string)
                .ok_or_else(|| format!("image {name} has no manifest for linux/{arch}"))?
        } else {
            image.digest.clone()
        };
        Ok((image, manifest))
    }

    /// The digest of the manifest of the image `name` for this host's platform, with its
    /// configuration, without unpacking it: what admission names a pair's image by (7.6) and reads
    /// its backend label from (7.7, FS-604).
    pub async fn manifest_and_config(&self, name: &str) -> Result<(String, Value)> {
        let (_, digest) = self.image(name).await?;
        let manifest: Value = serde_json::from_slice(&self.read_blob(&digest).await?)
            .map_err(|e| format!("image {name}: its manifest is not JSON: {e}"))?;
        let config_digest = manifest["config"]["digest"].as_str().ok_or_else(|| format!("image {name}: no config"))?;
        let config: Value = serde_json::from_slice(&self.read_blob(config_digest).await?)
            .map_err(|e| format!("image {name}: its config is not JSON: {e}"))?;
        Ok((digest, config))
    }

    /// Resolves an image to its rootfs snapshot, unpacking its layers if they are not.
    pub async fn unpacked(&self, name: &str) -> Result<Image> {
        self.unpacked_with(name, None).await
    }

    /// As `unpacked`, calling `extracted` once the first layer this unpack extracts is written
    /// and before it is committed: where the crash point during an unpack stops drome (FS-560).
    pub async fn unpacked_with(&self, name: &str, extracted: Option<&(dyn Fn() + Send + Sync)>) -> Result<Image> {
        let (_, manifest_digest) = self.image(name).await?;
        let manifest: Value = serde_json::from_slice(&self.read_blob(&manifest_digest).await?)
            .map_err(|e| format!("image {name}: its manifest is not JSON: {e}"))?;
        let config_digest = manifest["config"]["digest"].as_str().ok_or_else(|| format!("image {name}: no config"))?;
        let config: Value = serde_json::from_slice(&self.read_blob(config_digest).await?)
            .map_err(|e| format!("image {name}: its config is not JSON: {e}"))?;
        let diff_ids: Vec<String> = config["rootfs"]["diff_ids"]
            .as_array()
            .into_iter()
            .flatten()
            .filter_map(|d| d.as_str().map(str::to_string))
            .collect();
        let layers: Vec<Value> = manifest["layers"].as_array().cloned().unwrap_or_default();
        if diff_ids.is_empty() || diff_ids.len() != layers.len() {
            return Err(format!("image {name}: {} layers and {} diff ids", layers.len(), diff_ids.len()));
        }
        let chains = chain_ids(&diff_ids);
        let top = chains.last().unwrap().clone();
        // The config names its unpacked layers, as drome's own imports do, so containerd's
        // garbage collector keeps them for as long as the image: an image imported by another
        // client with no unpack would otherwise lose its layers at the next collection, and be
        // unpacked again, whole, by the next unit. A client `leaving_nothing` changes nothing of
        // the image: its lease keeps the layers while it needs them, those that were there
        // already among them, since whoever unpacked them may let them go meanwhile.
        if self.leaves_nothing {
            self.hold_snapshots(&chains).await?;
        } else {
            self.label_blob(config_digest, &format!("containerd.io/gc.ref.snapshot.{SNAPSHOTTER}"), &top).await?;
        }
        if !self.snapshot_exists(&top).await? {
            let name = name.to_string();
            self.leased(|c| async move {
                let mut first = extracted;
                for (i, layer) in layers.iter().enumerate() {
                    let parent = if i == 0 { String::new() } else { chains[i - 1].clone() };
                    if c.unpack_layer(&name, layer, &chains[i], parent, first).await? {
                        first = None;
                    }
                }
                Ok(())
            })
            .await?;
        }
        Ok(Image { name: name.into(), digest: manifest_digest, chain_id: top, config })
    }

    /// The chain of `image`'s layers with one more on top holding an empty `/work`: the mount
    /// point of a unit's scratch space (FS-563). Unpacked by containerd once per image, under a
    /// lease, and kept as long as the image, since the image's config names it.
    pub async fn with_work(&self, image: &Image) -> Result<String> {
        self.with_dir(image, "work").await
    }

    /// `with_work`, for an empty directory `/<name>`: `/state`, the mount point of a started
    /// Tool's state (10.3, FS-784).
    pub async fn with_dir(&self, image: &Image, name: &str) -> Result<String> {
        let layer = crate::image::dir_layer(name);
        let diff = format!("sha256:{}", crate::canon::sha256(&layer));
        let chain = chain_ids(&[image.chain_id.clone(), diff])[1].clone();
        let manifest: Value = serde_json::from_slice(&self.read_blob(&image.digest).await?)
            .map_err(|e| format!("image {}: its manifest is not JSON: {e}", image.name))?;
        let config = manifest["config"]["digest"].as_str().ok_or_else(|| format!("image {}: no config", image.name))?.to_string();
        self.label_blob(&config, &format!("containerd.io/gc.ref.snapshot.{SNAPSHOTTER}/{name}"), &chain).await?;
        if !self.snapshot_exists(&chain).await? {
            let (name, parent, chain) = (image.name.clone(), image.chain_id.clone(), chain.clone());
            self.leased(|c| async move {
                let desc = c.write_blob(&layer, HashMap::new()).await?;
                let layer = serde_json::json!({"mediaType": crate::image::LAYER, "digest": desc.digest, "size": desc.size});
                c.unpack_layer(&name, &layer, &chain, parent, None).await?;
                Ok(())
            })
            .await?;
        }
        Ok(chain)
    }

    /// Unpacks one layer into the snapshot `chain`, unless it is there. Its key is the chain's
    /// own, so one unpack of a layer runs at a time on the host: a unit of another drome, or of
    /// this one, that needs the same layer meanwhile waits for it rather than extracting a copy
    /// of its own beside it. One that fails removes what it extracted. Says whether this unpack
    /// extracted it; `extracted` is called once it is written, before it is committed.
    async fn unpack_layer(&self, name: &str, layer: &Value, chain: &str, parent: String, extracted: Option<&(dyn Fn() + Send + Sync)>) -> Result<bool> {
        const GIVE_UP: Duration = Duration::from_secs(3600);
        let key = format!("extract-drome {chain}");
        let since = tokio::time::Instant::now();
        // The unpack waited for, by its drome's liveness name, and since when that drome was
        // found gone (FS-865).
        let mut gone: Option<(String, tokio::time::Instant)> = None;
        loop {
            if self.snapshot_exists(chain).await? {
                return Ok(false);
            }
            match self.extract_layer(name, layer, chain, &key, &parent, extracted).await? {
                Some(done) => return Ok(done),
                None => {
                    // Another unpack of this layer is under way: wait until it is committed, or
                    // gone, failed, and then try again.
                    if since.elapsed() > GIVE_UP {
                        return Err(format!("unpacking {name}: another unpack of layer {chain} has not ended in {} s", GIVE_UP.as_secs()));
                    }
                    // While its drome lives it is waited for. Once that drome has been gone for
                    // 60 s, what it left is removed, and this drome unpacks the layer itself.
                    let holder = self.extraction_holder(&key).await?;
                    match holder.filter(|h| !alive(h)) {
                        Some(h) => match &gone {
                            Some((was, at)) if *was == h => {
                                if at.elapsed() >= TAKE_OVER_AFTER {
                                    // Still that drome's: nobody took it over meanwhile.
                                    if self.extraction_holder(&key).await?.as_deref() == Some(h.as_str()) {
                                        eprintln!("drome: unpacking {name}: the drome that held the unpack of layer {chain} has been gone for {} s: its extraction is removed, and the layer unpacked here", TAKE_OVER_AFTER.as_secs());
                                        self.remove_snapshot(&key).await?;
                                    }
                                    gone = None;
                                    continue;
                                }
                            }
                            _ => gone = Some((h, tokio::time::Instant::now())),
                        },
                        None => gone = None,
                    }
                    tokio::time::sleep(Duration::from_millis(500)).await;
                }
            }
        }
    }

    /// The liveness name of the drome whose extraction `key` is, if it carries one: an extraction
    /// of a build before FS-865, or of none now, gives None, and is waited for as before.
    async fn extraction_holder(&self, key: &str) -> Result<Option<String>> {
        match self
            .snapshots()
            .stat(self.req(snapshots::StatSnapshotRequest { snapshotter: SNAPSHOTTER.into(), key: key.into() }))
            .await
        {
            Ok(r) => Ok(r.into_inner().info.and_then(|i| i.labels.get(ALIVE).cloned())),
            Err(s) if missing(&s) => Ok(None),
            Err(s) => Err(err("stat snapshot")(s)),
        }
    }

    /// One try at extracting a layer under `key`, once `chain` was found missing: None while
    /// another unpack holds the key, otherwise whether this one extracted it. The key is freed
    /// when another unpack commits, so the layer may have arrived between that check and this
    /// key's prepare: it is checked again under the key, and then left unextracted (#233).
    async fn extract_layer(&self, name: &str, layer: &Value, chain: &str, key: &str, parent: &str, extracted: Option<&(dyn Fn() + Send + Sync)>) -> Result<Option<bool>> {
        let mounts = match self.prepare_extract(key, parent).await {
            Ok(mounts) => mounts,
            Err(s) if s.code() == Code::AlreadyExists => return Ok(None),
            Err(s) => return Err(err("prepare snapshot")(s)),
        };
        match self.snapshot_exists(chain).await {
            Ok(false) => {}
            there => {
                let _ = self.remove_snapshot(key).await;
                return there.map(|_| Some(false));
            }
        }
        let desc = Descriptor {
            media_type: layer["mediaType"].as_str().unwrap_or_default().into(),
            digest: layer["digest"].as_str().unwrap_or_default().into(),
            size: layer["size"].as_i64().unwrap_or_default(),
            annotations: HashMap::new(),
        };
        if let Err(s) = DiffClient::new(self.channel.clone())
            .apply(self.req(diff::ApplyRequest { diff: Some(desc), mounts, ..Default::default() }))
            .await
        {
            let _ = self.remove_snapshot(key).await;
            return Err(format!("unpacking {name}: {}", err("apply layer")(s)));
        }
        if let Some(f) = extracted {
            f();
        }
        match self
            .snapshots()
            .commit(self.req(snapshots::CommitSnapshotRequest {
                snapshotter: SNAPSHOTTER.into(),
                name: chain.into(),
                key: key.into(),
                ..Default::default()
            }))
            .await
        {
            Ok(_) => Ok(Some(true)),
            Err(s) if s.code() == Code::AlreadyExists => {
                let _ = self.remove_snapshot(key).await;
                Ok(Some(true))
            }
            Err(s) => {
                let _ = self.remove_snapshot(key).await;
                Err(err("commit snapshot")(s))
            }
        }
    }

    /// Prepares the snapshot a layer is extracted into, labelled with this drome and its run, as
    /// a unit's rootfs snapshot is: one that a crash or a power loss cuts off is then left by an
    /// earlier run, and the next start removes it (`snapshots_left`). The committed layer does
    /// not carry the labels; containerd gives a commit only the labels it is asked for.
    async fn prepare_extract(&self, key: &str, parent: &str) -> std::result::Result<Vec<Mount>, Status> {
        let mut labels = self.owner.clone();
        // And with this process's liveness name, by which another drome on the host that waits
        // for this unpack knows whether this one still lives (FS-865).
        if let Some(name) = alive_name() {
            labels.insert(ALIVE.to_string(), name.to_string());
        }
        self.snapshots()
            .prepare(self.req(snapshots::PrepareSnapshotRequest {
                snapshotter: SNAPSHOTTER.into(),
                key: key.into(),
                parent: parent.into(),
                labels,
            }))
            .await
            .map(|r| r.into_inner().mounts)
    }

    /// The snapshots the drome `instance` made in an earlier run, and no other's: a unit's rootfs
    /// snapshot that no container came to name, or a layer's extraction cut off before it was
    /// committed or removed. A snapshot of another drome, of this run, or of another tool (which
    /// carries no `INSTANCE` of this drome's) is never among them.
    pub async fn snapshots_left(&self, instance: &str) -> Result<Vec<String>> {
        let filter = vec![format!("labels.\"{INSTANCE}\"=={instance}")];
        Ok(self
            .snapshot_list(filter)
            .await?
            .into_iter()
            .filter(|(_, labels)| labels.get(INSTANCE).map(String::as_str) == Some(instance))
            .filter(|(_, labels)| labels.get(RUN).is_none_or(|r| r != run()))
            .map(|(key, _)| key)
            .collect())
    }

    /// Gives the blob `digest` the label `key`=`value`, unless it has it.
    async fn label_blob(&self, digest: &str, key: &str, value: &str) -> Result<()> {
        let info = self
            .content()
            .info(self.req(content::InfoRequest { digest: digest.into() }))
            .await
            .map_err(err("content info"))?
            .into_inner()
            .info
            .unwrap_or_default();
        if info.labels.get(key).map(String::as_str) == Some(value) {
            return Ok(());
        }
        let mut labels = HashMap::new();
        labels.insert(key.to_string(), value.to_string());
        let info = content::Info { digest: digest.into(), size: info.size, labels, ..Default::default() };
        self.content()
            .update(self.req(content::UpdateRequest { info: Some(info), update_mask: Some(prost_types::FieldMask { paths: vec![format!("labels.{key}")] }) }))
            .await
            .map_err(err("label content"))?;
        Ok(())
    }

    async fn snapshot_exists(&self, key: &str) -> Result<bool> {
        match self
            .snapshots()
            .stat(self.req(snapshots::StatSnapshotRequest { snapshotter: SNAPSHOTTER.into(), key: key.into() }))
            .await
        {
            Ok(_) => Ok(true),
            Err(s) if missing(&s) => Ok(false),
            Err(s) => Err(err("stat snapshot")(s)),
        }
    }

    async fn remove_snapshot(&self, key: &str) -> Result<()> {
        match self
            .snapshots()
            .remove(self.req(snapshots::RemoveSnapshotRequest { snapshotter: SNAPSHOTTER.into(), key: key.into() }))
            .await
        {
            Ok(_) => Ok(()),
            Err(s) if missing(&s) => Ok(()),
            Err(s) => Err(err("remove snapshot")(s)),
        }
    }

    /// Creates a unit's container from `image` with the OCI `spec`, and returns the mounts of
    /// its rootfs, for the task.
    ///
    /// The rootfs snapshot is prepared and the container that references it is created under a
    /// lease. Between the two nothing else references the snapshot, and containerd's garbage
    /// collection — which any removal starts, such as a restart removing the units an earlier
    /// run left — would otherwise delete it, and the task's rootfs mount would fail.
    pub async fn create_container(
        &self,
        id: &str,
        image: &Image,
        spec: &Value,
        labels: HashMap<String, String>,
    ) -> Result<Vec<Mount>> {
        self.leased(|c| async move { c.create_container_leased(id, image, spec, labels).await }).await
    }

    async fn create_container_leased(
        &self,
        id: &str,
        image: &Image,
        spec: &Value,
        labels: HashMap<String, String>,
    ) -> Result<Vec<Mount>> {
        let mounts = self
            .snapshots()
            .prepare(self.req(snapshots::PrepareSnapshotRequest {
                snapshotter: SNAPSHOTTER.into(),
                key: id.into(),
                parent: image.chain_id.clone(),
                // Its owner's labels, so that a drome killed before the container that names it
                // exists still finds it at its next start (OQ-20).
                labels: id_mapping_labels(spec).into_iter().chain(self.owner.clone()).collect(),
            }))
            .await
            .map_err(err("prepare the unit's rootfs"))?
            .into_inner()
            .mounts;
        let container = containers::Container {
            id: id.into(),
            labels,
            image: image.name.clone(),
            runtime: Some(containers::container::Runtime { name: RUNTIME.into(), options: None }),
            spec: Some(prost_types::Any { type_url: SPEC_TYPE.into(), value: serde_json::to_vec(spec).unwrap() }),
            snapshotter: SNAPSHOTTER.into(),
            snapshot_key: id.into(),
            ..Default::default()
        };
        if let Err(s) = self
            .containers()
            .create(self.req(containers::CreateContainerRequest { container: Some(container) }))
            .await
        {
            let _ = self.remove_snapshot(id).await;
            return Err(err("create the unit's container")(s));
        }
        Ok(mounts)
    }

    /// Creates and starts a container's task. Its output is appended to a file drome made, as a
    /// `file://` URI, so no FIFO under containerd's state is needed. With `file://`, the shim
    /// writes stderr into the stdout file too.
    pub async fn start_task(&self, id: &str, rootfs: Vec<Mount>, stdout: &Path, stderr: &Path) -> Result<()> {
        self.start_task_io(id, rootfs, format!("file://{}", stdout.display()), format!("file://{}", stderr.display())).await
    }

    /// Creates and starts a container's task whose stdout and stderr are the FIFOs at those
    /// paths, kept apart, as a Check's are (ARCHITECTURE.md, "How an output is checked").
    pub async fn start_task_fifos(&self, id: &str, rootfs: Vec<Mount>, stdout: &Path, stderr: &Path) -> Result<()> {
        self.start_task_io(id, rootfs, stdout.display().to_string(), stderr.display().to_string()).await
    }

    /// Creates a container's task whose stdout and stderr are the FIFOs at those paths, and leaves
    /// it created, not started: `start_created` starts it.
    pub async fn create_task_fifos(&self, id: &str, rootfs: Vec<Mount>, stdout: &Path, stderr: &Path) -> Result<()> {
        self.create_task_io(id, rootfs, stdout.display().to_string(), stderr.display().to_string()).await
    }

    /// Starts a task `create_task_fifos` created.
    pub async fn start_created(&self, id: &str) -> Result<()> {
        self.tasks()
            .start(self.req(tasks::StartRequest { container_id: id.into(), exec_id: String::new() }))
            .await
            .map_err(err("start the unit's task"))?;
        Ok(())
    }

    async fn start_task_io(&self, id: &str, rootfs: Vec<Mount>, stdout: String, stderr: String) -> Result<()> {
        self.create_task_io(id, rootfs, stdout, stderr).await?;
        self.start_created(id).await
    }

    /// Creates a task whose three streams are FIFOs, its standard input among them: a started
    /// Tool's server, which speaks MCP's stdio transport (10.3, FS-779). Started by
    /// `start_created`; its input ends at `close_stdin` with no exec id.
    pub async fn create_task_stdio(&self, id: &str, rootfs: Vec<Mount>, stdin: &Path, stdout: &Path, stderr: &Path) -> Result<()> {
        self.create_task_with(id, rootfs, stdin.display().to_string(), stdout.display().to_string(), stderr.display().to_string()).await
    }

    async fn create_task_io(&self, id: &str, rootfs: Vec<Mount>, stdout: String, stderr: String) -> Result<()> {
        self.create_task_with(id, rootfs, String::new(), stdout, stderr).await
    }

    async fn create_task_with(&self, id: &str, rootfs: Vec<Mount>, stdin: String, stdout: String, stderr: String) -> Result<()> {
        self.tasks()
            .create(self.req(tasks::CreateTaskRequest {
                container_id: id.into(),
                rootfs,
                stdin,
                stdout,
                stderr,
                terminal: false,
                ..Default::default()
            }))
            .await
            .map_err(err("create the unit's task"))?;
        Ok(())
    }

    /// Waits for a task, or one of its execs, to exit, and returns its exit status.
    pub async fn wait(&self, id: &str, exec_id: &str) -> Result<u32> {
        let r = self
            .tasks()
            .wait(self.req(tasks::WaitRequest { container_id: id.into(), exec_id: exec_id.into() }))
            .await
            .map_err(err("wait"))?;
        Ok(r.into_inner().exit_status)
    }

    /// Starts one exec in a running container, with the id `exec_id`: its stdin, stdout and
    /// stderr are the FIFOs at those paths. Returns once it has started.
    pub async fn exec(&self, id: &str, exec_id: &str, process: &Value, stdin: &Path, stdout: &Path, stderr: &Path) -> Result<()> {
        self.tasks()
            .exec(self.req(tasks::ExecProcessRequest {
                container_id: id.into(),
                exec_id: exec_id.into(),
                stdin: stdin.display().to_string(),
                stdout: stdout.display().to_string(),
                stderr: stderr.display().to_string(),
                terminal: false,
                spec: Some(prost_types::Any { type_url: PROCESS_TYPE.into(), value: serde_json::to_vec(process).unwrap() }),
            }))
            .await
            .map_err(err("create the exec"))?;
        self.tasks()
            .start(self.req(tasks::StartRequest { container_id: id.into(), exec_id: exec_id.into() }))
            .await
            .map_err(err("start the exec"))?;
        Ok(())
    }

    /// Closes an exec's stdin: the shim holds the FIFO open itself, so the command sees the end
    /// of its input only when told.
    pub async fn close_stdin(&self, id: &str, exec_id: &str) -> Result<()> {
        self.tasks()
            .close_io(self.req(tasks::CloseIoRequest { container_id: id.into(), exec_id: exec_id.into(), stdin: true }))
            .await
            .map_err(err("close the exec's stdin"))?;
        Ok(())
    }

    pub async fn delete_exec(&self, id: &str, exec_id: &str) {
        let _ = self
            .tasks()
            .delete_process(self.req(tasks::DeleteProcessRequest { container_id: id.into(), exec_id: exec_id.into() }))
            .await;
    }

    /// Stops a unit and removes everything containerd holds for it: its task, its container
    /// and its rootfs. A part already gone is not an error.
    pub async fn remove(&self, id: &str) -> Result<()> {
        self.remove_with(id, &NoWatch).await
    }

    /// `remove`, with each deletion of the unit's task shown to `watch` (fixes-21, FS-980): a
    /// deletion answered with any error but "not found" is followed by asking for the task, and
    /// one still there is deleted again, a second apart, three times in all, before the unit is
    /// given up with its container and snapshot left.
    pub async fn remove_with(&self, id: &str, watch: &dyn TaskDeletions) -> Result<()> {
        let kill = self
            .tasks()
            .kill(self.req(tasks::KillRequest { container_id: id.into(), exec_id: String::new(), signal: 9, all: true }))
            .await;
        if kill.is_ok() {
            let _ = tokio::time::timeout(Duration::from_secs(10), self.wait(id, "")).await;
        }
        let mut tried = 0;
        loop {
            tried += 1;
            watch.asked(id);
            let deleted = match watch.fault(id) {
                Some(DeleteFault::Before) => Err(closed()),
                Some(DeleteFault::After) => self.delete_task(id).await.and(Err(closed())),
                None => self.delete_task(id).await,
            };
            let failed = match deleted {
                Ok(()) => break,
                Err(s) if missing(&s) => break,
                Err(s) => s,
            };
            // Gone after all, as when the shim's connection closed once containerd had deleted it.
            if !self.task_there(id).await {
                break;
            }
            if tried >= TASK_DELETIONS {
                return Err(format!("{} ({tried} deletions asked, the task still there)", err("delete the unit's task")(failed)));
            }
            tokio::time::sleep(Duration::from_secs(1)).await;
        }
        match self.containers().delete(self.req(containers::DeleteContainerRequest { id: id.into() })).await {
            Ok(_) => {}
            Err(s) if missing(&s) => {}
            Err(s) => return Err(err("delete the unit's container")(s)),
        }
        self.remove_snapshot(id).await
    }

    async fn delete_task(&self, id: &str) -> std::result::Result<(), Status> {
        self.tasks().delete(self.req(tasks::DeleteTaskRequest { container_id: id.into() })).await.map(|_| ())
    }

    /// Whether containerd still holds the unit's task: only "not found" means it does not, and
    /// any other answer is taken as there, so that a task still running is never missed.
    async fn task_there(&self, id: &str) -> bool {
        !matches!(
            self.tasks().get(self.req(tasks::GetRequest { container_id: id.into(), exec_id: String::new() })).await,
            Err(s) if missing(&s)
        )
    }

    /// Kills a unit's task, as if it had died (ARCHITECTURE.md, "Units").
    pub async fn kill(&self, id: &str) -> Result<()> {
        self.tasks()
            .kill(self.req(tasks::KillRequest { container_id: id.into(), exec_id: String::new(), signal: 9, all: true }))
            .await
            .map_err(|s| if missing(&s) { format!("no running unit {id}") } else { err("kill the unit")(s) })?;
        Ok(())
    }

    /// A unit's state as containerd reports it: `running`, `stopped` — its container is there
    /// and its task is not running — or `removed`.
    pub async fn unit_state(&self, id: &str) -> Result<&'static str> {
        match self.containers().get(self.req(containers::GetContainerRequest { id: id.into() })).await {
            Ok(_) => {}
            Err(s) if missing(&s) => return Ok("removed"),
            Err(s) => return Err(err("get the unit's container")(s)),
        }
        match self.tasks().get(self.req(tasks::GetRequest { container_id: id.into(), exec_id: String::new() })).await {
            Ok(r) => {
                let running = r.into_inner().process.is_some_and(|p| p.status == containerd_api::task_types::Status::Running as i32);
                Ok(if running { "running" } else { "stopped" })
            }
            Err(s) if missing(&s) => Ok("stopped"),
            Err(s) => Err(err("get the unit's task")(s)),
        }
    }

    /// Every snapshot of drome's snapshotter that matches one of `filters` (containerd's filter
    /// syntax; none, every one): its key and labels.
    pub async fn snapshot_list(&self, filters: Vec<String>) -> Result<Vec<(String, HashMap<String, String>)>> {
        let mut stream = self
            .snapshots()
            .list(self.req(snapshots::ListSnapshotsRequest { snapshotter: SNAPSHOTTER.into(), filters }))
            .await
            .map_err(err("list snapshots"))?
            .into_inner();
        let mut out = Vec::new();
        while let Some(part) = stream.next().await {
            out.extend(part.map_err(err("list snapshots"))?.info.into_iter().map(|i| (i.name, i.labels)));
        }
        Ok(out)
    }

    /// Removes a snapshot; one already gone is not an error.
    pub async fn remove_snapshot_key(&self, key: &str) -> Result<()> {
        self.remove_snapshot(key).await
    }

    /// The ids of the leases that match one of `filters`, with their labels.
    pub async fn lease_list(&self, filters: Vec<String>) -> Result<Vec<(String, HashMap<String, String>)>> {
        let r = LeasesClient::new(self.channel.clone())
            .list(self.req(leases::ListRequest { filters }))
            .await
            .map_err(err("list leases"))?;
        Ok(r.into_inner().leases.into_iter().map(|l| (l.id, l.labels)).collect())
    }

    /// Deletes a lease; one already gone is not an error.
    pub async fn delete_lease(&self, id: &str) -> Result<()> {
        match LeasesClient::new(self.channel.clone()).delete(self.req(leases::DeleteRequest { id: id.into(), sync: false })).await {
            Ok(_) => Ok(()),
            Err(s) if missing(&s) => Ok(()),
            Err(s) => Err(err("delete lease")(s)),
        }
    }

    /// Every task of drome's namespace: its container's id and the pid of its process.
    pub async fn task_list(&self) -> Result<Vec<(String, u32)>> {
        let r = self.tasks().list(self.req(tasks::ListTasksRequest { filter: String::new() })).await.map_err(err("list tasks"))?;
        // containerd names a task by its container's id in `id`, leaving `container_id` empty.
        Ok(r.into_inner().tasks.into_iter().map(|t| (if t.container_id.is_empty() { t.id } else { t.container_id }, t.pid)).collect())
    }

    /// The labels of the container `id`, or None if there is none.
    pub async fn container_labels(&self, id: &str) -> Result<Option<HashMap<String, String>>> {
        match self.containers().get(self.req(containers::GetContainerRequest { id: id.into() })).await {
            Ok(r) => Ok(r.into_inner().container.map(|c| c.labels)),
            Err(s) if missing(&s) => Ok(None),
            Err(s) => Err(err("get the container")(s)),
        }
    }

    /// The ids of drome's containers carrying the label `key` = `value`.
    pub async fn labelled(&self, key: &str, value: &str) -> Result<Vec<String>> {
        let r = self
            .containers()
            .list(self.req(containers::ListContainersRequest { filters: vec![format!("labels.\"{key}\"=={value}")] }))
            .await
            .map_err(err("list containers"))?;
        Ok(r.into_inner().containers.into_iter().map(|c| c.id).collect())
    }
}

/// For a unit in a user namespace, the labels that have the snapshotter prepare its rootfs for
/// the namespace's ids: the image's layers mounted id-mapped, and a writable layer owned by the
/// namespace's root, so that the runtime can make the unit's mount points in it. Without them the
/// rootfs belongs to a root the namespace does not map. The labels name the unit's own range
/// alone: the extents past it, a GPU device's group (ARCHITECTURE.md, "A unit can open its GPU"),
/// own no file of any image.
fn id_mapping_labels(spec: &Value) -> HashMap<String, String> {
    let mapping = |key: &str| {
        let entries: Vec<String> = spec["linux"][key]
            .as_array()
            .into_iter()
            .flatten()
            .filter(|m| m["containerID"].as_u64().is_some_and(|c| c < crate::units::ID_RANGE))
            .map(|m| format!("{}:{}:{}", m["containerID"], m["hostID"], m["size"]))
            .collect();
        (!entries.is_empty()).then(|| entries.join(","))
    };
    let mut labels = HashMap::new();
    if let Some(u) = mapping("uidMappings") {
        labels.insert("containerd.io/snapshot/uidmapping".to_string(), u);
    }
    if let Some(g) = mapping("gidMappings") {
        labels.insert("containerd.io/snapshot/gidmapping".to_string(), g);
    }
    labels
}

fn expire_in(d: Duration) -> String {
    humantime::format_rfc3339_seconds(std::time::SystemTime::now() + d).to_string()
}

/// The chain ids of a stack of layers, from their diff ids (the OCI image spec, "ChainID").
pub fn chain_ids(diff_ids: &[String]) -> Vec<String> {
    let mut out: Vec<String> = Vec::with_capacity(diff_ids.len());
    for d in diff_ids {
        let next = match out.last() {
            None => d.clone(),
            Some(prev) => format!("sha256:{}", crate::canon::sha256(format!("{prev} {d}").as_bytes())),
        };
        out.push(next);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chain_ids_follow_the_image_spec() {
        let a = "sha256:aa".to_string();
        let b = "sha256:bb".to_string();
        let chain = chain_ids(&[a.clone(), b.clone()]);
        assert_eq!(chain[0], a);
        assert_eq!(chain[1], format!("sha256:{}", crate::canon::sha256(b"sha256:aa sha256:bb")));
    }

    #[test]
    fn the_snapshot_labels_keep_the_units_own_range_when_gpu_groups_are_mapped() {
        let mut spec = crate::units::agent_spec("u", std::path::Path::new("/a"), &Default::default());
        let own = id_mapping_labels(&spec);
        assert_eq!(own["containerd.io/snapshot/gidmapping"], "0:1073741824:65536");
        spec["linux"]["gidMappings"].as_array_mut().unwrap().push(serde_json::json!({"containerID": 65536, "hostID": 993, "size": 1}));
        assert_eq!(id_mapping_labels(&spec), own);
    }

    /// Several dromes starting at once import the same agent image at once: each writes the
    /// same blobs under the same ingest ref, and containerd refuses all but one writer while it
    /// holds the ref. Every import must still succeed, and resolve to the same image. Against
    /// this host's containerd, with an image no one has imported: a loop of random bytes.
    #[tokio::test(flavor = "multi_thread", worker_threads = 4)]
    async fn several_imports_of_one_image_at_once_all_succeed() {
        const IMPORTS: usize = 8;
        let mut loop_bin = vec![0u8; 8 << 20];
        rand::fill(&mut loop_bin[..]);
        let blobs = std::sync::Arc::new(crate::image::agent_image(&loop_bin));
        let name = format!("drome-test/import-race:{:016x}", rand::random::<u64>());
        let start = std::sync::Arc::new(tokio::sync::Barrier::new(IMPORTS));
        let mut imports = Vec::new();
        for _ in 0..IMPORTS {
            let (blobs, name, start) = (blobs.clone(), name.clone(), start.clone());
            imports.push(tokio::spawn(async move {
                let c = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await?;
                start.wait().await;
                c.import_image(&name, &blobs).await
            }));
        }
        let mut results = Vec::new();
        for i in imports {
            results.push(i.await.expect("an import does not panic"));
        }
        let c = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await.unwrap();
        let _ = ImagesClient::new(c.channel.clone())
            .delete(c.req(images::DeleteImageRequest { name: name.clone(), sync: false, ..Default::default() }))
            .await;
        for r in &results {
            let image = r.as_ref().expect("every import succeeds");
            assert_eq!(image.digest, blobs.manifest_digest());
            assert_eq!(image.chain_id, blobs.layer_digest());
        }
    }

    /// Imports an image as `ctr images import --no-unpack` leaves it: the manifest names its
    /// content, and the config names no snapshot.
    async fn import_with_no_unpack(c: &Containerd, name: &str, blobs: &crate::image::Blobs) {
        c.leased(|c| async move {
            c.write_blob(&blobs.layer, HashMap::new()).await?;
            c.write_blob(&blobs.config, HashMap::new()).await?;
            let mut manifest_labels = HashMap::new();
            manifest_labels.insert("containerd.io/gc.ref.content.config".into(), blobs.config_digest());
            manifest_labels.insert("containerd.io/gc.ref.content.l.0".into(), blobs.layer_digest());
            let mut target = c.write_blob(&blobs.manifest, manifest_labels).await?;
            target.media_type = crate::image::MANIFEST.into();
            let image = images::Image { name: name.into(), target: Some(target), ..Default::default() };
            ImagesClient::new(c.channel.clone())
                .create(c.req(images::CreateImageRequest { image: Some(image), ..Default::default() }))
                .await
                .map_err(err("create image"))?;
            Ok(())
        })
        .await
        .unwrap();
    }

    /// `ctr` with `args`: drome itself needs none of containerd's namespaces API.
    fn ctr(args: &[&str]) -> String {
        let out = std::process::Command::new("ctr").args(args).output().expect("ctr runs");
        String::from_utf8_lossy(&out.stdout).into_owned()
    }

    /// The check of an image in a namespace of its own (FS-954), imported there with no unpack:
    /// two clients leaving nothing use it at once, and the first one's end takes no layer from
    /// the second, which can still make a unit's rootfs on it. After both, the namespace holds no
    /// container, snapshot or lease, and the image's config is as it was. A namespace that does
    /// not hold the image is named with it, and is not made. Against this host's containerd.
    #[tokio::test]
    async fn clients_leaving_nothing_take_away_the_layers_they_unpacked() {
        let mut loop_bin = vec![0u8; 1 << 20];
        rand::fill(&mut loop_bin[..]);
        let blobs = crate::image::agent_image(&loop_bin);
        let nonce = format!("{:016x}", rand::random::<u64>());
        let (ns, name, chain) = (format!("test-{nonce}"), format!("test/leaves-nothing:{nonce}"), blobs.layer_digest());
        let connected = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await.unwrap();
        let c = connected.clone().in_namespace(&ns).unwrap();

        let refused = c.clone().leaving_nothing(&name).await.err();
        let made_by_refusal = ctr(&["namespaces", "ls", "-q"]).lines().any(|l| l == ns);

        import_with_no_unpack(&c, &name, &blobs).await;
        let got = async {
            let first = c.clone().leaving_nothing(&name).await?;
            let second = c.clone().leaving_nothing(&name).await?;
            let image = first.unpacked(&name).await?;
            second.unpacked(&name).await?;
            first.release().await?;
            let after_first = c.snapshot_exists(&chain).await?;
            second.create_container("unit", &image, &serde_json::json!({}), HashMap::new()).await?;
            second.remove("unit").await?;
            second.release().await?;
            Ok::<_, String>(after_first)
        }
        .await;
        let config = c.content().info(c.req(content::InfoRequest { digest: blobs.config_digest() })).await.map(|r| r.into_inner().info.unwrap_or_default().labels);
        let snapshots = c.snapshot_list(vec![]).await;
        let held = c.lease_list(vec![]).await;
        let containers = c.containers().list(c.req(containers::ListContainersRequest { filters: vec![] })).await.map(|r| r.into_inner().containers.len());
        let elsewhere = connected.has_image(&name).await;

        // Whatever is left goes, then the image with its content, then the namespace.
        let _ = c.remove("unit").await;
        for (id, _) in held.iter().flatten() {
            let _ = c.delete_lease(id).await;
        }
        let _ = ImagesClient::new(c.channel.clone())
            .delete(c.req(images::DeleteImageRequest { name: name.clone(), sync: true, ..Default::default() }))
            .await;
        ctr(&["namespaces", "rm", &ns]);
        let namespace_left = ctr(&["namespaces", "ls", "-q"]).lines().any(|l| l == ns);

        let refused = refused.expect("a namespace that does not hold the image is an error");
        assert!(refused.contains(&name) && refused.contains(&ns), "{refused}");
        assert!(!made_by_refusal, "a namespace that did not exist was made");
        assert!(got.unwrap(), "the first client's end took the layer the second holds");
        assert!(!config.unwrap().contains_key(&format!("containerd.io/gc.ref.snapshot.{SNAPSHOTTER}")), "the image's config was labelled");
        assert_eq!((snapshots.unwrap(), held.unwrap(), containers.unwrap()), (vec![], vec![], 0));
        assert!(!elsewhere, "the namespace drome holds the image");
        assert!(!namespace_left, "the test's namespace could not be removed");
    }

    /// A client leaving nothing that never releases, as of a check that is killed: once its lease
    /// has expired, a collection removes the lease and, of two images it unpacked, the layer that
    /// nothing else keeps. The layer under a unit it left stays while that unit's container does,
    /// and goes once it is removed. Against this host's containerd.
    #[tokio::test]
    async fn a_killed_clients_layers_go_with_its_lease_but_for_those_under_a_unit_it_left() {
        async fn collect(c: &Containerd) {
            let id = c.create_lease(LEASE).await.unwrap();
            LeasesClient::new(c.channel.clone()).delete(c.req(leases::DeleteRequest { id, sync: true })).await.unwrap();
        }
        let nonce = format!("{:016x}", rand::random::<u64>());
        let ns = format!("test-{nonce}");
        let c = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await.unwrap().in_namespace(&ns).unwrap();
        let mut made = Vec::new();
        for what in ["alone", "under-a-unit"] {
            let mut loop_bin = vec![0u8; 1 << 20];
            rand::fill(&mut loop_bin[..]);
            let blobs = crate::image::agent_image(&loop_bin);
            let name = format!("test/killed-{what}:{nonce}");
            import_with_no_unpack(&c, &name, &blobs).await;
            made.push((name, blobs.layer_digest()));
        }
        let (alone, under) = (made[0].1.clone(), made[1].1.clone());
        let got = async {
            // Dropped at the end of this block, never released: all that containerd sees of a kill.
            let lease = {
                let killed = c.clone().leaving_nothing_for(&made[0].0, Duration::from_secs(10)).await?;
                killed.unpacked(&made[0].0).await?;
                let image = killed.unpacked(&made[1].0).await?;
                killed.create_container("unit", &image, &serde_json::json!({}), HashMap::new()).await?;
                killed.lease.clone().unwrap_or_default()
            };
            collect(&c).await;
            let held = (c.snapshot_exists(&alone).await?, c.snapshot_exists(&under).await?);
            let since = tokio::time::Instant::now();
            let mut expired = false;
            while !expired && since.elapsed() < Duration::from_secs(60) {
                tokio::time::sleep(Duration::from_secs(1)).await;
                collect(&c).await;
                expired = !c.lease_list(vec![]).await?.iter().any(|(id, _)| *id == lease);
            }
            let after = (c.snapshot_exists(&alone).await?, c.snapshot_exists(&under).await?);
            c.remove("unit").await?;
            collect(&c).await;
            Ok::<_, String>((held, expired, after, c.snapshot_exists(&under).await?))
        }
        .await;

        let _ = c.remove("unit").await;
        for (id, _) in c.lease_list(vec![]).await.iter().flatten() {
            let _ = c.delete_lease(id).await;
        }
        for (name, _) in &made {
            let _ = ImagesClient::new(c.channel.clone())
                .delete(c.req(images::DeleteImageRequest { name: name.clone(), sync: true, ..Default::default() }))
                .await;
        }
        ctr(&["namespaces", "rm", &ns]);
        let namespace_left = ctr(&["namespaces", "ls", "-q"]).lines().any(|l| l == ns);

        let (held, expired, after, at_last) = got.unwrap();
        assert_eq!(held, (true, true), "the lease keeps both layers while it lasts");
        assert!(expired, "the lease is collected once it has expired");
        assert_eq!(after, (false, true), "the layer alone goes with the lease, the one under the unit stays");
        assert!(!at_last, "the layer goes with the unit");
        assert!(!namespace_left, "the test's namespace could not be removed");
    }

    #[test]
    fn what_no_header_can_carry_names_no_namespace() {
        let runtime = tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap();
        let _in = runtime.enter();
        let c = Containerd::unconnected(Path::new("/nowhere.sock"));
        assert!(c.clone().in_namespace("academia-ci").is_ok());
        assert!(c.in_namespace("a\nb").err().unwrap().contains("a\\nb"));
    }

    /// An image another client imported with no unpack (`ctr images import --no-unpack`), its
    /// config naming no snapshot, is unpacked by several units at once: every unpack succeeds,
    /// one extraction is all there is, none is left behind, and the config then names the
    /// unpacked layer, so containerd's garbage collector keeps it. Against this host's
    /// containerd, with an image no one has imported.
    #[tokio::test(flavor = "multi_thread", worker_threads = 4)]
    async fn an_image_imported_with_no_unpack_is_unpacked_once_and_kept() {
        const UNPACKS: usize = 6;
        let mut loop_bin = vec![0u8; 8 << 20];
        rand::fill(&mut loop_bin[..]);
        let blobs = std::sync::Arc::new(crate::image::agent_image(&loop_bin));
        let name = format!("drome-test/no-unpack:{:016x}", rand::random::<u64>());
        let c = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await.unwrap();
        let chain = blobs.layer_digest();
        import_with_no_unpack(&c, &name, &blobs).await;

        let start = std::sync::Arc::new(tokio::sync::Barrier::new(UNPACKS));
        let mut unpacks = Vec::new();
        for _ in 0..UNPACKS {
            let (name, start) = (name.clone(), start.clone());
            unpacks.push(tokio::spawn(async move {
                let c = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await?;
                start.wait().await;
                c.unpacked(&name).await
            }));
        }
        let mut results = Vec::new();
        for u in unpacks {
            results.push(u.await.expect("an unpack does not panic"));
        }
        let config = c.content().info(c.req(content::InfoRequest { digest: blobs.config_digest() })).await.unwrap().into_inner().info.unwrap();
        let left: Vec<String> = c
            .snapshot_list(vec![])
            .await
            .unwrap()
            .into_iter()
            .map(|(key, _)| key)
            .filter(|key| key.starts_with("extract-") && key.ends_with(&chain))
            .collect();
        // A collection, now: deleting a lease synchronously runs one.
        let lease = format!("drome-test-{:016x}", rand::random::<u64>());
        LeasesClient::new(c.channel.clone()).create(c.req(leases::CreateRequest { id: lease.clone(), labels: HashMap::new() })).await.unwrap();
        LeasesClient::new(c.channel.clone()).delete(c.req(leases::DeleteRequest { id: lease, sync: true })).await.unwrap();
        let kept = c.snapshot_exists(&chain).await.unwrap();

        let _ = ImagesClient::new(c.channel.clone())
            .delete(c.req(images::DeleteImageRequest { name: name.clone(), sync: true, ..Default::default() }))
            .await;
        for r in &results {
            assert_eq!(r.as_ref().expect("every unpack succeeds").chain_id, chain);
        }
        assert_eq!(config.labels.get(&format!("containerd.io/gc.ref.snapshot.{SNAPSHOTTER}")), Some(&chain), "the config names its unpacked layer");
        assert!(left.is_empty(), "no extraction is left behind: {left:?}");
        assert!(kept, "the unpacked layer outlives a garbage collection");
    }

    /// Another unpack of a layer commits between this one finding the layer missing and this
    /// one preparing its key, which that commit has just freed (#233): this one then extracts
    /// nothing, says so, and leaves no extraction behind. The interleaving forced: the layer is
    /// unpacked first, then the extraction is tried as if the earlier check had found it missing.
    /// Against this host's containerd, with a layer no one has unpacked.
    #[tokio::test]
    async fn a_layer_committed_by_another_unpack_before_this_ones_prepare_is_not_extracted_again() {
        let mut loop_bin = vec![0u8; 1 << 20];
        rand::fill(&mut loop_bin[..]);
        let blobs = crate::image::agent_image(&loop_bin);
        let chain = blobs.layer_digest();
        let key = format!("extract-drome {chain}");
        let c = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await.unwrap();
        let extractions = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
        let got = c
            .leased(|c| {
                let (layer, chain, key, extractions) = (blobs.layer.clone(), chain.clone(), key.clone(), extractions.clone());
                async move {
                    let desc = c.write_blob(&layer, HashMap::new()).await?;
                    let layer = serde_json::json!({"mediaType": crate::image::LAYER, "digest": desc.digest, "size": desc.size});
                    let first = c.unpack_layer("race", &layer, &chain, String::new(), None).await?;
                    let count = move || {
                        extractions.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                    };
                    let second = c.extract_layer("race", &layer, &chain, &key, "", Some(&count)).await?;
                    Ok((first, second))
                }
            })
            .await;
        let left = c.snapshot_exists(&key).await.unwrap();
        let _ = c.remove_snapshot(&key).await;
        let _ = c.remove_snapshot(&chain).await;
        assert_eq!(got.unwrap(), (true, Some(false)), "the first unpack extracts the layer, the second does not");
        assert_eq!(extractions.load(std::sync::atomic::Ordering::SeqCst), 0, "the layer is extracted once");
        assert!(!left, "no extraction is left behind");
    }

    /// An extraction cut off by a crash or a power loss is left by an earlier run of its drome,
    /// and that drome's next start finds it among what to remove; never an extraction of this
    /// run, of another drome, or of another tool. Against this host's containerd.
    ///
    /// The snapshots are prepared under a lease, as `unpack_layer` prepares an extraction: one a
    /// crash cuts off stays held by its lease until it expires. Without one, containerd's garbage
    /// collection, which any removal on the host starts, may delete them before they are listed
    /// (#320).
    #[tokio::test]
    async fn an_extraction_cut_off_by_a_crash_is_removed_by_its_dromes_next_start() {
        let c = Containerd::connect(Path::new("/run/containerd/containerd.sock")).await.unwrap();
        // As `serve` names a drome: by a digest of its state directory.
        let instance = format!("{:016x}", rand::random::<u64>());
        let key = |who: &str| format!("extract-drome sha256:{who}{:016x}", rand::random::<u64>());
        let crashed = key("crashed");
        let current = key("current");
        let other_drome = key("other");
        let other_tool = format!("extract-{:016x} sha256:{:064x}", rand::random::<u64>(), 0);
        let (keys, instance_) = ([crashed.clone(), current.clone(), other_drome.clone(), other_tool.clone()], instance.clone());
        let left = c
            .leased(|l| async move {
                let as_run = |instance: &str, run: &str| Containerd {
                    owner: HashMap::from([(INSTANCE.to_string(), instance.to_string()), (RUN.to_string(), run.to_string())]),
                    ..l.clone()
                };
                as_run(&instance_, "an-earlier-run").prepare_extract(&crashed, "").await.unwrap();
                l.clone().owned_by(&instance_).prepare_extract(&current, "").await.unwrap();
                as_run(&format!("{:016x}", rand::random::<u64>()), "an-earlier-run").prepare_extract(&other_drome, "").await.unwrap();
                l.prepare_extract(&other_tool, "").await.unwrap();
                l.clone().owned_by(&instance_).snapshots_left(&instance_).await
            })
            .await;
        for k in &keys {
            let _ = c.remove_snapshot(k).await;
        }
        assert_eq!(left.unwrap(), vec![keys[0].clone()]);
    }
}
