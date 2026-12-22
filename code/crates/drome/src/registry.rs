// SPDX-License-Identifier: Apache-2.0

//! An image drome fetches (ARCHITECTURE.md, "An image drome fetches"): a program node's `image`
//! of the form `host:port/name:tag` or `host:port/name@sha256:...` that no containerd holds is
//! pulled from that registry by drome, which writes what it fetched into containerd's content
//! store. Only the read half of the distribution protocol is spoken: the manifest, the config and
//! the layers, each checked against its digest. A registry named by `--insecure-registry` is
//! spoken to over plain HTTP; any other is HTTPS, which this build has no client for yet.
use serde_json::Value;

use crate::{canon, image};

const MANIFEST_TYPES: &str = "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json, \
     application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json";

/// An image reference split into the registry it names, the repository and the tag or digest.
#[derive(Debug, PartialEq)]
pub struct Reference {
    pub host: String,
    pub repository: String,
    pub reference: String,
}

/// The registry an image is named for, if it names one: a first path segment holding a port or
/// a dot, or `localhost`, as an image reference does (the distribution spec's convention).
pub fn parse(image: &str) -> Option<Reference> {
    let (host, rest) = image.split_once('/')?;
    if !(host.contains(':') || host.contains('.') || host == "localhost") {
        return None;
    }
    let (repository, reference) = match rest.split_once('@') {
        Some((r, digest)) => (r.to_string(), digest.to_string()),
        None => match rest.rsplit_once(':').filter(|(_, tag)| !tag.contains('/')) {
            Some((r, tag)) => (r.to_string(), tag.to_string()),
            None => (rest.to_string(), "latest".to_string()),
        },
    };
    if repository.is_empty() || reference.is_empty() {
        return None;
    }
    Some(Reference { host: host.into(), repository, reference })
}

/// What was fetched: the manifest for this platform, its config, and its layers in order.
pub struct Fetched {
    pub manifest: Vec<u8>,
    pub media_type: String,
    pub config: Vec<u8>,
    pub layers: Vec<Vec<u8>>,
}

impl Fetched {
    pub fn digest(&self) -> String {
        format!("sha256:{}", canon::sha256(&self.manifest))
    }
}

async fn get(http: &reqwest::Client, url: &str, accept: Option<&str>) -> Result<Vec<u8>, String> {
    let mut req = http.get(url);
    if let Some(a) = accept {
        req = req.header("Accept", a);
    }
    let resp = req.send().await.map_err(|e| format!("{url}: {e}"))?;
    if !resp.status().is_success() {
        return Err(format!("{url}: the registry answered {}", resp.status()));
    }
    Ok(resp.bytes().await.map_err(|e| format!("{url}: {e}"))?.to_vec())
}

fn checked(data: Vec<u8>, digest: &str, what: &str) -> Result<Vec<u8>, String> {
    let got = format!("sha256:{}", canon::sha256(&data));
    if got != digest {
        return Err(format!("the registry served {what} whose digest is {got}, not {digest}"));
    }
    Ok(data)
}

fn digest_of(v: &Value, what: &str) -> Result<String, String> {
    v["digest"].as_str().map(str::to_string).ok_or_else(|| format!("the manifest names no digest for {what}"))
}

/// Fetches the image `r` names from its registry, over plain HTTP when `insecure` lists it.
pub async fn fetch(http: &reqwest::Client, insecure: &[String], r: &Reference) -> Result<Fetched, String> {
    if !insecure.contains(&r.host) {
        return Err(format!(
            "the registry {} is not named by --insecure-registry, so drome would speak HTTPS to it, which drome does not do with a registry yet",
            r.host
        ));
    }
    let base = format!("http://{}/v2/{}", r.host, r.repository);
    let mut reference = r.reference.clone();
    // An index names a manifest for each platform; this host's is the one that is fetched.
    for _ in 0..2 {
        let url = format!("{base}/manifests/{reference}");
        let bytes = get(http, &url, Some(MANIFEST_TYPES)).await?;
        if reference.starts_with("sha256:") {
            checked(bytes.clone(), &reference, "a manifest")?;
        }
        let manifest: Value = serde_json::from_slice(&bytes).map_err(|e| format!("{url}: the manifest is not JSON: {e}"))?;
        if let Some(entries) = manifest["manifests"].as_array() {
            let arch = image::arch();
            let entry = entries
                .iter()
                .find(|m| m["platform"]["os"] == "linux" && m["platform"]["architecture"] == arch)
                .ok_or_else(|| format!("{url}: the index has no manifest for linux/{arch}"))?;
            reference = digest_of(entry, "linux manifest")?;
            continue;
        }
        let media_type = manifest["mediaType"].as_str().unwrap_or(image::MANIFEST).to_string();
        let config = checked(
            get(http, &format!("{base}/blobs/{}", digest_of(&manifest["config"], "its config")?), None).await?,
            &digest_of(&manifest["config"], "its config")?,
            "the config",
        )?;
        let mut layers = Vec::new();
        for l in manifest["layers"].as_array().into_iter().flatten() {
            let digest = digest_of(l, "a layer")?;
            layers.push(checked(get(http, &format!("{base}/blobs/{digest}"), None).await?, &digest, "a layer")?);
        }
        // A manifest fetched by tag is the bytes the registry served, so the digest recorded is
        // that of those bytes.
        return Ok(Fetched { manifest: bytes, media_type, config, layers });
    }
    Err(format!("{}: the index names another index", r.host))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_image_names_its_registry_by_a_port_a_dot_or_localhost() {
        assert_eq!(
            parse("127.0.0.1:5000/drome-test/program:t1"),
            Some(Reference { host: "127.0.0.1:5000".into(), repository: "drome-test/program".into(), reference: "t1".into() })
        );
        assert_eq!(
            parse("reg.example/a/b@sha256:abc"),
            Some(Reference { host: "reg.example".into(), repository: "a/b".into(), reference: "sha256:abc".into() })
        );
        assert_eq!(parse("localhost/x").map(|r| r.reference), Some("latest".into()));
        assert_eq!(parse("busybox"), None);
        assert_eq!(parse("library/busybox:1"), None);
    }
}
