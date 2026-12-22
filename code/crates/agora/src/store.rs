// SPDX-License-Identifier: Apache-2.0

//! What the agora holds (ARCHITECTURE.md, "The service (area 10.9)"): one SQLite file under
//! `--state`, with who its participants are, its conversations, who joined each, and each
//! conversation's messages, numbered in the transaction that inserts them.
//!
//! The file is written with a rollback journal and `secure_delete`, never a write-ahead log: an
//! erased message's text is overwritten in the file when its erasure commits, and no second file
//! keeps it (FS-822).
use std::path::Path;
use std::sync::Mutex;

use rusqlite::{Connection, OptionalExtension, TransactionBehavior, params};
use sha2::{Digest, Sha256};

/// The most bytes a message of a conversation created without `maxBytes` may have (FS-816).
pub const MAX_BYTES: u64 = 65_536;

const SCHEMA: &str = r#"
CREATE TABLE IF NOT EXISTS participant (
    name TEXT PRIMARY KEY,
    token_sha256 TEXT NOT NULL UNIQUE,
    admin INTEGER NOT NULL,
    vouches INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS conversation (
    name TEXT PRIMARY KEY,
    max_bytes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS joined (
    conversation TEXT NOT NULL,
    participant TEXT NOT NULL,
    PRIMARY KEY (conversation, participant)
);
CREATE TABLE IF NOT EXISTS message (
    conversation TEXT NOT NULL,
    seq INTEGER NOT NULL,
    participant TEXT NOT NULL,
    "as" TEXT,
    at TEXT NOT NULL,
    text TEXT,
    key TEXT,
    erased INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (conversation, seq)
);
CREATE UNIQUE INDEX IF NOT EXISTS message_key ON message (conversation, key) WHERE key IS NOT NULL;
"#;

/// Who a token names.
#[derive(Clone, Debug, PartialEq)]
pub struct Participant {
    pub name: String,
    pub admin: bool,
    pub vouches: bool,
}

/// A message as `messages` gives it.
#[derive(Clone, Debug, PartialEq)]
pub struct Message {
    pub seq: u64,
    pub participant: String,
    pub as_: Option<String>,
    pub at: String,
    /// None for a message that was erased.
    pub text: Option<String>,
    pub erased: bool,
}

/// Why a tool refuses: the word its error result begins with, and the rest of its text.
#[derive(Clone, Debug, PartialEq)]
pub enum Refusal {
    NotFound(String),
    NotJoined(String),
    NotAdmin(String),
    NotVouching(String),
    TooLong { bytes: u64, max: u64, conversation: String },
}

impl Refusal {
    pub fn word(&self) -> &'static str {
        match self {
            Refusal::NotFound(_) => "not-found",
            Refusal::NotJoined(_) => "not-joined",
            Refusal::NotAdmin(_) => "not-admin",
            Refusal::NotVouching(_) => "not-vouching",
            Refusal::TooLong { .. } => "message-too-long",
        }
    }

    pub fn text(&self) -> String {
        match self {
            Refusal::NotFound(why) | Refusal::NotJoined(why) | Refusal::NotAdmin(why) | Refusal::NotVouching(why) => format!("{}: {why}", self.word()),
            Refusal::TooLong { bytes, max, conversation } => {
                format!("message-too-long: the text is {bytes} bytes, and a message of {conversation} is {max} bytes at most")
            }
        }
    }
}

/// Either a tool's refusal, or a fault of the store itself.
#[derive(Debug)]
pub enum Error {
    Refused(Refusal),
    Store(String),
}

impl From<rusqlite::Error> for Error {
    fn from(e: rusqlite::Error) -> Error {
        Error::Store(e.to_string())
    }
}

impl From<Refusal> for Error {
    fn from(r: Refusal) -> Error {
        Error::Refused(r)
    }
}

pub type Result<T> = std::result::Result<T, Error>;

pub fn sha256_hex(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

fn now() -> String {
    humantime::format_rfc3339_millis(std::time::SystemTime::now()).to_string()
}

pub struct Store {
    conn: Mutex<Connection>,
}

impl Store {
    /// Opens the state directory's file, making both when they are not there.
    pub fn open(state: &Path) -> std::result::Result<Store, String> {
        use std::os::unix::fs::PermissionsExt;
        std::fs::create_dir_all(state).map_err(|e| format!("{}: {e}", state.display()))?;
        let _ = std::fs::set_permissions(state, std::fs::Permissions::from_mode(0o700));
        let path = state.join("agora.db");
        let conn = Connection::open(&path).map_err(|e| format!("{}: {e}", path.display()))?;
        let e = |e: rusqlite::Error| format!("{}: {e}", path.display());
        conn.busy_timeout(std::time::Duration::from_secs(30)).map_err(e)?;
        // A rollback journal, removed at each commit, and freed bytes overwritten: see above.
        conn.query_row("PRAGMA journal_mode = DELETE", [], |_| Ok(())).map_err(e)?;
        conn.execute_batch("PRAGMA secure_delete = ON; PRAGMA synchronous = FULL;").map_err(e)?;
        conn.execute_batch(SCHEMA).map_err(e)?;
        let _ = std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600));
        Ok(Store { conn: Mutex::new(conn) })
    }

    fn conn(&self) -> std::sync::MutexGuard<'_, Connection> {
        self.conn.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// Makes the participant `name` and its token, 32 random bytes in hex, stored as its SHA-256
    /// alone: the token is given here once, and nowhere again (FS-815).
    pub fn add_participant(&self, name: &str, admin: bool, vouches: bool) -> std::result::Result<String, String> {
        let token = hex::encode(rand::random::<[u8; 32]>());
        let made = self.conn().execute(
            "INSERT OR IGNORE INTO participant (name, token_sha256, admin, vouches) VALUES (?1, ?2, ?3, ?4)",
            params![name, sha256_hex(token.as_bytes()), admin, vouches],
        );
        match made {
            Ok(1) => Ok(token),
            Ok(_) => Err(format!("{name} is a participant already: its token was given when it was added")),
            Err(e) => Err(e.to_string()),
        }
    }

    /// The participant the token names, if this agora made it.
    pub fn participant_of(&self, token: &str) -> Result<Option<Participant>> {
        Ok(self
            .conn()
            .query_row("SELECT name, admin, vouches FROM participant WHERE token_sha256 = ?1", params![sha256_hex(token.as_bytes())], |r| {
                Ok(Participant { name: r.get(0)?, admin: r.get(1)?, vouches: r.get(2)? })
            })
            .optional()?)
    }

    /// `create`: the conversation `name`, taking messages of `max_bytes` at most, by an admin.
    /// One already made is answered unchanged: its own `maxBytes`, and true.
    pub fn create(&self, by: &Participant, name: &str, max_bytes: Option<u64>) -> Result<(u64, bool)> {
        if !by.admin {
            return Err(Refusal::NotAdmin(format!("{} was not added with --admin, and only an admin creates a conversation", by.name)).into());
        }
        let mut conn = self.conn();
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if let Some(held) = max_of(&tx, name)? {
            return Ok((held, true));
        }
        let max = max_bytes.unwrap_or(MAX_BYTES);
        tx.execute("INSERT INTO conversation (name, max_bytes) VALUES (?1, ?2)", params![name, max as i64])?;
        tx.commit()?;
        Ok((max, false))
    }

    /// `join` and `leave`: whether it changed anything; a repeat changes nothing (FS-816).
    pub fn join(&self, who: &Participant, conversation: &str, join: bool) -> Result<bool> {
        let mut conn = self.conn();
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        found(&tx, conversation)?;
        let n = if join {
            tx.execute("INSERT OR IGNORE INTO joined (conversation, participant) VALUES (?1, ?2)", params![conversation, who.name])?
        } else {
            tx.execute("DELETE FROM joined WHERE conversation = ?1 AND participant = ?2", params![conversation, who.name])?
        };
        tx.commit()?;
        Ok(n > 0)
    }

    /// `members`: who has joined, by name.
    pub fn members(&self, conversation: &str) -> Result<Vec<String>> {
        let conn = self.conn();
        found(&conn, conversation)?;
        let mut stmt = conn.prepare("SELECT participant FROM joined WHERE conversation = ?1 ORDER BY participant")?;
        let rows = stmt.query_map(params![conversation], |r| r.get(0))?;
        Ok(rows.collect::<rusqlite::Result<_>>()?)
    }

    /// `post`: the message's number, the next after the conversation's last, from 1; or, for a
    /// key the conversation has taken, that message's number, nothing added (FS-817). Whether it
    /// was added is the second.
    pub fn post(&self, who: &Participant, conversation: &str, text: &str, as_: Option<&str>, key: Option<&str>) -> Result<(u64, bool)> {
        let mut conn = self.conn();
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let max = found(&tx, conversation)?;
        joined(&tx, conversation, who)?;
        if as_.is_some() && !who.vouches {
            return Err(Refusal::NotVouching(format!("{} was not added with --vouches, and posts in no other name", who.name)).into());
        }
        if let Some(key) = key {
            let taken: Option<i64> = tx.query_row("SELECT seq FROM message WHERE conversation = ?1 AND key = ?2", params![conversation, key], |r| r.get(0)).optional()?;
            if let Some(seq) = taken {
                return Ok((seq as u64, false));
            }
        }
        if text.len() as u64 > max {
            return Err(Refusal::TooLong { bytes: text.len() as u64, max, conversation: conversation.to_string() }.into());
        }
        let seq: i64 = tx.query_row("SELECT COALESCE(MAX(seq), 0) + 1 FROM message WHERE conversation = ?1", params![conversation], |r| r.get(0))?;
        tx.execute(
            r#"INSERT INTO message (conversation, seq, participant, "as", at, text, key) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)"#,
            params![conversation, seq, who.name, as_, now(), text, key],
        )?;
        tx.commit()?;
        Ok((seq as u64, true))
    }

    /// `messages`: what was posted above `after`, in order, to one who joined (FS-818).
    pub fn messages(&self, who: &Participant, conversation: &str, after: u64) -> Result<Vec<Message>> {
        let conn = self.conn();
        found(&conn, conversation)?;
        joined(&conn, conversation, who)?;
        let mut stmt = conn.prepare_cached(r#"SELECT seq, participant, "as", at, text, erased FROM message WHERE conversation = ?1 AND seq > ?2 ORDER BY seq"#)?;
        let rows = stmt.query_map(params![conversation, after as i64], |r| {
            Ok(Message { seq: r.get::<_, i64>(0)? as u64, participant: r.get(1)?, as_: r.get(2)?, at: r.get(3)?, text: r.get(4)?, erased: r.get(5)? })
        })?;
        Ok(rows.collect::<rusqlite::Result<_>>()?)
    }

    /// `erase`: the text of the message `seq` leaves the state for good, by an admin; its number
    /// stays, and those after it are unchanged (FS-822).
    pub fn erase(&self, by: &Participant, conversation: &str, seq: u64) -> Result<()> {
        if !by.admin {
            return Err(Refusal::NotAdmin(format!("{} was not added with --admin, and only an admin erases a message", by.name)).into());
        }
        let mut conn = self.conn();
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        found(&tx, conversation)?;
        let n = tx.execute("UPDATE message SET text = NULL, erased = 1 WHERE conversation = ?1 AND seq = ?2", params![conversation, seq as i64])?;
        if n == 0 {
            return Err(Refusal::NotFound(format!("{conversation} holds no message {seq}")).into());
        }
        tx.commit()?;
        Ok(())
    }
}

fn max_of(conn: &Connection, conversation: &str) -> rusqlite::Result<Option<u64>> {
    conn.query_row("SELECT max_bytes FROM conversation WHERE name = ?1", params![conversation], |r| r.get::<_, i64>(0)).optional().map(|m| m.map(|m| m as u64))
}

/// The conversation's `maxBytes`, or `not-found` for a name not created.
fn found(conn: &Connection, conversation: &str) -> Result<u64> {
    max_of(conn, conversation)?.ok_or_else(|| Refusal::NotFound(format!("no conversation {conversation} was created here")).into())
}

fn joined(conn: &Connection, conversation: &str, who: &Participant) -> Result<()> {
    let is: Option<i64> = conn.query_row("SELECT 1 FROM joined WHERE conversation = ?1 AND participant = ?2", params![conversation, who.name], |r| r.get(0)).optional()?;
    match is {
        Some(_) => Ok(()),
        None => Err(Refusal::NotJoined(format!("{} has not joined {conversation}", who.name)).into()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn refused<T: std::fmt::Debug>(got: Result<T>) -> &'static str {
        match got {
            Err(Error::Refused(r)) => r.word(),
            other => panic!("not refused: {other:?}"),
        }
    }

    fn agora() -> (tempfile::TempDir, Store, Participant, Participant, Participant) {
        let dir = tempfile::tempdir().unwrap();
        let s = Store::open(dir.path()).unwrap();
        let mut who = Vec::new();
        for (name, admin, vouches) in [("root", true, false), ("ana", false, false), ("d1", false, true)] {
            let token = s.add_participant(name, admin, vouches).unwrap();
            who.push(s.participant_of(&token).unwrap().unwrap());
        }
        let (d1, ana, root) = (who.pop().unwrap(), who.pop().unwrap(), who.pop().unwrap());
        (dir, s, root, ana, d1)
    }

    #[test]
    fn a_participant_is_who_its_token_names_and_its_token_is_not_kept() {
        let (dir, s, root, ana, _) = agora();
        assert!(root.admin && !ana.admin && !ana.vouches);
        assert!(s.participant_of("x").unwrap().is_none());
        assert!(s.add_participant("ana", false, false).is_err());
        let token = s.add_participant("ben", false, false).unwrap();
        assert_eq!(token.len(), 64);
        let file = std::fs::read(dir.path().join("agora.db")).unwrap();
        assert!(!file.windows(token.len()).any(|w| w == token.as_bytes()), "the token is in the file");
    }

    #[test]
    fn a_conversation_is_created_by_an_admin_and_joined_before_it_is_posted_to() {
        let (_dir, s, root, ana, _) = agora();
        assert_eq!(refused(s.create(&ana, "c3", None)), "not-admin");
        assert_eq!(s.create(&root, "c2", None).unwrap(), (MAX_BYTES, false));
        // Made already: answered unchanged, whatever is asked now.
        assert_eq!(s.create(&root, "c2", Some(10)).unwrap(), (MAX_BYTES, true));
        assert_eq!(refused(s.post(&ana, "c2", "early", None, None)), "not-joined");
        assert_eq!(refused(s.messages(&ana, "c9", 0)), "not-found");
        assert_eq!(refused(s.post(&ana, "c9", "x", None, None)), "not-found");
        assert!(s.join(&ana, "c2", true).unwrap());
        assert!(!s.join(&ana, "c2", true).unwrap());
        assert_eq!(s.members("c2").unwrap(), vec!["ana"]);
        assert_eq!(s.post(&ana, "c2", "now", None, None).unwrap(), (1, true));
        assert!(s.join(&ana, "c2", false).unwrap());
        assert!(!s.join(&ana, "c2", false).unwrap());
        assert_eq!(refused(s.messages(&ana, "c2", 0)), "not-joined");
    }

    #[test]
    fn messages_are_numbered_once_each_and_a_key_is_taken_once() {
        let (_dir, s, root, ana, d1) = agora();
        s.create(&root, "c1", Some(10)).unwrap();
        s.join(&ana, "c1", true).unwrap();
        s.join(&d1, "c1", true).unwrap();
        assert_eq!(s.post(&ana, "c1", "a", None, Some("k1")).unwrap(), (1, true));
        assert_eq!(s.post(&ana, "c1", "b", None, None).unwrap(), (2, true));
        assert_eq!(s.post(&ana, "c1", "a", None, Some("k1")).unwrap(), (1, false));
        // Ten bytes are taken, eleven refused, and nothing is added.
        match s.post(&ana, "c1", &"x".repeat(11), None, None) {
            Err(Error::Refused(r @ Refusal::TooLong { bytes: 11, max: 10, .. })) => assert!(r.text().starts_with("message-too-long") && r.text().contains("11") && r.text().contains("10")),
            other => panic!("{other:?}"),
        }
        assert_eq!(s.post(&ana, "c1", &"y".repeat(10), None, None).unwrap().0, 3);
        // In another's name, by one that vouches alone.
        assert_eq!(refused(s.post(&ana, "c1", "hi", Some("ben"), None)), "not-vouching");
        assert_eq!(s.post(&d1, "c1", "hello", Some("p1 n1"), None).unwrap().0, 4);
        let got = s.messages(&ana, "c1", 2).unwrap();
        assert_eq!(got.iter().map(|m| m.seq).collect::<Vec<_>>(), vec![3, 4]);
        assert_eq!((got[1].participant.as_str(), got[1].as_.as_deref()), ("d1", Some("p1 n1")));
        assert!(got.iter().all(|m| !m.at.is_empty() && m.text.is_some() && !m.erased));
    }

    #[test]
    fn an_erased_message_keeps_its_number_and_its_text_leaves_the_file() {
        let (dir, s, root, ana, _) = agora();
        s.create(&root, "c1", None).unwrap();
        s.join(&ana, "c1", true).unwrap();
        let secret = "a secret nobody else wrote down";
        for text in ["a", secret, "b"] {
            s.post(&ana, "c1", text, None, None).unwrap();
        }
        assert_eq!(refused(s.erase(&ana, "c1", 2)), "not-admin");
        assert_eq!(refused(s.erase(&root, "c1", 9)), "not-found");
        s.erase(&root, "c1", 2).unwrap();
        let got = s.messages(&ana, "c1", 0).unwrap();
        assert_eq!(got.iter().map(|m| (m.seq, m.text.as_deref(), m.erased)).collect::<Vec<_>>(), vec![(1, Some("a"), false), (2, None, true), (3, Some("b"), false)]);
        drop(s);
        for entry in std::fs::read_dir(dir.path()).unwrap() {
            let bytes = std::fs::read(entry.unwrap().path()).unwrap();
            assert!(!bytes.windows(secret.len()).any(|w| w == secret.as_bytes()), "a file of the state still holds the text");
        }
        // What it holds is there when it is opened again.
        let s = Store::open(dir.path()).unwrap();
        assert_eq!(s.messages(&ana, "c1", 2).unwrap()[0].text.as_deref(), Some("b"));
    }
}
