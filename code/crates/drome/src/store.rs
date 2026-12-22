// SPDX-License-Identifier: Apache-2.0

//! The store: artifacts in a content-addressed tree, where the reference is the digest (FS-124).
//! Identical content is one artifact (FS-125), and an artifact is never changed once written.
//! Whether a client may read one is the API's to decide; the store only holds bytes.
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use crate::canon;

pub struct Store {
    root: PathBuf,
}

/// How much of an artifact a streamed read holds at once.
const CHUNK: usize = 1 << 20;

/// Why a streamed body was not stored.
#[derive(Debug)]
pub enum Incoming {
    /// The body ended in an error before it was whole: its sender cut it short.
    Cut(String),
    Io(io::Error),
}

impl std::fmt::Display for Incoming {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Incoming::Cut(e) => write!(f, "the body was cut short: {e}"),
            Incoming::Io(e) => write!(f, "{e}"),
        }
    }
}

impl Store {
    pub fn open(root: &Path) -> io::Result<Store> {
        fs::create_dir_all(root)?;
        Ok(Store { root: root.to_path_buf() })
    }

    fn path(&self, digest: &str) -> PathBuf {
        self.root.join(&digest[..2]).join(digest)
    }


    /// Stores `data` and returns its digest. The bytes are on disk, synced, before this returns,
    /// so a record appended afterwards never references an artifact a stop could lose.
    pub fn put(&self, data: &[u8]) -> io::Result<String> {
        let digest = canon::sha256(data);
        let path = self.path(&digest);
        if path.exists() {
            return Ok(digest);
        }
        let dir = path.parent().expect("an artifact has a directory");
        fs::create_dir_all(dir)?;
        let tmp = dir.join(format!(".{digest}.{}", rand::random::<u64>()));
        let mut f = fs::File::create(&tmp)?;
        f.write_all(data)?;
        f.sync_all()?;
        drop(f);
        fs::rename(&tmp, &path)?;
        fs::File::open(dir)?.sync_all()?;
        Ok(digest)
    }

    /// Removes an artifact's bytes: only retention does, once its record is appended (FS-200).
    /// Nothing there is nothing to remove.
    pub fn remove(&self, digest: &str) -> io::Result<()> {
        if !canon::is_digest(digest) {
            return Ok(());
        }
        match fs::remove_file(self.path(digest)) {
            Err(e) if e.kind() != io::ErrorKind::NotFound => Err(e),
            _ => Ok(()),
        }
    }

    /// Whether the store holds `digest`.
    pub fn has(&self, digest: &str) -> bool {
        canon::is_digest(digest) && self.path(digest).is_file()
    }

    /// The file that holds `digest`, and its size, for a reader that streams it rather than
    /// holding it whole (FS-549).
    pub fn file(&self, digest: &str) -> io::Result<Option<(PathBuf, u64)>> {
        if !canon::is_digest(digest) {
            return Ok(None);
        }
        let path = self.path(digest);
        match fs::metadata(&path) {
            Ok(m) => Ok(Some((path, m.len()))),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(e),
        }
    }

    /// An artifact's bytes as a response body that streams them from their file (FS-549), with
    /// its length; None if the store does not hold it.
    pub async fn body(&self, digest: &str) -> io::Result<Option<(axum::body::Body, u64)>> {
        let Some((path, size)) = self.file(digest)? else { return Ok(None) };
        let file = match tokio::fs::File::open(&path).await {
            Ok(f) => f,
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e),
        };
        let stream = futures_util::stream::unfold(file, |mut file| async move {
            use tokio::io::AsyncReadExt;
            let mut buf = vec![0u8; CHUNK];
            match file.read(&mut buf).await {
                Ok(0) => None,
                Ok(n) => {
                    buf.truncate(n);
                    Some((Ok::<_, io::Error>(bytes::Bytes::from(buf)), file))
                }
                Err(e) => Some((Err(e), file)),
            }
        });
        Ok(Some((axum::body::Body::from_stream(stream), size)))
    }

    /// Stores a body as it arrives, never holding it whole (FS-549): written to a temporary file
    /// in the store's own directory and hashed as it goes, then renamed to its digest once whole.
    /// A body cut short stores nothing: its error is `Cut`.
    pub async fn put_stream(&self, body: axum::body::Body) -> Result<String, Incoming> {
        use futures_util::StreamExt;
        let mut w = self.writer().await.map_err(Incoming::Io)?;
        let mut stream = body.into_data_stream();
        while let Some(chunk) = stream.next().await {
            let chunk = match chunk {
                Ok(c) => c,
                Err(e) => {
                    w.abort();
                    return Err(Incoming::Cut(e.to_string()));
                }
            };
            if let Err(e) = w.write(&chunk).await {
                w.abort();
                return Err(Incoming::Io(e));
            }
        }
        w.finish().await.map_err(Incoming::Io)
    }

    /// A writer of one artifact whose bytes arrive in parts (5.21): each part hashed and written as
    /// it comes, the artifact placed under its digest when it is finished, nothing if aborted.
    pub async fn writer(&self) -> io::Result<Writer> {
        let tmp = self.root.join(format!(".incoming-{:016x}", rand::random::<u64>()));
        let file = tokio::fs::File::create(&tmp).await?;
        Ok(Writer { root: self.root.clone(), tmp, file: Some(file), hash: <sha2::Sha256 as sha2::Digest>::new() })
    }

    /// The artifact's size, None if the store does not hold it: what is asked of an artifact that
    /// need not be read (7.10, FS-727).
    pub fn size(&self, digest: &str) -> io::Result<Option<u64>> {
        Ok(self.file(digest)?.map(|(_, n)| n))
    }

    /// The artifact whole if a request of `budget` tokens could carry it, at 16 bytes a token at
    /// the most: None for a larger one, which is not read to find that out (FS-727). One the store
    /// does not hold is empty, as it is to what reads it whole.
    pub fn get_fitting(&self, digest: &str, budget: u64) -> io::Result<Option<Vec<u8>>> {
        match self.size(digest)? {
            Some(n) if n > budget.saturating_mul(16) => Ok(None),
            Some(_) => Ok(Some(self.get(digest)?.unwrap_or_default())),
            None => Ok(Some(Vec::new())),
        }
    }

    /// The artifact's first `head` bytes and its last `tail`, read from the two ends of its file,
    /// and its size (FS-728); None if the store does not hold it.
    pub fn ends(&self, digest: &str, head: usize, tail: usize) -> io::Result<Option<(Vec<u8>, Vec<u8>, u64)>> {
        use std::io::{Read, Seek, SeekFrom};
        let Some((path, size)) = self.file(digest)? else { return Ok(None) };
        let mut f = match fs::File::open(&path) {
            Ok(f) => f,
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e),
        };
        let mut first = vec![0u8; (head as u64).min(size) as usize];
        f.read_exact(&mut first)?;
        let mut last = vec![0u8; (tail as u64).min(size) as usize];
        f.seek(SeekFrom::Start(size - last.len() as u64))?;
        f.read_exact(&mut last)?;
        Ok(Some((first, last, size)))
    }

    /// Stores what `from` gives to its end, never holding it whole (FS-727): hashed as it is
    /// written to a temporary file, then placed under its digest. The digest and the size.
    pub fn put_reader(&self, mut from: impl io::Read) -> io::Result<(String, u64)> {
        let tmp = self.root.join(format!(".incoming-{:016x}", rand::random::<u64>()));
        let mut hash = <sha2::Sha256 as sha2::Digest>::new();
        let written = (|| {
            let mut file = fs::File::create(&tmp)?;
            let mut buf = vec![0u8; CHUNK];
            let mut size = 0u64;
            loop {
                let n = match from.read(&mut buf) {
                    Ok(0) => break,
                    Ok(n) => n,
                    Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
                    Err(e) => return Err(e),
                };
                sha2::Digest::update(&mut hash, &buf[..n]);
                file.write_all(&buf[..n])?;
                size += n as u64;
            }
            file.sync_all()?;
            Ok(size)
        })();
        let size = match written {
            Ok(size) => size,
            Err(e) => {
                let _ = fs::remove_file(&tmp);
                return Err(e);
            }
        };
        let digest = hex::encode(sha2::Digest::finalize(hash));
        let path = self.path(&digest);
        if path.exists() {
            let _ = fs::remove_file(&tmp);
            return Ok((digest, size));
        }
        let dir = path.parent().expect("an artifact has a directory");
        let placed = fs::create_dir_all(dir).and_then(|_| fs::rename(&tmp, &path)).and_then(|_| fs::File::open(dir)?.sync_all());
        if let Err(e) = placed {
            let _ = fs::remove_file(&tmp);
            return Err(e);
        }
        Ok((digest, size))
    }

    /// The artifact whole, in memory: only for what drome must hold as text or JSON (FS-727).
    pub fn get(&self, digest: &str) -> io::Result<Option<Vec<u8>>> {
        if !canon::is_digest(digest) {
            return Ok(None);
        }
        match fs::read(self.path(digest)) {
            Ok(data) => Ok(Some(data)),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(e),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn identical_content_is_one_artifact() {
        let dir = tempfile::tempdir().unwrap();
        let store = Store::open(dir.path()).unwrap();
        let a = store.put(b"same").unwrap();
        let b = store.put(b"same").unwrap();
        assert_eq!(a, b);
        let files: Vec<_> = walk(dir.path());
        assert_eq!(files.len(), 1, "{files:?}");
    }

    /// 7.10, FS-727 and FS-728: what need not be held whole is asked for by its size, read from
    /// its two ends, or stored as it is read.
    #[test]
    fn an_artifact_is_sized_read_at_its_ends_and_stored_from_a_reader() {
        let dir = tempfile::tempdir().unwrap();
        let store = Store::open(dir.path()).unwrap();
        let data: Vec<u8> = (0..3 * CHUNK + 17).map(|i| (i % 251) as u8).collect();
        let (digest, size) = store.put_reader(&data[..]).unwrap();
        assert_eq!((digest.as_str(), size), (canon::sha256(&data).as_str(), data.len() as u64));
        assert_eq!(store.put_reader(&data[..]).unwrap().0, digest);
        assert_eq!(walk(dir.path()).len(), 1);
        assert_eq!(store.size(&digest).unwrap(), Some(size));
        let (head, tail, n) = store.ends(&digest, 10, 7).unwrap().unwrap();
        assert_eq!((&head[..], &tail[..], n), (&data[..10], &data[data.len() - 7..], size));
        // Shorter than what is asked of it, each end is the whole.
        let small = store.put(b"abc").unwrap();
        assert_eq!(store.ends(&small, 10, 2).unwrap().unwrap(), (b"abc".to_vec(), b"bc".to_vec(), 3));
        // Read whole only if a budget could hold it, at 16 bytes a token; absent, empty.
        assert_eq!(store.get_fitting(&small, 1).unwrap().as_deref(), Some(&b"abc"[..]));
        assert_eq!(store.get_fitting(&digest, 1).unwrap(), None);
        assert_eq!(store.get_fitting(&digest, u64::MAX).unwrap().map(|b| b.len()), Some(data.len()));
        let absent = canon::sha256(b"never stored");
        assert_eq!(store.get_fitting(&absent, 1).unwrap(), Some(vec![]));
        assert_eq!((store.size(&absent).unwrap(), store.ends(&absent, 1, 1).unwrap()), (None, None));
    }

    #[test]
    fn what_is_not_a_digest_finds_nothing() {
        let dir = tempfile::tempdir().unwrap();
        let store = Store::open(dir.path()).unwrap();
        assert_eq!(store.get("../../etc/passwd").unwrap(), None);
        assert_eq!(store.get(&canon::sha256(b"never stored")).unwrap(), None);
    }

    #[tokio::test]
    async fn a_streamed_body_is_stored_under_its_digest_and_read_back_as_a_stream() {
        use futures_util::StreamExt;
        let dir = tempfile::tempdir().unwrap();
        let store = Store::open(dir.path()).unwrap();
        let chunks: Vec<Result<bytes::Bytes, std::io::Error>> = (0..5u8).map(|i| Ok(bytes::Bytes::from(vec![i; CHUNK + 7]))).collect();
        let whole: Vec<u8> = (0..5u8).flat_map(|i| vec![i; CHUNK + 7]).collect();
        let digest = store.put_stream(axum::body::Body::from_stream(futures_util::stream::iter(chunks))).await.unwrap();
        assert_eq!(digest, canon::sha256(&whole));
        assert_eq!(store.get(&digest).unwrap().as_deref(), Some(&whole[..]));
        let (body, size) = store.body(&digest).await.unwrap().unwrap();
        assert_eq!(size, whole.len() as u64);
        let mut read = Vec::new();
        let mut s = body.into_data_stream();
        while let Some(c) = s.next().await {
            read.extend_from_slice(&c.unwrap());
        }
        assert_eq!(read, whole);
        assert_eq!(walk(dir.path()).len(), 1, "no temporary file is left");
    }

    #[tokio::test]
    async fn a_body_cut_short_stores_nothing() {
        let dir = tempfile::tempdir().unwrap();
        let store = Store::open(dir.path()).unwrap();
        let chunks: Vec<Result<bytes::Bytes, std::io::Error>> =
            vec![Ok(bytes::Bytes::from_static(b"the start")), Err(std::io::Error::new(std::io::ErrorKind::UnexpectedEof, "gone"))];
        let got = store.put_stream(axum::body::Body::from_stream(futures_util::stream::iter(chunks))).await;
        assert!(matches!(got, Err(Incoming::Cut(_))), "{got:?}");
        assert!(walk(dir.path()).is_empty(), "{:?}", walk(dir.path()));
        assert!(store.body(&canon::sha256(b"the start")).await.unwrap().is_none());
    }

    fn walk(dir: &Path) -> Vec<PathBuf> {
        let mut out = Vec::new();
        for e in fs::read_dir(dir).unwrap() {
            let p = e.unwrap().path();
            if p.is_dir() { out.extend(walk(&p)) } else { out.push(p) }
        }
        out
    }

    proptest! {
        #[test]
        fn a_digest_resolves_to_the_bytes_stored(data in prop::collection::vec(any::<u8>(), 0..512)) {
            let dir = tempfile::tempdir().unwrap();
            let store = Store::open(dir.path()).unwrap();
            let d = store.put(&data).unwrap();
            prop_assert_eq!(&d, &canon::sha256(&data));
            prop_assert_eq!(store.get(&d).unwrap(), Some(data));
        }
    }
}

/// One artifact being written (`Store::writer`).
pub struct Writer {
    root: PathBuf,
    tmp: PathBuf,
    file: Option<tokio::fs::File>,
    hash: sha2::Sha256,
}

impl Writer {
    pub async fn write(&mut self, part: &[u8]) -> io::Result<()> {
        use tokio::io::AsyncWriteExt;
        sha2::Digest::update(&mut self.hash, part);
        self.file.as_mut().expect("a writer not finished").write_all(part).await
    }

    /// The digest of what was written so far.
    pub fn digest(&self) -> String {
        hex::encode(sha2::Digest::finalize(self.hash.clone()))
    }

    /// Syncs the bytes and places them under their digest: the digest.
    pub async fn finish(mut self) -> io::Result<String> {
        let file = self.file.take().expect("a writer finished once");
        let synced = file.sync_all().await;
        drop(file);
        if let Err(e) = synced {
            let _ = fs::remove_file(&self.tmp);
            return Err(e);
        }
        let digest = hex::encode(sha2::Digest::finalize(std::mem::take(&mut self.hash)));
        let path = self.root.join(&digest[..2]).join(&digest);
        if path.exists() {
            let _ = fs::remove_file(&self.tmp);
            return Ok(digest);
        }
        let dir = path.parent().expect("an artifact has a directory");
        let placed = fs::create_dir_all(dir).and_then(|_| fs::rename(&self.tmp, &path)).and_then(|_| fs::File::open(dir)?.sync_all());
        if let Err(e) = placed {
            let _ = fs::remove_file(&self.tmp);
            return Err(e);
        }
        Ok(digest)
    }

    /// Drops what was written.
    pub fn abort(mut self) {
        self.file.take();
        let _ = fs::remove_file(&self.tmp);
    }
}

impl Drop for Writer {
    fn drop(&mut self) {
        // Neither finished nor aborted: an import cut short.
        if self.file.take().is_some() {
            let _ = fs::remove_file(&self.tmp);
        }
    }
}
