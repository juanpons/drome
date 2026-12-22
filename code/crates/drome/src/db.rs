// SPDX-License-Identifier: Apache-2.0

//! The one SQLite database (ARCHITECTURE.md, "The database"): the log as one table with a hash
//! chain, the current state beside it, applied in the transaction that appends, and the objects
//! registered through the API.
//!
//! One connection writes, under a lock, in `BEGIN IMMEDIATE` transactions, so no two appends to a
//! job can race for a number. Another reads, so status, the doubles' look at the log and the
//! runner's reads never wait for a writer (WAL).
use std::path::Path;
use std::sync::Mutex;

use rusqlite::{Connection, OptionalExtension, Transaction, params};
use serde::Serialize;
use serde_json::{Value, json};

use crate::canon;
use crate::records::{self, Record};
use crate::texts;

/// How a question's `closed` column holds a re-application's closing: this, then the
/// `reapplied` record's seq (FS-436).
pub const REAPPLIED_PREFIX: &str = "reapplied:";

/// The project of every object declared before section 6, and of a caller who is a member of no
/// other (6.1).
pub const DEFAULT: &str = "default";
/// The project whose objects every project reads and none changes (FS-298).
pub const SHARED: &str = "shared";
/// The project of a `Project`, which belongs to none.
pub const PROJECTLESS: &str = "";

/// Why an object could not be registered.
#[derive(Debug)]
pub enum RegisterError {
    /// The project already holds that version of that kind and name (FS-297).
    Exists(u64),
    Sql(rusqlite::Error),
}

impl std::fmt::Display for RegisterError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            RegisterError::Exists(v) => write!(f, "version {v} is already registered"),
            RegisterError::Sql(e) => write!(f, "{e}"),
        }
    }
}

impl From<rusqlite::Error> for RegisterError {
    fn from(e: rusqlite::Error) -> Self {
        RegisterError::Sql(e)
    }
}

pub const ZERO_HASH: &str = "0000000000000000000000000000000000000000000000000000000000000000";

const MIGRATIONS: &[&str] = &[r#"
CREATE TABLE log (
    job_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    kind TEXT NOT NULL,
    at TEXT NOT NULL,
    claim TEXT NOT NULL,
    body TEXT NOT NULL,
    prev TEXT NOT NULL,
    hash TEXT NOT NULL,
    PRIMARY KEY (job_id, seq)
) WITHOUT ROWID;
CREATE TRIGGER log_appends_only_update BEFORE UPDATE ON log
    BEGIN SELECT RAISE(ABORT, 'the job log is append-only'); END;
CREATE TRIGGER log_appends_only_delete BEFORE DELETE ON log
    BEGIN SELECT RAISE(ABORT, 'the job log is append-only'); END;

-- Every version of every Tool and Model registered through the API. History: insert-only.
CREATE TABLE object_version (
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    manifest TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (kind, name, version)
);
CREATE TRIGGER object_version_insert_only_update BEFORE UPDATE ON object_version
    BEGIN SELECT RAISE(ABORT, 'object versions are never edited'); END;
CREATE TRIGGER object_version_insert_only_delete BEFORE DELETE ON object_version
    BEGIN SELECT RAISE(ABORT, 'object versions are never edited'); END;

-- Current state, a cache of the log: every row can be recomputed from it.
CREATE TABLE job (
    job_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    declaration TEXT NOT NULL,
    state TEXT NOT NULL,
    outcome TEXT,
    cancelled INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX job_by_name ON job (name);
CREATE TABLE node (
    job_id TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    model TEXT,
    tools TEXT NOT NULL,
    state TEXT NOT NULL,
    outcome TEXT,
    PRIMARY KEY (job_id, name)
);
CREATE TABLE attempt (
    job_id TEXT NOT NULL,
    attempt TEXT NOT NULL,
    node TEXT NOT NULL,
    replaces TEXT,
    outcome TEXT,
    class TEXT,
    output TEXT,
    seq INTEGER NOT NULL,
    PRIMARY KEY (job_id, attempt)
);
CREATE TABLE call (
    job_id TEXT NOT NULL,
    call TEXT NOT NULL,
    attempt TEXT NOT NULL,
    target_kind TEXT NOT NULL,
    target_name TEXT NOT NULL,
    target_version INTEGER NOT NULL,
    class TEXT,
    from_response TEXT,
    from_index INTEGER,
    arguments TEXT NOT NULL,
    state TEXT NOT NULL,
    outcome TEXT,
    output TEXT,
    content TEXT,
    seq INTEGER NOT NULL,
    PRIMARY KEY (job_id, call)
);
CREATE INDEX call_by_attempt ON call (job_id, attempt, seq);
CREATE TABLE question (
    job_id TEXT NOT NULL,
    question TEXT NOT NULL,
    node TEXT NOT NULL,
    addressed_to TEXT NOT NULL,
    names TEXT,
    open INTEGER NOT NULL,
    PRIMARY KEY (job_id, question)
);
-- What a client may read: the artifacts a record references, by what references them.
CREATE TABLE artifact (
    job_id TEXT NOT NULL,
    digest TEXT NOT NULL,
    what TEXT NOT NULL,
    PRIMARY KEY (job_id, digest, what)
);
CREATE INDEX artifact_by_digest ON artifact (digest);
"#, r#"
-- Area 1.2: the policy a job runs under; what raised a question, and the attempt that did.
ALTER TABLE job ADD COLUMN policy TEXT NOT NULL DEFAULT 'base@1';
ALTER TABLE question ADD COLUMN raised_by TEXT NOT NULL DEFAULT '';
ALTER TABLE question ADD COLUMN attempt TEXT;
"#, r#"
-- Area 1.3: a model request's purpose, `step` or `summary` (FS-75).
ALTER TABLE call ADD COLUMN purpose TEXT;
"#, r#"
-- Area 2.5: every stored artifact's labels, by digest, across jobs (FS-153). Identical bytes
-- labelled twice carry the most restrictive of both; only a declassification lowers a row.
CREATE TABLE artifact_label (
    digest TEXT PRIMARY KEY,
    labels TEXT NOT NULL
);
-- The items imported into each Dataset, in order: history, insert-only.
CREATE TABLE dataset_item (
    dataset TEXT NOT NULL,
    n INTEGER NOT NULL,
    digest TEXT NOT NULL,
    dataset_version INTEGER NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (dataset, n)
);
CREATE TRIGGER dataset_item_insert_only_update BEFORE UPDATE ON dataset_item
    BEGIN SELECT RAISE(ABORT, 'imported items are never edited'); END;
CREATE TRIGGER dataset_item_insert_only_delete BEFORE DELETE ON dataset_item
    BEGIN SELECT RAISE(ABORT, 'imported items are never edited'); END;
"#, r#"
-- Area 3.1: the branch an attempt runs in (FS-168), backfilled from its attempt-started record;
-- an attempt of an earlier area is branch 1.
ALTER TABLE attempt ADD COLUMN branch INTEGER NOT NULL DEFAULT 1;
UPDATE attempt SET branch = COALESCE(
    (SELECT json_extract(l.body, '$.branch') FROM log l WHERE l.job_id = attempt.job_id AND l.seq = attempt.seq), 1);
"#, r#"
-- Area 3.4: the artifact index marks what retention dropped, with its retention record's body
-- (FS-200); and the log is read by kind, as retention reads every job's candidates.
CREATE TABLE dropped (
    digest TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    body TEXT NOT NULL
);
CREATE INDEX log_by_kind ON log (kind, job_id);
"#, r#"
-- Area 4.1: one row per claimed attempt (ARCHITECTURE.md, "Claims"): the runner, the lease's end
-- on the durable clock, a generation that increases with each claim, whether it is held, released
-- or lapsed, and the GPUs the attempt holds while it is held. Applied from the `lease` records, so
-- rebuilt from the log like the other state tables; a database from before has none to backfill.
CREATE TABLE claim (
    job_id TEXT NOT NULL,
    attempt TEXT NOT NULL,
    runner TEXT NOT NULL,
    generation INTEGER NOT NULL,
    until TEXT,
    state TEXT NOT NULL,
    gpus INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (job_id, attempt)
);
CREATE INDEX claim_by_state ON claim (state, until);
"#, r#"
-- Area 4.2: a question's route, as its record fixes it, and where on it the question is: how many
-- offers and how many declines, and whom it was last offered to and when (FS-213). Backfilled
-- from the question records, whose route areas before this one recorded as its one step.
ALTER TABLE question ADD COLUMN route TEXT NOT NULL DEFAULT '[]';
ALTER TABLE question ADD COLUMN offers INTEGER NOT NULL DEFAULT 0;
ALTER TABLE question ADD COLUMN declines INTEGER NOT NULL DEFAULT 0;
ALTER TABLE question ADD COLUMN offered_to TEXT;
ALTER TABLE question ADD COLUMN offered_at TEXT;
UPDATE question SET route = COALESCE(
    (SELECT json_extract(l.body, '$.route') FROM log l WHERE l.job_id = question.job_id AND l.kind = 'question'
     AND json_extract(l.body, '$.question') = question.question ORDER BY l.seq LIMIT 1),
    json_array(addressed_to));
CREATE INDEX question_open ON question (open);
-- A resolver's attempt is not an attempt of the node its record names: it answers a question.
ALTER TABLE attempt ADD COLUMN resolves TEXT;
"#, r#"
-- Area 4.3: a question's deadline on the durable clock, and whether it expired, which closed it
-- with no answer but its expiry's (FS-224 to FS-228). Backfilled from the question records; a
-- database from before has no `expired` record.
ALTER TABLE question ADD COLUMN deadline TEXT;
ALTER TABLE question ADD COLUMN expired INTEGER NOT NULL DEFAULT 0;
UPDATE question SET deadline =
    (SELECT json_extract(l.body, '$.deadline') FROM log l WHERE l.job_id = question.job_id AND l.kind = 'question'
     AND json_extract(l.body, '$.question') = question.question ORDER BY l.seq LIMIT 1);
-- The clock seam's advances, so that the durable clock never goes back across a restart
-- (ARCHITECTURE.md, "The clock across a restart"). Insert-only, and empty outside a test build.
CREATE TABLE clock_advance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    ms INTEGER NOT NULL
);
CREATE TRIGGER clock_advance_no_update BEFORE UPDATE ON clock_advance BEGIN SELECT RAISE(ABORT, 'clock advances are insert-only'); END;
CREATE TRIGGER clock_advance_no_delete BEFORE DELETE ON clock_advance BEGIN SELECT RAISE(ABORT, 'clock advances are insert-only'); END;
"#, r#"
-- Area 5.2: who registered each version of an object (a policy's author, FS-254).
ALTER TABLE object_version ADD COLUMN by TEXT NOT NULL DEFAULT '';
"#, r#"
-- Area 5.3: the jobs, by manifest name, whose acceptance decision a test holds (the hold-acceptance
-- seam). Stored, so that a restart keeps a hold; empty outside a test build.
CREATE TABLE acceptance_hold (
    name TEXT PRIMARY KEY
);
"#, r#"
-- Area 5.4: a job's budget across all its nodes, and the moment its deadline passes on the durable
-- clock, from its `admitted` record.
ALTER TABLE job ADD COLUMN cost_cap REAL;
ALTER TABLE job ADD COLUMN deadline TEXT;
UPDATE job SET cost_cap = (SELECT json_extract(l.body, '$.costCapUsd') FROM log l WHERE l.job_id = job.job_id AND l.kind = 'admitted' ORDER BY l.seq LIMIT 1),
               deadline = (SELECT json_extract(l.body, '$.deadline') FROM log l WHERE l.job_id = job.job_id AND l.kind = 'admitted' ORDER BY l.seq LIMIT 1);
"#, r#"
-- Area 5.8: schedules, what a person decided of them, and every firing, which spans jobs.
CREATE TABLE schedule_state (
    name TEXT PRIMARY KEY,
    state TEXT NOT NULL DEFAULT 'active',
    processed_until TEXT
);
-- A person's approval of one version of a schedule, bound to that version's digest (FS-295).
CREATE TABLE schedule_approval (
    schedule TEXT NOT NULL,
    version INTEGER NOT NULL,
    digest TEXT NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (schedule, version)
);
CREATE TABLE schedule_firing (
    schedule TEXT NOT NULL,
    firing INTEGER NOT NULL,
    version INTEGER NOT NULL,
    due TEXT NOT NULL,
    outcome TEXT NOT NULL,
    job TEXT,
    reason TEXT,
    detail TEXT,
    period_index INTEGER NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (schedule, firing)
) WITHOUT ROWID;
"#, r#"
-- Area 6.1: every object belongs to one project, and its versions are counted within it. The
-- objects registered before are the `default` project's. A Project belongs to none: its project is
-- the empty name. A job records the project it is charged to and the period of the project's budget.
CREATE TABLE object_version_6 (
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    manifest TEXT NOT NULL,
    at TEXT NOT NULL,
    by TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (project, kind, name, version)
);
INSERT INTO object_version_6 (project, kind, name, version, manifest, at, by)
    SELECT 'default', kind, name, version, manifest, at, by FROM object_version;
DROP TABLE object_version;
ALTER TABLE object_version_6 RENAME TO object_version;
CREATE TRIGGER object_version_insert_only_update BEFORE UPDATE ON object_version
    BEGIN SELECT RAISE(ABORT, 'object versions are never edited'); END;
CREATE TRIGGER object_version_insert_only_delete BEFORE DELETE ON object_version
    BEGIN SELECT RAISE(ABORT, 'object versions are never edited'); END;
ALTER TABLE job ADD COLUMN project TEXT NOT NULL DEFAULT 'default';
ALTER TABLE job ADD COLUMN project_period INTEGER;
UPDATE job SET project = COALESCE((SELECT json_extract(l.body, '$.project') FROM log l WHERE l.job_id = job.job_id AND l.kind = 'admitted' ORDER BY l.seq LIMIT 1), 'default'),
               project_period = (SELECT json_extract(l.body, '$.projectPeriod.index') FROM log l WHERE l.job_id = job.job_id AND l.kind = 'admitted' ORDER BY l.seq LIMIT 1);
CREATE INDEX job_by_project ON job (project, project_period);
"#, r#"
-- Area 6.2: what crossed into each project, under the name its export declared, version by version,
-- and where it came from (FS-306); and the owner's approvals of an outside tool or model, per
-- project and per version (FS-308). Both span jobs and are insert-only.
CREATE TABLE import (
    project TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    digest TEXT NOT NULL,
    labels TEXT NOT NULL,
    from_project TEXT NOT NULL,
    from_job TEXT NOT NULL,
    from_node TEXT NOT NULL,
    record TEXT NOT NULL UNIQUE,
    at TEXT NOT NULL,
    PRIMARY KEY (project, name, version)
);
CREATE TRIGGER import_insert_only_update BEFORE UPDATE ON import
    BEGIN SELECT RAISE(ABORT, 'imports are never edited'); END;
CREATE TRIGGER import_insert_only_delete BEFORE DELETE ON import
    BEGIN SELECT RAISE(ABORT, 'imports are never edited'); END;
CREATE TABLE outside_approval (
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    project TEXT NOT NULL,
    digest TEXT NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (kind, name, version, project)
);
"#, r#"
-- Area 6.5: every erasure, the owner's (FS-317): what it reached and what it could not. History,
-- insert-only, but for `not_reached`, which a sweep empties host by host (FS-314).
CREATE TABLE erasure (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    principal TEXT NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    reached TEXT NOT NULL,
    not_reached TEXT NOT NULL
);
CREATE TRIGGER erasure_insert_only_update BEFORE UPDATE OF id, principal, by, at, reached ON erasure
    BEGIN SELECT RAISE(ABORT, 'an erasure is never edited, but for what it has yet to reach'); END;
CREATE TRIGGER erasure_insert_only_delete BEFORE DELETE ON erasure
    BEGIN SELECT RAISE(ABORT, 'an erasure is never edited, but for what it has yet to reach'); END;
-- What every erasure removed, by digest and by call: how a reference resolves to its erasure. A
-- cache of the erasures' `erased` records, insert-only.
CREATE TABLE erased_artifact (
    digest TEXT PRIMARY KEY,
    erasure INTEGER NOT NULL
);
CREATE TABLE erased_detail (
    job_id TEXT NOT NULL,
    call TEXT NOT NULL,
    erasure INTEGER NOT NULL,
    PRIMARY KEY (job_id, call)
);
CREATE TRIGGER erased_artifact_insert_only_update BEFORE UPDATE ON erased_artifact
    BEGIN SELECT RAISE(ABORT, 'erased is for ever'); END;
CREATE TRIGGER erased_artifact_insert_only_delete BEFORE DELETE ON erased_artifact
    BEGIN SELECT RAISE(ABORT, 'erased is for ever'); END;
CREATE TRIGGER erased_detail_insert_only_update BEFORE UPDATE ON erased_detail
    BEGIN SELECT RAISE(ABORT, 'erased is for ever'); END;
CREATE TRIGGER erased_detail_insert_only_delete BEFORE DELETE ON erased_detail
    BEGIN SELECT RAISE(ABORT, 'erased is for ever'); END;
"#, r#"
-- Area 7.1: a Dataset is a series (FS-319). Each addition, one import or one append, is its next
-- version, which records what made it; an append's version records its call, `<job>/<call>`, so
-- that the series holds at most one version per call (FS-324). An item records the version that
-- added it and the item it supersedes (FS-321). Insert-only. An item imported before this area is
-- a version of its own.
ALTER TABLE dataset_item ADD COLUMN series INTEGER;
ALTER TABLE dataset_item ADD COLUMN supersedes INTEGER;
DROP TRIGGER dataset_item_insert_only_update;
UPDATE dataset_item SET series = n;
CREATE TRIGGER dataset_item_insert_only_update BEFORE UPDATE ON dataset_item
    BEGIN SELECT RAISE(ABORT, 'an item is never rewritten'); END;
CREATE TABLE dataset_series (
    dataset TEXT NOT NULL,
    version INTEGER NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    call TEXT,
    PRIMARY KEY (dataset, version),
    UNIQUE (dataset, call)
);
INSERT INTO dataset_series (dataset, version, by, at) SELECT dataset, n, json_object('import', by), at FROM dataset_item;
CREATE TRIGGER dataset_series_insert_only_update BEFORE UPDATE ON dataset_series
    BEGIN SELECT RAISE(ABORT, 'a version, once published, never changes'); END;
CREATE TRIGGER dataset_series_insert_only_delete BEFORE DELETE ON dataset_series
    BEGIN SELECT RAISE(ABORT, 'a version, once published, never changes'); END;
"#, r#"
-- Area 7.2: a comparison attempt is not an attempt of the node its record names (FS-327).
ALTER TABLE attempt ADD COLUMN role TEXT;
-- Every version of a Model or a Skill a job registered, with what made it (FS-330, FS-331): the
-- job, node and call, the artifact's digest and its receipt, the comparison's seq in the job's log
-- and the owner's answer. One version per call, so an allow handled twice publishes once.
-- Insert-only, across jobs.
CREATE TABLE registration (
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    job TEXT NOT NULL,
    node TEXT NOT NULL,
    call TEXT NOT NULL,
    digest TEXT NOT NULL,
    receipt TEXT NOT NULL,
    comparison INTEGER,
    answer TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (project, kind, name, version),
    UNIQUE (job, call)
);
CREATE INDEX registration_receipt ON registration (receipt);
CREATE INDEX registration_digest ON registration (digest);
CREATE TRIGGER registration_insert_only_update BEFORE UPDATE ON registration
    BEGIN SELECT RAISE(ABORT, 'a registered version never changes'); END;
CREATE TRIGGER registration_insert_only_delete BEFORE DELETE ON registration
    BEGIN SELECT RAISE(ABORT, 'a registered version never changes'); END;
"#, r#"
-- Area 7.3: what a claim holds while it is live, its attempt's processors, memory and GPUs by
-- index (FS-335, FS-337), from its `lease` record's `resources`. A claim from before holds its
-- `gpus` alone, by count; a restart releases every claim, so none of them is held again.
ALTER TABLE claim ADD COLUMN resources TEXT;
"#, r#"
-- Area 9.1: every message of every conversation, a conversation's log across jobs, as a Dataset's
-- items are: numbered from 1 in each conversation, without gaps, under the write lock; the message
-- by its digest, and the job, node and attempt that posted it. No text: the message is an artifact.
-- Insert-only.
CREATE TABLE conversation_message (
    project TEXT NOT NULL,
    conversation TEXT NOT NULL,
    seq INTEGER NOT NULL,
    message TEXT NOT NULL,
    job_id TEXT NOT NULL,
    node TEXT NOT NULL,
    attempt TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (project, conversation, seq)
);
CREATE INDEX conversation_message_digest ON conversation_message (message);
CREATE TRIGGER conversation_message_insert_only_update BEFORE UPDATE ON conversation_message
    BEGIN SELECT RAISE(ABORT, 'a message, once posted, never changes'); END;
CREATE TRIGGER conversation_message_insert_only_delete BEFORE DELETE ON conversation_message
    BEGIN SELECT RAISE(ABORT, 'a message, once posted, never changes'); END;
"#, r#"
-- Area 4.6: every entry of the inbox, drome's own channel, from each `notified` record: one
-- sequence for the whole drome, assigned under the write lock as a conversation's is; the job, the
-- question and which of its offers. Whether an entry stands is its question's state, read with it.
CREATE TABLE inbox_entry (
    seq INTEGER PRIMARY KEY,
    job_id TEXT NOT NULL,
    question TEXT NOT NULL,
    offer INTEGER NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX inbox_entry_question ON inbox_entry (job_id, question);
"#, r#"
-- Issue #129: why a question was closed with no answer, from its `closed` record: `cancelled`, for
-- a question of a job cancelled while it was open (FS-436). A database from before has none.
ALTER TABLE question ADD COLUMN closed TEXT;
"#, r#"
-- Area 9.3: the owner and their session post to a conversation while joined. Such a message has no
-- job, node or attempt: its log entry holds who posted it, `owner` or `session` (`poster`), the
-- owner's member name (`by_member`) and the surface it came by. The table is made again, since
-- SQLite does not loosen a column; its rows are copied as they are, and it stays insert-only.
CREATE TABLE conversation_message_93 (
    project TEXT NOT NULL,
    conversation TEXT NOT NULL,
    seq INTEGER NOT NULL,
    message TEXT NOT NULL,
    job_id TEXT,
    node TEXT,
    attempt TEXT,
    at TEXT NOT NULL,
    poster TEXT,
    by_member TEXT,
    surface TEXT,
    PRIMARY KEY (project, conversation, seq)
);
INSERT INTO conversation_message_93 (project, conversation, seq, message, job_id, node, attempt, at)
    SELECT project, conversation, seq, message, job_id, node, attempt, at FROM conversation_message;
DROP TABLE conversation_message;
ALTER TABLE conversation_message_93 RENAME TO conversation_message;
CREATE INDEX conversation_message_digest ON conversation_message (message);
CREATE TRIGGER conversation_message_insert_only_update BEFORE UPDATE ON conversation_message
    BEGIN SELECT RAISE(ABORT, 'a message, once posted, never changes'); END;
CREATE TRIGGER conversation_message_insert_only_delete BEFORE DELETE ON conversation_message
    BEGIN SELECT RAISE(ABORT, 'a message, once posted, never changes'); END;
-- Every join and leave of the owner or their session, beside the conversation's messages: numbered
-- from 1 in each conversation under the write lock; `who` is `owner` or `session`, `action` `join`
-- or `leave`. A join stands until a later leave of the same `who`. Insert-only.
CREATE TABLE conversation_join (
    project TEXT NOT NULL,
    conversation TEXT NOT NULL,
    n INTEGER NOT NULL,
    who TEXT NOT NULL,
    action TEXT NOT NULL,
    by_member TEXT NOT NULL,
    surface TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (project, conversation, n)
);
CREATE TRIGGER conversation_join_insert_only_update BEFORE UPDATE ON conversation_join
    BEGIN SELECT RAISE(ABORT, 'a join, once recorded, never changes'); END;
CREATE TRIGGER conversation_join_insert_only_delete BEFORE DELETE ON conversation_join
    BEGIN SELECT RAISE(ABORT, 'a join, once recorded, never changes'); END;
"#, r#"
-- Area 5.12: a schedule's cancellation, who made it and when; none for a schedule from before, or
-- one not cancelled. A cancelled schedule fires no more, and its rows stay (FS-483).
ALTER TABLE schedule_state ADD COLUMN cancelled_by TEXT;
ALTER TABLE schedule_state ADD COLUMN cancelled_at TEXT;
"#, r#"
-- Area 5.14: a job's suspension, who made it and when, while it lasts; null for a job running.
-- Recomputed from the `suspended` and `resumed` records, as every column of `job` is.
ALTER TABLE job ADD COLUMN suspended_by TEXT;
ALTER TABLE job ADD COLUMN suspended_at TEXT;
"#, r#"
-- Area 7.6: the result of each probe of a pair, an image's manifest digest with a GPU's facts (as
-- canonical JSON), kept apart from every job's log (FS-586). `body` is the result as
-- GET /v0/gpu-probes lists it. A pair's result is its latest row; the owner's clearing deletes one
-- (FS-589), so its pair's next use probes again.
CREATE TABLE gpu_probe (
    probe TEXT PRIMARY KEY,
    image TEXT NOT NULL,
    facts TEXT NOT NULL,
    body TEXT NOT NULL
);
CREATE INDEX gpu_probe_pair ON gpu_probe (image, facts);
"#, r#"
-- Area 7.7: what a probe reported of its GPU (FS-605), as canonical JSON, null when it reported
-- nothing; `body` holds it too, as `reported`, beside `started`, when the drome that recorded it
-- started (FS-606).
ALTER TABLE gpu_probe ADD COLUMN reported TEXT;
"#, r#"
-- Area 5.21: an item's path (FS-621), null for one with none. Area 5.22: a Dataset's generation,
-- 1 and one more for each time its name was deleted (FS-635): items and versions are numbered
-- within it, and every read by name sees the generation now. The tables stay insert-only, so
-- they are made again with the generation in their keys.
CREATE TABLE dataset_item_g (
    dataset TEXT NOT NULL,
    generation INTEGER NOT NULL,
    n INTEGER NOT NULL,
    digest TEXT NOT NULL,
    dataset_version INTEGER NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    series INTEGER,
    supersedes INTEGER,
    path TEXT,
    PRIMARY KEY (dataset, generation, n)
);
INSERT INTO dataset_item_g (dataset, generation, n, digest, dataset_version, by, at, series, supersedes)
    SELECT dataset, 1, n, digest, dataset_version, by, at, series, supersedes FROM dataset_item;
DROP TABLE dataset_item;
ALTER TABLE dataset_item_g RENAME TO dataset_item;
CREATE INDEX dataset_item_digest ON dataset_item (digest);
CREATE INDEX dataset_item_path ON dataset_item (dataset, generation, path);
CREATE TRIGGER dataset_item_insert_only_update BEFORE UPDATE ON dataset_item
    BEGIN SELECT RAISE(ABORT, 'an item is never rewritten'); END;
CREATE TRIGGER dataset_item_insert_only_delete BEFORE DELETE ON dataset_item
    BEGIN SELECT RAISE(ABORT, 'imported items are never edited'); END;
CREATE TABLE dataset_series_g (
    dataset TEXT NOT NULL,
    generation INTEGER NOT NULL,
    version INTEGER NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    call TEXT,
    PRIMARY KEY (dataset, generation, version),
    UNIQUE (dataset, generation, call)
);
INSERT INTO dataset_series_g (dataset, generation, version, by, at, call)
    SELECT dataset, 1, version, by, at, call FROM dataset_series;
DROP TABLE dataset_series;
ALTER TABLE dataset_series_g RENAME TO dataset_series;
CREATE TRIGGER dataset_series_insert_only_update BEFORE UPDATE ON dataset_series
    BEGIN SELECT RAISE(ABORT, 'a version, once published, never changes'); END;
CREATE TRIGGER dataset_series_insert_only_delete BEFORE DELETE ON dataset_series
    BEGIN SELECT RAISE(ABORT, 'a version, once published, never changes'); END;
-- Each deletion of a Dataset (FS-635 to FS-637): its generation, who and when, what it counted,
-- and the highest version of the Dataset's manifest then, so that a later apply starts the next
-- generation. Insert-only. `dataset_erased` holds each payload it removed, which resolves to it.
CREATE TABLE dataset_deletion (
    dataset TEXT NOT NULL,
    generation INTEGER NOT NULL,
    at TEXT NOT NULL,
    by TEXT NOT NULL,
    items INTEGER NOT NULL,
    erased INTEGER NOT NULL,
    kept INTEGER NOT NULL,
    declared INTEGER NOT NULL,
    PRIMARY KEY (dataset, generation)
);
CREATE TABLE dataset_erased (
    digest TEXT NOT NULL,
    dataset TEXT NOT NULL,
    generation INTEGER NOT NULL,
    PRIMARY KEY (digest, dataset, generation)
);
CREATE TRIGGER dataset_deletion_insert_only_update BEFORE UPDATE ON dataset_deletion
    BEGIN SELECT RAISE(ABORT, 'a deletion is never rewritten'); END;
CREATE TRIGGER dataset_deletion_insert_only_delete BEFORE DELETE ON dataset_deletion
    BEGIN SELECT RAISE(ABORT, 'a deletion is never rewritten'); END;
CREATE TRIGGER dataset_erased_insert_only_delete BEFORE DELETE ON dataset_erased
    BEGIN SELECT RAISE(ABORT, 'a deletion is never rewritten'); END;
"#, r#"
-- Areas 10.9 to 10.11: a conversation's messages are held and numbered by its agora, a service of
-- its own, and drome keeps a copy of every message it carried. The table of area 9.1 becomes the
-- index of those copies: the artifact a copy is stored as, by its conversation and the number
-- the agora gave it. A message another participant posted names that participant, and the name
-- it was posted in; one of this drome's names its job, node and attempt, or its person, as
-- before. Insert-only.
DROP TRIGGER conversation_message_insert_only_update;
DROP TRIGGER conversation_message_insert_only_delete;
DROP INDEX conversation_message_digest;
ALTER TABLE conversation_message RENAME TO message_copy;
ALTER TABLE message_copy ADD COLUMN participant TEXT;
ALTER TABLE message_copy ADD COLUMN as_name TEXT;
CREATE INDEX message_copy_digest ON message_copy (message);
CREATE TRIGGER message_copy_insert_only_update BEFORE UPDATE ON message_copy
    BEGIN SELECT RAISE(ABORT, 'a copy of a message never changes'); END;
CREATE TRIGGER message_copy_insert_only_delete BEFORE DELETE ON message_copy
    BEGIN SELECT RAISE(ABORT, 'a copy of a message never changes'); END;
-- The messages drome has asked their agora to erase, after an erasure took its copy (FS-830).
CREATE TABLE agora_erased (
    project TEXT NOT NULL,
    conversation TEXT NOT NULL,
    seq INTEGER NOT NULL,
    PRIMARY KEY (project, conversation, seq)
);
-- drome's participant name at the agora a Conversation names, as that agora gave it (10.11).
CREATE TABLE agora_participant (
    project TEXT NOT NULL,
    conversation TEXT NOT NULL,
    participant TEXT NOT NULL,
    PRIMARY KEY (project, conversation)
);
"#, r#"
-- Areas 5.29 and 5.30. Each deletion of an object that is no Dataset (a Dataset's is
-- `dataset_deletion`): the highest version the object had then, so that a version applied before
-- it reads as deleted and one applied after it does not. Insert-only.
CREATE TABLE object_deletion (
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    declared INTEGER NOT NULL,
    at TEXT NOT NULL,
    by TEXT NOT NULL,
    PRIMARY KEY (project, kind, name, declared)
);
CREATE TRIGGER object_deletion_insert_only_update BEFORE UPDATE ON object_deletion
    BEGIN SELECT RAISE(ABORT, 'a deletion is never rewritten'); END;
CREATE TRIGGER object_deletion_insert_only_delete BEFORE DELETE ON object_deletion
    BEGIN SELECT RAISE(ABORT, 'a deletion is never rewritten'); END;
-- An approval that stands is a row of `outside_approval` or `schedule_approval`; one that was
-- withdrawn, or whose object was deleted, is moved here with who ended it, when and why (FS-854).
-- A Schedule's has the kind `Schedule` and its schedule's project. Insert-only.
CREATE TABLE approval_ended (
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    project TEXT NOT NULL,
    digest TEXT NOT NULL,
    by TEXT NOT NULL,
    at TEXT NOT NULL,
    ended_at TEXT NOT NULL,
    ended_by TEXT NOT NULL,
    why TEXT NOT NULL
);
CREATE INDEX approval_ended_object ON approval_ended (kind, name, version);
CREATE TRIGGER approval_ended_insert_only_update BEFORE UPDATE ON approval_ended
    BEGIN SELECT RAISE(ABORT, 'an ended approval is never rewritten'); END;
CREATE TRIGGER approval_ended_insert_only_delete BEFORE DELETE ON approval_ended
    BEGIN SELECT RAISE(ABORT, 'an ended approval is never rewritten'); END;
-- A deleted Secret's values are erased where they are held (FS-848): the one change an object's
-- version takes, and only to its manifest.
DROP TRIGGER object_version_insert_only_update;
CREATE TRIGGER object_version_insert_only_update BEFORE UPDATE ON object_version
    WHEN NOT (OLD.kind = 'Secret' AND NEW.kind = OLD.kind AND NEW.project = OLD.project AND NEW.name = OLD.name
              AND NEW.version = OLD.version AND NEW.at = OLD.at AND NEW.by = OLD.by
              AND json_extract(NEW.manifest, '$.spec.value') IS NULL)
    BEGIN SELECT RAISE(ABORT, 'object versions are never edited'); END;
"#, r#"
-- Section 11 (OPEN.md, OQ-79). An installed Tool version whose server served another definition
-- of a call than the version recorded (FS-903): when, and the calls, a JSON list. Durable.
CREATE TABLE tool_changed (
    project TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    at TEXT NOT NULL,
    calls TEXT NOT NULL,
    PRIMARY KEY (project, name, version)
);
-- A kept server, one for each version in use of a kept Tool (FS-907 to FS-911): its state,
-- `running` or `down`, since when, how many times it was started, and the times of its last five
-- ends, a JSON list, so that the count and the 10 minutes survive a restart of drome.
CREATE TABLE kept_server (
    project TEXT NOT NULL,
    name TEXT NOT NULL,
    version INTEGER NOT NULL,
    state TEXT NOT NULL,
    since TEXT NOT NULL,
    starts INTEGER NOT NULL,
    ends TEXT NOT NULL,
    PRIMARY KEY (project, name, version)
);
-- A direct call (FS-924, FS-925): the fact of it, in its project and in no job's log. It holds no
-- argument and no part of the result.
CREATE TABLE direct_call (
    id TEXT PRIMARY KEY,
    project TEXT NOT NULL,
    caller TEXT NOT NULL,
    tool TEXT NOT NULL,
    version INTEGER NOT NULL,
    call TEXT NOT NULL,
    at TEXT NOT NULL,
    ended TEXT,
    outcome TEXT NOT NULL
);
CREATE INDEX direct_call_project ON direct_call (project, at);
"#,
    // Area 12.1: a judging call is written in its project's log as its Check's call (FS-951): the
    // Check, at its version, and the job whose output it judged.
    r#"
ALTER TABLE direct_call ADD COLUMN check_name TEXT;
ALTER TABLE direct_call ADD COLUMN job TEXT;
"#,
    // Batch project-delete (FS-985): each move of an object out of `project`, at the highest
    // version it had there then, into `to_project`, so that a version applied before it reads as
    // moved and one applied after it does not. `held` is what the object keeps outside its record
    // under a key of its own, which the project it is now in reads through: a Dataset's key.
    // Insert-only. A Conversation's copies and joins follow it: the one change their rows take is
    // their project.
    r#"
CREATE TABLE object_move (
    project TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    declared INTEGER NOT NULL,
    to_project TEXT NOT NULL,
    at TEXT NOT NULL,
    by TEXT NOT NULL,
    held TEXT,
    PRIMARY KEY (project, kind, name, declared)
);
CREATE INDEX object_move_to ON object_move (to_project, kind, name);
CREATE TRIGGER object_move_insert_only_update BEFORE UPDATE ON object_move
    BEGIN SELECT RAISE(ABORT, 'a move is never rewritten'); END;
CREATE TRIGGER object_move_insert_only_delete BEFORE DELETE ON object_move
    BEGIN SELECT RAISE(ABORT, 'a move is never rewritten'); END;
DROP TRIGGER message_copy_insert_only_update;
CREATE TRIGGER message_copy_insert_only_update BEFORE UPDATE ON message_copy
    WHEN NOT (NEW.conversation = OLD.conversation AND NEW.seq = OLD.seq AND NEW.message = OLD.message AND NEW.at = OLD.at
              AND NEW.job_id IS OLD.job_id AND NEW.node IS OLD.node AND NEW.attempt IS OLD.attempt AND NEW.poster IS OLD.poster
              AND NEW.by_member IS OLD.by_member AND NEW.surface IS OLD.surface AND NEW.participant IS OLD.participant
              AND NEW.as_name IS OLD.as_name)
    BEGIN SELECT RAISE(ABORT, 'a copy of a message never changes'); END;
DROP TRIGGER conversation_join_insert_only_update;
CREATE TRIGGER conversation_join_insert_only_update BEFORE UPDATE ON conversation_join
    WHEN NOT (NEW.conversation = OLD.conversation AND NEW.n = OLD.n AND NEW.who = OLD.who AND NEW.action = OLD.action
              AND NEW.by_member = OLD.by_member AND NEW.surface = OLD.surface AND NEW.at = OLD.at)
    BEGIN SELECT RAISE(ABORT, 'a join, once recorded, never changes'); END;
"#];

/// How a version of an object left its project: a delete took it (FS-845), or a move (FS-985).
#[derive(Clone, Debug, PartialEq)]
pub enum Gone {
    Deleted { at: String },
    Moved { to: String, at: String },
}

/// The generation of a Dataset its name reads now (5.22): one more than its deletions. `?1` is the
/// Dataset's name in every query that uses it.
const GENERATION: &str = "(SELECT COUNT(*) + 1 FROM dataset_deletion WHERE dataset = ?1)";

/// An entry of the inbox that stands, with what its question's row gives of it (4.6).
#[derive(Clone, Debug, PartialEq)]
pub struct InboxRow {
    pub seq: u64,
    pub job: String,
    pub question: String,
    pub offer: u64,
    pub offered_at: String,
    pub node: String,
    pub deadline: Option<String>,
}

/// A message of a conversation, as its log entry holds it (9.1). A post of the owner or their
/// session (9.3) names its `person`, and its job, node and attempt are empty here, null in the
/// table.
#[derive(Clone, Debug, PartialEq)]
pub struct MessageRow {
    pub conversation: String,
    pub seq: u64,
    /// The digest of the message as stored.
    pub message: String,
    pub job: String,
    pub node: String,
    pub attempt: String,
    pub at: String,
    pub person: Option<Person>,
    /// For a message a participant that is not this drome posted (10.11): that participant, and
    /// the name it posted in, if it posted in one.
    pub participant: Option<String>,
    pub as_name: Option<String>,
}

/// Who posted a message drome copies from its agora, as the agora names its poster and drome
/// reads it (10.10, 10.11).
#[derive(Clone, Debug, PartialEq)]
pub enum Poster {
    /// An attempt of this drome's: its job, node and attempt.
    Member { job: String, node: String, attempt: String },
    /// The owner or their session, through this drome.
    Person(Person),
    /// Another participant of the agora, and the name it posted in.
    Other { participant: String, as_name: Option<String> },
}

impl Poster {
    /// `from`, as a message's artifact names its poster.
    pub fn from_json(&self) -> Value {
        match self {
            Poster::Member { job, node, attempt } => json!({"job": job, "node": node, "attempt": attempt}),
            Poster::Person(p) => json!({"as": p.who, "by": p.by, "surface": p.surface}),
            Poster::Other { participant, as_name: Some(a) } => json!({"participant": participant, "as": a}),
            Poster::Other { participant, as_name: None } => json!({"participant": participant}),
        }
    }
}

/// Who among people posted a message (9.3): `owner` or `session`, the owner's member name, and
/// the surface the post came by, `cli`, `api` or `mcp`.
#[derive(Clone, Debug, PartialEq)]
pub struct Person {
    pub who: String,
    pub by: String,
    pub surface: String,
}

const MESSAGE_COLUMNS: &str = "conversation, seq, message, job_id, node, attempt, at, poster, by_member, surface, participant, as_name";

fn message_row(r: &rusqlite::Row) -> rusqlite::Result<MessageRow> {
    message_row_from(r, 0)
}

/// A row of MESSAGE_COLUMNS, whose first column is the row's column `o`.
fn message_row_from(r: &rusqlite::Row, o: usize) -> rusqlite::Result<MessageRow> {
    let who: Option<String> = r.get(o + 7)?;
    Ok(MessageRow {
        conversation: r.get(o)?,
        seq: r.get::<_, i64>(o + 1)? as u64,
        message: r.get(o + 2)?,
        job: r.get::<_, Option<String>>(o + 3)?.unwrap_or_default(),
        node: r.get::<_, Option<String>>(o + 4)?.unwrap_or_default(),
        attempt: r.get::<_, Option<String>>(o + 5)?.unwrap_or_default(),
        at: r.get(o + 6)?,
        person: match who {
            Some(who) => Some(Person { who, by: r.get::<_, Option<String>>(o + 8)?.unwrap_or_default(), surface: r.get::<_, Option<String>>(o + 9)?.unwrap_or_default() }),
            None => None,
        },
        participant: r.get(o + 10)?,
        as_name: r.get(o + 11)?,
    })
}

/// drome's copy of the message `seq` of a conversation, in `tx`: the digest of the one indexed
/// already, or of the one stored, labelled and indexed now. A message with no text is one its
/// agora gave as erased.
#[allow(clippy::too_many_arguments)]
fn copy_in(
    tx: &Transaction,
    store: &crate::store::Store,
    project: &str,
    conversation: &str,
    seq: u64,
    poster: &Poster,
    at: &str,
    text: Option<&str>,
    labels: &crate::labels::Labels,
) -> Result<String, AppendError> {
    let held: Option<String> = tx
        .query_row("SELECT message FROM message_copy WHERE project = ?1 AND conversation = ?2 AND seq = ?3", params![project, conversation, seq as i64], |r| r.get(0))
        .optional()?;
    if let Some(digest) = held {
        return Ok(digest);
    }
    let mut message = json!({"conversation": conversation, "seq": seq, "from": poster.from_json(), "at": at});
    match text {
        Some(text) => message["text"] = json!(text),
        None => message["erased"] = json!(true),
    }
    let digest = store.put(&canon::to_vec(&message)).map_err(|e| AppendError::Text(e.to_string()))?;
    label_in(tx, &digest, labels)?;
    let none: Option<&str> = None;
    let (job, node, attempt, who, by, surface, participant, as_name) = match poster {
        Poster::Member { job, node, attempt } => (Some(job.as_str()), Some(node.as_str()), Some(attempt.as_str()), none, none, none, none, none),
        Poster::Person(p) => (none, none, none, Some(p.who.as_str()), Some(p.by.as_str()), Some(p.surface.as_str()), none, none),
        Poster::Other { participant, as_name } => (none, none, none, none, none, none, Some(participant.as_str()), as_name.as_deref()),
    };
    tx.execute(
        "INSERT INTO message_copy (project, conversation, seq, message, job_id, node, attempt, at, poster, by_member, surface, participant, as_name) \
         VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13)",
        params![project, conversation, seq as i64, digest, job, node, attempt, at, who, by, surface, participant, as_name],
    )?;
    Ok(digest)
}

/// A join or leave of the owner or their session, as recorded beside a conversation's messages (9.3).
#[derive(Clone, Debug, PartialEq)]
pub struct JoinRow {
    pub n: u64,
    pub who: String,
    pub action: String,
    pub by: String,
    pub surface: String,
    pub at: String,
}

/// Who stands joined by `rows`, oldest first: `(who, since)`, the owner before the session.
pub fn joined_by(rows: &[JoinRow]) -> Vec<(String, String)> {
    let mut out = Vec::new();
    for who in ["owner", "session"] {
        if let Some(last) = rows.iter().rev().find(|r| r.who == who) {
            if last.action == "join" {
                out.push((who.to_string(), last.at.clone()));
            }
        }
    }
    out
}

#[derive(Debug)]
pub enum AppendError {
    /// The job's log refuses appends (a log fault, FS-13).
    Refused(String),
    /// The job was abandoned or failed: no call is made and no attempt starts for it (FS-264).
    Stopped(String),
    Sql(rusqlite::Error),
    /// A record's written text could not be stored (OQ-22).
    Text(String),
}

impl std::fmt::Display for AppendError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            AppendError::Refused(job) => write!(f, "the log of {job} refuses appends"),
            AppendError::Stopped(job) => write!(f, "{job} was stopped: no call is made and no attempt starts for it"),
            AppendError::Sql(e) => write!(f, "the log could not be appended to: {e}"),
            AppendError::Text(e) => write!(f, "a record's written text could not be stored: {e}"),
        }
    }
}

impl std::error::Error for AppendError {}

impl From<rusqlite::Error> for AppendError {
    fn from(e: rusqlite::Error) -> Self {
        AppendError::Sql(e)
    }
}

#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct LogRow {
    pub seq: i64,
    pub kind: String,
    pub at: String,
    pub claim: String,
    pub body: String,
    pub prev: String,
    pub hash: String,
}

/// The hash of one row: SHA-256 over `prev`, `job_id`, `seq`, `kind`, `at` and `body`, each
/// ended by a newline. No field can hold a newline but `body`, which is canonical JSON and so
/// holds none outside its strings, where JSON escapes them.
pub fn row_hash(prev: &str, job_id: &str, seq: i64, kind: &str, at: &str, body: &str) -> String {
    canon::sha256(format!("{prev}\n{job_id}\n{seq}\n{kind}\n{at}\n{body}\n").as_bytes())
}

/// Checks a job's rows form an unbroken chain from the first: nothing missing, reordered or
/// altered. Returns the first seq that breaks it.
pub fn chain_break(job_id: &str, rows: &[LogRow]) -> Option<i64> {
    let mut prev = ZERO_HASH.to_string();
    for (i, r) in rows.iter().enumerate() {
        if r.seq != i as i64 + 1
            || r.prev != prev
            || r.hash != row_hash(&r.prev, job_id, r.seq, &r.kind, &r.at, &r.body)
        {
            return Some(r.seq);
        }
        prev = r.hash.clone();
    }
    None
}

/// How far the test clock has been moved, in milliseconds, back as well as on (ARCHITECTURE.md,
/// "The clock"). Only a test build's seam moves it; in a release build it stays 0.
static ADVANCED_MS: std::sync::atomic::AtomicI64 = std::sync::atomic::AtomicI64::new(0);

/// The latest time the durable clock has given, in nanoseconds since the epoch: it never gives an
/// earlier one (FS-562), whether the host's clock steps back or the seam moves it back.
static LATEST_NS: std::sync::atomic::AtomicI64 = std::sync::atomic::AtomicI64::new(0);

fn nanos(t: std::time::SystemTime) -> i64 {
    match t.duration_since(std::time::UNIX_EPOCH) {
        Ok(d) => d.as_nanos().min(i64::MAX as u128) as i64,
        Err(e) => -(e.duration().as_nanos().min(i64::MAX as u128) as i64),
    }
}

fn from_nanos(ns: i64) -> std::time::SystemTime {
    if ns >= 0 {
        std::time::UNIX_EPOCH + std::time::Duration::from_nanos(ns as u64)
    } else {
        std::time::UNIX_EPOCH - std::time::Duration::from_nanos(ns.unsigned_abs())
    }
}

/// What the durable clock reads from real time and the seam's advances, before it is held.
fn clock_unheld(advanced_ms: i64) -> i64 {
    nanos(std::time::SystemTime::now()).saturating_add(advanced_ms.saturating_mul(1_000_000))
}

/// The durable clock: the greater of real time plus every advance the clock seam made and the
/// latest time it has given, so it never goes back (FS-562).
pub fn clock() -> std::time::SystemTime {
    let t = clock_unheld(ADVANCED_MS.load(std::sync::atomic::Ordering::SeqCst));
    let before = LATEST_NS.fetch_max(t, std::sync::atomic::Ordering::SeqCst);
    from_nanos(t.max(before))
}

/// The durable clock begins no earlier than `t`: the last time drome recorded, at its start.
fn clock_not_before(t: std::time::SystemTime) {
    LATEST_NS.fetch_max(nanos(t), std::sync::atomic::Ordering::SeqCst);
}

/// Moves the durable clock by `ms`: forward, or back as a host's clock steps back, when the time
/// it gives holds until the clock passes it again.
#[cfg(feature = "test-seams")]
fn advance_clock(ms: i64) {
    ADVANCED_MS.fetch_add(ms, std::sync::atomic::Ordering::SeqCst);
}

/// Waits until the durable clock has moved on by `delay`, however it moves: in real time, or
/// sooner if the clock seam advances it.
pub async fn sleep_on_clock(delay: std::time::Duration) {
    sleep_until_clock(clock() + delay).await
}

/// Waits until the durable clock reaches `until`, however it moves.
pub async fn sleep_until_clock(until: std::time::SystemTime) {
    loop {
        let left = until.duration_since(clock()).unwrap_or_default();
        if left.is_zero() {
            return;
        }
        tokio::time::sleep(left.min(std::time::Duration::from_millis(100))).await;
    }
}

pub fn now() -> String {
    at(clock())
}

/// A moment on the durable clock as the log writes it: RFC 3339 in UTC with milliseconds, so two
/// of them compare as text as they do as times.
pub fn at(t: std::time::SystemTime) -> String {
    humantime::format_rfc3339_millis(t).to_string()
}

/// What a runner's try at a claim came to (FS-205, FS-337).
#[derive(Clone, Debug, PartialEq)]
pub enum Claimed {
    /// It holds the claim, of this generation.
    Won(u64),
    /// Another claim holds the attempt, or it has ended: nothing was appended.
    Lost,
    /// Its resources are not free; it waits unclaimed.
    Waiting,
}

/// The `lease` op that gives back what a claim holds while the claim stays held (7.16).
pub const GIVE_BACK: &str = "give-back";

/// What a claim of an attempt that declares resources decides on (7.3): what it was given, what
/// its node declares, the host, and what the Checks running hold, which no claim records.
pub struct Want<'a> {
    pub given: &'a crate::resources::Given,
    pub wanted: &'a Value,
    pub inventory: &'a crate::resources::Inventory,
    pub also: &'a [crate::resources::Given],
    /// The host's memory as it is now, read for this placement (7.11, FS-729); none if it could
    /// not be read.
    pub memory: Option<crate::resources::MemoryNow>,
}

/// What the claims held and live at `now` hold, but `except`'s.
fn held_in(conn: &Connection, now: std::time::SystemTime, except: Option<(&str, &str)>) -> rusqlite::Result<Vec<crate::resources::Given>> {
    let (job, attempt) = except.unwrap_or(("", ""));
    let mut stmt = conn.prepare(
        "SELECT resources FROM claim WHERE state = 'held' AND until > ?1 AND resources IS NOT NULL AND NOT (job_id = ?2 AND attempt = ?3)",
    )?;
    let rows = stmt.query_map(params![at(now), job, attempt], |r| r.get::<_, String>(0))?;
    let mut out = Vec::new();
    for r in rows {
        if let Ok(g) = serde_json::from_str(&r?) {
            out.push(g);
        }
    }
    Ok(out)
}

/// What a renewal came to (FS-206, FS-207).
#[derive(Clone, Debug, PartialEq)]
pub enum Renewal {
    Renewed,
    /// Released, claimed again, or lapsed already: nothing was appended.
    Refused,
    /// Its lease's end has passed, and no lapse is recorded yet: the caller applies it.
    Expired,
}

/// A claim as its row holds it.
#[derive(Clone, Debug, PartialEq)]
pub struct ClaimRow {
    pub job: String,
    pub attempt: String,
    pub runner: String,
    pub generation: u64,
    pub until: Option<String>,
    pub state: String,
}

pub struct Db {
    pub(crate) writer: Mutex<Connection>,
    pub(crate) reader: Mutex<Connection>,
    #[cfg(feature = "test-seams")]
    refused: Mutex<std::collections::HashSet<String>>,
    /// Woken after an append that raises a question or ends a step of one's route, so the
    /// question router looks at once rather than at its next tick (4.2).
    pub questions: tokio::sync::Notify,
    /// Woken after an append that stops a job or fails a node, so the stopper looks at once (5.4).
    pub stops: tokio::sync::Notify,
    /// Bumped after an append that records an entry in the inbox, so a wait on it looks at once
    /// (4.6): a value, not a notice, so that no entry recorded between a look and a wait is missed.
    pub inbox: tokio::sync::watch::Sender<u64>,
    /// Bumped after a schedule's firing is recorded, so a held read of the schedule looks at once
    /// (5.12, FS-481), as `inbox` is for the inbox.
    pub firings: tokio::sync::watch::Sender<u64>,
    /// Where written text goes, once drome is up: absent, as in the Db's own tests, records keep
    /// it inline (OQ-22; texts.rs).
    texts: std::sync::OnceLock<crate::store::Store>,
    /// Texts read back, by digest: a text never changes, and an erasure empties this.
    text_cache: Mutex<std::collections::HashMap<String, Value>>,
}

/// The kinds whose append moves a question along its route (4.2).
const ROUTED: &[&str] = &["question", "declined", "answer"];

fn routes(records: &[Record]) -> bool {
    records.iter().any(|r| ROUTED.contains(&r.kind))
}

/// Whether an append records an entry in the inbox (4.6).
fn enters(records: &[Record]) -> bool {
    records.iter().any(|r| r.kind == <records::Notified as records::Kind>::KIND)
}

fn open_connection(path: &Path) -> rusqlite::Result<Connection> {
    let c = Connection::open(path)?;
    c.busy_timeout(std::time::Duration::from_secs(30))?;
    c.pragma_update(None, "journal_mode", "WAL")?;
    c.pragma_update(None, "synchronous", "FULL")?;
    Ok(c)
}

impl Db {
    pub fn open(path: &Path) -> Result<Db, String> {
        let writer = open_connection(path).map_err(|e| format!("{}: {e}", path.display()))?;
        migrate(&writer)?;
        // The durable clock goes on from every advance ever made (ARCHITECTURE.md, "The clock
        // across a restart"); never back, should another database of the process hold fewer.
        let advanced: i64 = writer
            .query_row("SELECT COALESCE(SUM(ms), 0) FROM clock_advance", [], |r| r.get(0))
            .map_err(|e| format!("{}: {e}", path.display()))?;
        ADVANCED_MS.fetch_max(advanced, std::sync::atomic::Ordering::SeqCst);
        // It begins no earlier than the last time it gave before the stop (FS-562).
        let last: Option<String> = writer
            .query_row("SELECT MAX(at) FROM log", [], |r| r.get(0))
            .map_err(|e| format!("{}: {e}", path.display()))?;
        if let Some(t) = last.and_then(|t| humantime::parse_rfc3339(&t).ok()) {
            clock_not_before(t);
        }
        let reader = open_connection(path).map_err(|e| format!("{}: {e}", path.display()))?;
        Ok(Db {
            writer: Mutex::new(writer),
            reader: Mutex::new(reader),
            #[cfg(feature = "test-seams")]
            refused: Mutex::new(Default::default()),
            questions: tokio::sync::Notify::new(),
            stops: tokio::sync::Notify::new(),
            inbox: tokio::sync::watch::Sender::new(0),
            firings: tokio::sync::watch::Sender::new(0),
            texts: Default::default(),
            text_cache: Default::default(),
        })
    }

    /// Hands the Db the store written text goes to (texts.rs). Once.
    pub fn hold_texts(&self, store: crate::store::Store) {
        let _ = self.texts.set(store);
    }

    fn holder(&self) -> Option<&crate::store::Store> {
        self.texts.get()
    }

    /// Puts a record's written text back in place in `body`, as drome's own readers see it: what
    /// its `text` resolves to, or `erased`, naming the erasure, once an erasure took it (OQ-22).
    /// Called with no lock of the Db held.
    pub fn resolve_text(&self, kind: &str, body: &mut Value) {
        let Some(digest) = body.get(texts::TEXT).and_then(Value::as_str).map(str::to_string) else { return };
        let Some(h) = self.holder() else { return };
        let cached = self.text_cache.lock().unwrap().get(&digest).cloned();
        let text = match cached {
            Some(t) => Some(t),
            None => match h.get(&digest).ok().flatten().and_then(|b| serde_json::from_slice::<Value>(&b).ok()) {
                Some(t) => {
                    let mut cache = self.text_cache.lock().unwrap();
                    if cache.len() > 50_000 {
                        cache.clear();
                    }
                    cache.insert(digest.clone(), t.clone());
                    Some(t)
                }
                None => None,
            },
        };
        match text {
            Some(t) => texts::restore(kind, body, &t),
            None => {
                let erased = self.erased_artifact(&digest).ok().flatten().and_then(|id| self.erasure(id).ok().flatten());
                if let (Some(e), Some(b)) = (erased, body.as_object_mut()) {
                    b.insert(texts::ERASED.into(), crate::erasure::resolved(&e));
                }
            }
        }
    }

    /// Forgets every text read back: an erasure has taken some.
    pub fn forget_texts(&self) {
        self.text_cache.lock().unwrap().clear();
    }

    fn resolved(&self, kind: &str, mut rows: Vec<(i64, String, Value)>) -> Vec<(i64, String, Value)> {
        if texts::fields(kind).is_empty() {
            return rows;
        }
        for (_, _, body) in rows.iter_mut() {
            self.resolve_text(kind, body);
        }
        rows
    }

    /// Holds the acceptance decision of every job of the manifest name `name`, from now on and
    /// across restarts, until it is released (the hold-acceptance seam).
    #[cfg(feature = "test-seams")]
    pub fn hold_acceptance(&self, name: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute("INSERT OR IGNORE INTO acceptance_hold (name) VALUES (?1)", params![name])?;
        Ok(())
    }

    /// Releases the hold on `name`: whether there was one.
    #[cfg(feature = "test-seams")]
    pub fn release_acceptance(&self, name: &str) -> rusqlite::Result<bool> {
        let conn = self.writer.lock().unwrap();
        Ok(conn.execute("DELETE FROM acceptance_hold WHERE name = ?1", params![name])? > 0)
    }

    /// Whether the acceptance decision of jobs of the manifest name `name` is held.
    pub fn acceptance_held(&self, name: &str) -> rusqlite::Result<bool> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT EXISTS (SELECT 1 FROM acceptance_hold WHERE name = ?1)", params![name], |r| r.get::<_, i64>(0)).map(|n| n != 0)
    }

    /// Records the result of a probe (7.6, FS-586): `body` names its `probe`, `image` and `facts`.
    pub fn insert_gpu_probe(&self, body: &Value) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT INTO gpu_probe (probe, image, facts, body, reported) VALUES (?1, ?2, ?3, ?4, ?5)",
            params![
                body["probe"].as_str().unwrap_or_default(),
                body["image"].as_str().unwrap_or_default(),
                canon::to_string(&body["facts"]),
                canon::to_string(body),
                body.get("reported").filter(|r| !r.is_null()).map(canon::to_string)
            ],
        )?;
        Ok(())
    }

    /// The latest result of the pair of the image `image` and the facts `facts`, if it has one.
    pub fn gpu_probe_for(&self, image: &str, facts: &Value) -> rusqlite::Result<Option<Value>> {
        let conn = self.reader.lock().unwrap();
        let body: Option<String> = conn
            .query_row(
                "SELECT body FROM gpu_probe WHERE image = ?1 AND facts = ?2 ORDER BY rowid DESC LIMIT 1",
                params![image, canon::to_string(facts)],
                |r| r.get(0),
            )
            .optional()?;
        Ok(body.and_then(|b| serde_json::from_str(&b).ok()))
    }

    /// Every probe's result, newest first (FS-588).
    pub fn gpu_probes(&self) -> rusqlite::Result<Vec<Value>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT body FROM gpu_probe ORDER BY rowid DESC")?;
        let rows = stmt.query_map([], |r| r.get::<_, String>(0))?;
        Ok(rows.filter_map(|b| b.ok().and_then(|b| serde_json::from_str(&b).ok())).collect())
    }

    /// Removes the result `probe`: whether there was one (FS-589).
    pub fn delete_gpu_probe(&self, probe: &str) -> rusqlite::Result<bool> {
        let conn = self.writer.lock().unwrap();
        Ok(conn.execute("DELETE FROM gpu_probe WHERE probe = ?1", params![probe])? > 0)
    }

    /// The ids of the jobs admitted under the manifest name `name`, in the order admitted.
    pub fn jobs_named(&self, name: &str) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT job_id FROM job WHERE name = ?1 ORDER BY rowid")?;
        let rows = stmt.query_map(params![name], |r| r.get(0))?;
        rows.collect()
    }

    /// Moves the durable clock by `ms`, forward or back, and stores the advance, so that a restart
    /// keeps it (the clock seam, and `drome serve --advance-clock`).
    #[cfg(feature = "test-seams")]
    pub fn advance_clock(&self, ms: i64) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute("INSERT INTO clock_advance (at, ms) VALUES (?1, ?2)", params![now(), ms])?;
        advance_clock(ms);
        Ok(())
    }

    #[cfg(feature = "test-seams")]
    pub fn refuse_appends(&self, job_id: &str) {
        self.refused.lock().unwrap().insert(job_id.to_string());
    }

    /// Wakes the stopper if what was just committed stopped a job or failed a node (5.4).
    fn wake_stopper(&self) {
        if STOP_PENDING.swap(false, std::sync::atomic::Ordering::SeqCst) {
            self.stops.notify_one();
        }
    }

    fn check_refused(&self, _job_id: &str) -> Result<(), AppendError> {
        #[cfg(feature = "test-seams")]
        if self.refused.lock().unwrap().contains(_job_id) {
            return Err(AppendError::Refused(_job_id.to_string()));
        }
        Ok(())
    }

    /// Appends `records` to the job's log in one transaction, and applies each to the state
    /// tables in the same one. Returns the seq of each.
    /// Whether the question is open, read in `tx` (FS-436).
    pub fn question_is_open(tx: &Transaction, job_id: &str, question: &str) -> rusqlite::Result<bool> {
        tx.query_row("SELECT open FROM question WHERE job_id = ?1 AND question = ?2", params![job_id, question], |r| r.get::<_, i64>(0))
            .optional()
            .map(|o| o == Some(1))
    }

    pub fn append(&self, job_id: &str, claim: &str, records: &[Record]) -> Result<Vec<i64>, AppendError> {
        self.check_refused(job_id)?;
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let seqs = append_in(&tx, self.holder(), job_id, claim, records)?;
        tx.commit()?;
        if routes(records) {
            self.questions.notify_one();
        }
        if enters(records) {
            self.inbox.send_modify(|n| *n += 1);
        }
        self.wake_stopper();
        Ok(seqs)
    }

    /// Appends the records `build` makes, in one transaction, like `append`. `build` is given
    /// the transaction, to read the state it must decide from under the write lock, and the seq
    /// the first record will get, so that a record can name the seq of another in the same
    /// append (FS-91). Returns the seq of each.
    pub fn append_with<F>(&self, job_id: &str, claim: &str, build: F) -> Result<Vec<i64>, AppendError>
    where
        F: FnOnce(&Transaction, i64) -> rusqlite::Result<Vec<Record>>,
    {
        self.check_refused(job_id)?;
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let next = last_seq(&tx, job_id)? + 1;
        let records = build(&tx, next)?;
        let seqs = append_in(&tx, self.holder(), job_id, claim, &records)?;
        tx.commit()?;
        if routes(&records) {
            self.questions.notify_one();
        }
        if enters(&records) {
            self.inbox.send_modify(|n| *n += 1);
        }
        self.wake_stopper();
        Ok(seqs)
    }

    /// Appends a call's settlement `records` only if the call is still open: an attempt whose
    /// unit stopped has had its open calls closed, and a call that returns after that settles
    /// nothing (FS-122). Returns the seqs, or None if the call was closed.
    pub fn settle_if_open(&self, job_id: &str, call: &str, records: &[Record]) -> Result<Option<Vec<i64>>, AppendError> {
        self.check_refused(job_id)?;
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let state: Option<String> =
            tx.query_row("SELECT state FROM call WHERE job_id = ?1 AND call = ?2", params![job_id, call], |r| r.get(0)).optional()?;
        if state.as_deref() != Some("pending") {
            return Ok(None);
        }
        let seqs = append_in(&tx, self.holder(), job_id, "", records)?;
        tx.commit()?;
        self.wake_stopper();
        Ok(Some(seqs))
    }

    /// `runner`'s try at claiming `attempt`, in one `BEGIN IMMEDIATE` transaction: the claim row
    /// is read and written under the one write lock, so of any number of runners trying at once
    /// exactly one wins (FS-205). A live claim, or an attempt that has ended, loses. An attempt
    /// declaring `gpus` wins only if they are free on the host — its `host_gpus`, less those the
    /// live claims hold — and otherwise waits, recorded once as waiting on them (FS-337). A claim
    /// that has lapsed holds nothing, whether or not its unit still runs (FS-352).
    pub fn claim(&self, job_id: &str, attempt: &str, runner: &str, lease: std::time::Duration, want: Option<&Want>) -> Result<Claimed, AppendError> {
        self.check_refused(job_id)?;
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let now = clock();
        let ended: Option<Option<String>> =
            tx.query_row("SELECT outcome FROM attempt WHERE job_id = ?1 AND attempt = ?2", params![job_id, attempt], |r| r.get(0)).optional()?;
        // Nor does an attempt of a cancelled job, even one the cancellation has yet to end: its
        // claim would be recorded after the `cancelled` record (FS-435, issue #139).
        if !matches!(ended, Some(None)) || job_cancelled_in(&tx, job_id)? {
            return Ok(Claimed::Lost);
        }
        let row = claim_row(&tx, job_id, attempt)?;
        if row.as_ref().is_some_and(|c| c.state == "held" && c.until.as_deref().is_some_and(|u| u > at(now).as_str())) {
            return Ok(Claimed::Lost);
        }
        if let Some(w) = want {
            let mut held = held_in(&tx, now, Some((job_id, attempt)))?;
            held.extend(w.also.iter().cloned());
            if !crate::resources::fits_now(w.inventory, &held, w.given, w.memory.as_ref()) {
                let waited: bool = tx.query_row(
                    "SELECT EXISTS (SELECT 1 FROM log WHERE job_id = ?1 AND kind = 'waiting' AND json_extract(body, '$.attempt') = ?2)",
                    params![job_id, attempt],
                    |r| r.get(0),
                )?;
                if !waited {
                    let rec = records::Waiting { attempt: attempt.into(), resources: w.wanted.clone(), free: crate::resources::free_now(w.inventory, &held, w.memory.as_ref()) };
                    append_in(&tx, None, job_id, "", &[records::Kind::record(&rec)])?;
                    tx.commit()?;
                }
                return Ok(Claimed::Waiting);
            }
        }
        let gpus = want.map(|w| w.given.gpus.len() as u64).unwrap_or(0);
        let generation = row.map(|c| c.generation).unwrap_or(0) + 1;
        let lease = records::Lease {
            attempt: attempt.into(),
            runner: runner.into(),
            generation,
            op: "claim".into(),
            until: Some(at(now + lease)),
            gpus: (gpus > 0).then_some(gpus),
            resources: want.map(|w| w.given.to_json()),
        };
        append_in(&tx, None, job_id, "", &[records::Kind::record(&lease)])?;
        tx.commit()?;
        Ok(Claimed::Won(generation))
    }

    /// Gives back what the claim of `generation` on `attempt` holds, once its unit has ended and
    /// before its output's Checks start (7.16, FS-761): a `lease` record `give-back` under that
    /// claim, which stays held, holding nothing. False, appending nothing, when it is no longer
    /// that claim, or holds nothing.
    pub fn give_back(&self, job_id: &str, attempt: &str, generation: u64) -> Result<bool, AppendError> {
        self.check_refused(job_id)?;
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let Some(row) = claim_row(&tx, job_id, attempt)? else { return Ok(false) };
        let holds: bool = tx.query_row(
            "SELECT resources IS NOT NULL FROM claim WHERE job_id = ?1 AND attempt = ?2",
            params![job_id, attempt],
            |r| r.get(0),
        )?;
        if row.state != "held" || row.generation != generation || !holds {
            return Ok(false);
        }
        let lease = records::Lease { attempt: attempt.into(), runner: row.runner, generation, op: GIVE_BACK.into(), until: None, gpus: None, resources: None };
        append_in(&tx, None, job_id, "", &[records::Kind::record(&lease)])?;
        tx.commit()?;
        Ok(true)
    }

    /// Renews the claim of `generation` on `attempt` until `lease` from now, if it is still that
    /// claim, held, and its lease has not ended by `live_at` — the clock's time before the clock
    /// seam moved it, for the renewals that seam makes first, else now. Refused, it appends
    /// nothing (FS-207).
    pub fn renew(&self, job_id: &str, attempt: &str, generation: u64, lease: std::time::Duration, live_at: Option<std::time::SystemTime>) -> Result<Renewal, AppendError> {
        self.check_refused(job_id)?;
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let Some(row) = claim_row(&tx, job_id, attempt)? else { return Ok(Renewal::Refused) };
        // A cancelled job's claims are renewed no more: its cancellation ends their attempts
        // (FS-435, issue #139).
        if row.state != "held" || row.generation != generation || job_cancelled_in(&tx, job_id)? {
            return Ok(Renewal::Refused);
        }
        if row.until.as_deref().is_none_or(|u| u <= at(live_at.unwrap_or_else(clock)).as_str()) {
            return Ok(Renewal::Expired);
        }
        let lease = records::Lease {
            attempt: attempt.into(),
            runner: row.runner,
            generation,
            op: "renew".into(),
            until: Some(at(clock() + lease)),
            gpus: None,
            resources: None,
        };
        append_in(&tx, None, job_id, "", &[records::Kind::record(&lease)])?;
        tx.commit()?;
        Ok(Renewal::Renewed)
    }

    /// What the live claims hold now, in every job: the ledger's part the current attempts hold
    /// (7.3). A lapsed claim holds nothing (FS-352).
    pub fn held_resources(&self) -> rusqlite::Result<Vec<crate::resources::Given>> {
        held_in(&self.reader.lock().unwrap(), clock(), None)
    }

    /// The claim on `attempt`, as its row holds it.
    pub fn claim_of(&self, job_id: &str, attempt: &str) -> rusqlite::Result<Option<ClaimRow>> {
        claim_row(&self.reader.lock().unwrap(), job_id, attempt)
    }

    /// Every claim held, in any job, whose lease ended before `before`: lapsed, whether or not
    /// its lapse is recorded yet (FS-207).
    pub fn claims_ended_by(&self, before: std::time::SystemTime) -> rusqlite::Result<Vec<ClaimRow>> {
        self.claims_where("state = 'held' AND until <= ?1", &at(before))
    }

    /// Every claim held, in any job, whose lease had not ended at `at`.
    pub fn claims_live_at(&self, t: std::time::SystemTime) -> rusqlite::Result<Vec<ClaimRow>> {
        self.claims_where("state = 'held' AND until > ?1", &at(t))
    }

    /// Every claim of the job still held.
    pub fn held_claims(&self, job_id: &str) -> rusqlite::Result<Vec<ClaimRow>> {
        self.claims_where("state = 'held' AND job_id = ?1", job_id)
    }

    fn claims_where(&self, filter: &str, value: &str) -> rusqlite::Result<Vec<ClaimRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(&format!(
            "SELECT job_id, attempt, runner, generation, until, state FROM claim WHERE {filter} ORDER BY job_id, attempt"
        ))?;
        let rows = stmt.query_map(params![value], claim_from)?;
        rows.collect()
    }

    /// A node's spend across all its attempts, from its settlements' costs, and the seq of each
    /// settlement that cost anything (FS-108).
    pub fn spend(&self, job_id: &str, node: &str) -> rusqlite::Result<(f64, Vec<i64>)> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT l.seq, json_extract(l.body, '$.costUsd') FROM log l \
             JOIN call c ON c.job_id = l.job_id AND c.call = json_extract(l.body, '$.call') \
             JOIN attempt a ON a.job_id = c.job_id AND a.attempt = c.attempt \
             WHERE l.job_id = ?1 AND l.kind = 'settlement' AND a.node = ?2 \
             AND json_extract(l.body, '$.costUsd') IS NOT NULL ORDER BY l.seq",
        )?;
        let rows = stmt.query_map(params![job_id, node], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, f64>(1)?)))?;
        let mut total = 0.0;
        let mut seqs = Vec::new();
        for row in rows {
            let (seq, cost) = row?;
            total += cost;
            if cost > 0.0 {
                seqs.push(seq);
            }
        }
        Ok((total, seqs))
    }

    /// Runs `f` on the reading connection: for a reader that reads the log as a whole, the same
    /// way a transaction that appends does.
    pub fn read<T>(&self, f: impl FnOnce(&Connection) -> rusqlite::Result<T>) -> rusqlite::Result<T> {
        f(&self.reader.lock().unwrap())
    }

    /// The seq of the last record of `kind` whose body's `field` is `value`.
    pub fn seq_of(&self, job_id: &str, kind: &str, field: &str, value: &str) -> rusqlite::Result<Option<i64>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            &format!("SELECT seq FROM log WHERE job_id = ?1 AND kind = ?2 AND json_extract(body, '$.{field}') = ?3 ORDER BY seq DESC LIMIT 1"),
            params![job_id, kind, value],
            |r| r.get(0),
        )
        .optional()
    }

    /// The records of `kind` whose body's `field` is `value`, each with its seq, `at` and body,
    /// in order.
    pub fn records_where(&self, job_id: &str, kind: &str, field: &str, value: &str) -> rusqlite::Result<Vec<(i64, String, Value)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(&format!(
            "SELECT seq, at, body FROM log WHERE job_id = ?1 AND kind = ?2 AND json_extract(body, '$.{field}') = ?3 ORDER BY seq"
        ))?;
        let rows = stmt.query_map(params![job_id, kind, value], |r| {
            Ok((r.get(0)?, r.get(1)?, serde_json::from_str(&r.get::<_, String>(2)?).unwrap_or(Value::Null)))
        })?;
        let rows = rows.collect::<rusqlite::Result<Vec<_>>>()?;
        drop(stmt);
        drop(conn);
        Ok(self.resolved(kind, rows))
    }

    /// How many questions the node has raised: how many times it has blocked (FS-117).
    pub fn questions_raised(&self, job_id: &str, node: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        // A question about a unit at its memory limit blocks nothing, and counts for no limit (7.13).
        conn.query_row("SELECT COUNT(*) FROM question WHERE job_id = ?1 AND node = ?2 AND raised_by != 'memory'", params![job_id, node], |r| {
            r.get::<_, i64>(0)
        })
        .map(|n| n as u64)
    }

    /// Registers a new version of an object of the `default` project (the unit tests' shorthand).
    pub fn register(&self, kind: &str, name: &str, declared: u64, manifest: &Value) -> rusqlite::Result<u64> {
        self.register_by(kind, name, declared, manifest, "")
    }

    /// `register`, naming who registered it (5.2), in the `default` project.
    pub fn register_by(&self, kind: &str, name: &str, declared: u64, manifest: &Value, by: &str) -> rusqlite::Result<u64> {
        match self.register_in(DEFAULT, kind, name, Some(declared), manifest, by) {
            Ok(v) => Ok(v),
            Err(RegisterError::Sql(e)) => Err(e),
            Err(e @ RegisterError::Exists(_)) => Err(rusqlite::Error::ToSqlConversionFailure(Box::new(std::io::Error::other(e.to_string())))),
        }
    }

    /// Registers a new version of an object of `project`: one more than the highest registered,
    /// or the version the manifest names if that is higher (versions are never reused). A version
    /// the project already holds of that kind and name is refused, never replaced (FS-297).
    pub fn register_in(&self, project: &str, kind: &str, name: &str, declared: Option<u64>, manifest: &Value, by: &str) -> Result<u64, RegisterError> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        if let Some(v) = declared {
            let held: bool = tx.query_row(
                "SELECT EXISTS (SELECT 1 FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3 AND version = ?4)",
                params![project, kind, name, v as i64],
                |r| r.get(0),
            )?;
            if held {
                return Err(RegisterError::Exists(v));
            }
        }
        let highest: Option<i64> = tx.query_row(
            "SELECT MAX(version) FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3",
            params![project, kind, name],
            |r| r.get(0),
        )?;
        let version = (highest.unwrap_or(0) as u64 + 1).max(declared.unwrap_or(1));
        tx.execute(
            "INSERT INTO object_version (project, kind, name, version, manifest, at, by) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)",
            params![project, kind, name, version as i64, canon::to_string(manifest), now(), by],
        )?;
        tx.commit()?;
        Ok(version)
    }

    /// Publishes the next version of a Model or a Skill of `project` that a job registered, with its
    /// record, in one transaction (FS-330, FS-331): a call that published already answers the
    /// version it made and publishes nothing. `manifest` is completed with the version.
    pub fn register_made(&self, project: &str, mut manifest: Value, by: &str, r: &RegistrationRow) -> rusqlite::Result<u64> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let made: Option<i64> =
            tx.query_row("SELECT version FROM registration WHERE job = ?1 AND call = ?2", params![r.job, r.call], |row| row.get(0)).optional()?;
        if let Some(v) = made {
            return Ok(v as u64);
        }
        let highest: Option<i64> = tx.query_row(
            "SELECT MAX(version) FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3",
            params![project, r.kind, r.name],
            |row| row.get(0),
        )?;
        let version = highest.unwrap_or(0) + 1;
        manifest["metadata"]["version"] = json!(version);
        let at = now();
        tx.execute(
            "INSERT INTO object_version (project, kind, name, version, manifest, at, by) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)",
            params![project, r.kind, r.name, version, canon::to_string(&manifest), at, by],
        )?;
        tx.execute(
            "INSERT INTO registration (project, kind, name, version, job, node, call, digest, receipt, comparison, answer, at) \
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12)",
            params![project, r.kind, r.name, version, r.job, r.node, r.call, r.digest, r.receipt, r.comparison, canon::to_string(&r.answer), at],
        )?;
        tx.commit()?;
        Ok(version as u64)
    }

    /// The record of a version a job registered, if a job did. A version a move brought to
    /// `project` is read through the move (FS-987): its record is not rewritten, and names the
    /// project the version was registered in.
    pub fn registration_of(&self, project: &str, kind: &str, name: &str, version: u64) -> rusqlite::Result<Option<RegistrationRow>> {
        let held = |p: &str| -> rusqlite::Result<Option<RegistrationRow>> {
            Ok(self.registrations_where("project = ?1 AND kind = ?2 AND name = ?3 AND version = ?4", params![p, kind, name, version as i64])?.pop())
        };
        if let Some(r) = held(project)? {
            return Ok(Some(r));
        }
        // The move that brought this version: the one whose highest version reaches it. A version
        // the name took afterwards where it was is another object's, and is above that.
        let from: Option<String> = {
            let conn = self.reader.lock().unwrap();
            conn.query_row(
                "SELECT project FROM object_move WHERE to_project = ?1 AND kind = ?2 AND name = ?3 AND declared >= ?4 ORDER BY rowid DESC LIMIT 1",
                params![project, kind, name, version as i64],
                |r| r.get(0),
            )
            .optional()?
        };
        match from {
            Some(from) => held(&from),
            None => Ok(None),
        }
    }

    /// Every registration, oldest first; of one object, with `kind` and `name`.
    pub fn registrations(&self, kind: Option<&str>, name: Option<&str>) -> rusqlite::Result<Vec<RegistrationRow>> {
        self.registrations_where("(?1 IS NULL OR kind = ?1) AND (?2 IS NULL OR name = ?2)", params![kind, name])
    }

    /// The registrations whose artifact is `digest`, oldest first.
    pub fn registrations_of(&self, digest: &str) -> rusqlite::Result<Vec<RegistrationRow>> {
        self.registrations_where("digest = ?1", params![digest])
    }

    fn registrations_where(&self, filter: &str, p: &[&dyn rusqlite::ToSql]) -> rusqlite::Result<Vec<RegistrationRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(&format!(
            "SELECT project, kind, name, version, job, node, call, digest, receipt, comparison, answer, at FROM registration WHERE {filter} ORDER BY rowid"
        ))?;
        let rows = stmt.query_map(p, |r| {
            Ok(RegistrationRow {
                project: r.get(0)?,
                kind: r.get(1)?,
                name: r.get(2)?,
                version: r.get::<_, i64>(3)? as u64,
                job: r.get(4)?,
                node: r.get(5)?,
                call: r.get(6)?,
                digest: r.get(7)?,
                receipt: r.get(8)?,
                comparison: r.get(9)?,
                answer: serde_json::from_str(&r.get::<_, String>(10)?).unwrap_or(Value::Null),
                at: r.get(11)?,
            })
        })?;
        rows.collect()
    }

    /// The project an object of `kind` and `name` is found in: `first` if it holds one, else
    /// `default`, then `shared`, then the first by name. For a reader that names no project.
    pub fn project_holding(&self, kind: &str, name: &str, first: Option<&str>) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT DISTINCT project FROM object_version WHERE kind = ?1 AND name = ?2 ORDER BY project")?;
        let held: Vec<String> = stmt.query_map(params![kind, name], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
        let pick = |p: &str| held.iter().find(|h| h.as_str() == p).cloned();
        Ok(first.and_then(pick).or_else(|| pick(DEFAULT)).or_else(|| pick(SHARED)).or_else(|| held.first().cloned()))
    }

    /// The version of `name` a reference resolves to — `version` if pinned, else the latest —
    /// with its manifest, wherever it is held (see `project_holding`).
    pub fn resolve(&self, kind: &str, name: &str, version: Option<u64>) -> rusqlite::Result<Option<(u64, Value)>> {
        // A built-in Check is named with its project, `drome/nonempty` (8.3).
        if let Some(b) = crate::defaults::built_in_name(name).filter(|_| kind == "Check") {
            return Ok(crate::defaults::built_in(b, version));
        }
        match self.project_holding(kind, name, None)? {
            Some(project) => self.resolve_in(&project, kind, name, version),
            None => Ok(None),
        }
    }

    /// `resolve`, in `project` alone.
    pub fn resolve_in(&self, project: &str, kind: &str, name: &str, version: Option<u64>) -> rusqlite::Result<Option<(u64, Value)>> {
        // The project `drome` holds the built-in Checks and nothing else (8.3, FS-431).
        if project == crate::defaults::RESERVED {
            return Ok(if kind == "Check" { crate::defaults::built_in(name, version) } else { None });
        }
        let conn = self.reader.lock().unwrap();
        let row: Option<(i64, String)> = match version {
            Some(v) => conn
                .query_row(
                    "SELECT version, manifest FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3 AND version = ?4",
                    params![project, kind, name, v as i64],
                    |r| Ok((r.get(0)?, r.get(1)?)),
                )
                .optional()?,
            None => conn
                .query_row(
                    "SELECT version, manifest FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3 \
                     ORDER BY version DESC LIMIT 1",
                    params![project, kind, name],
                    |r| Ok((r.get(0)?, r.get(1)?)),
                )
                .optional()?,
        };
        Ok(row.map(|(v, m)| (v as u64, serde_json::from_str(&m).expect("a stored manifest is JSON"))))
    }

    /// A name as an object of `project` resolves it: in `project`, then in `shared` (FS-298). The
    /// project it was found in comes first.
    pub fn resolve_from(&self, project: &str, kind: &str, name: &str, version: Option<u64>) -> rusqlite::Result<Option<(String, u64, Value)>> {
        if let Some((v, m)) = self.resolve_in(project, kind, name, version)? {
            return Ok(Some((project.to_string(), v, m)));
        }
        if project == SHARED {
            return Ok(None);
        }
        Ok(self.resolve_in(SHARED, kind, name, version)?.map(|(v, m)| (SHARED.to_string(), v, m)))
    }

    /// The versions registered of `name`, oldest first: `(version, by, at, manifest's spec digest)`,
    /// wherever it is held.
    pub fn versions_of(&self, kind: &str, name: &str) -> rusqlite::Result<Vec<(u64, String, String, String)>> {
        match self.project_holding(kind, name, None)? {
            Some(project) => self.versions_in(&project, kind, name),
            None => Ok(vec![]),
        }
    }

    /// `versions_of`, in `project` alone.
    pub fn versions_in(&self, project: &str, kind: &str, name: &str) -> rusqlite::Result<Vec<(u64, String, String, String)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT version, by, at, manifest FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3 ORDER BY version")?;
        let rows = stmt.query_map(params![project, kind, name], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?, r.get::<_, String>(3)?)))?;
        rows.map(|r| {
            r.map(|(v, by, at, m)| {
                let manifest: Value = serde_json::from_str(&m).unwrap_or(Value::Null);
                (v as u64, by, at, format!("sha256:{}", canon::sha256(&canon::to_vec(&manifest["spec"]))))
            })
        })
        .collect()
    }

    /// Every registered version of every object of `kind`, in every project, as manifests.
    pub fn manifests(&self, kind: &str) -> rusqlite::Result<Vec<Value>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT manifest FROM object_version WHERE kind = ?1 ORDER BY project, name, version")?;
        let rows = stmt.query_map(params![kind], |r| r.get::<_, String>(0))?;
        rows.map(|m| m.map(|m| serde_json::from_str(&m).unwrap_or(Value::Null))).collect()
    }

    /// The names of the objects of `kind` in `project`.
    pub fn names_in(&self, project: &str, kind: &str) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT DISTINCT name FROM object_version WHERE project = ?1 AND kind = ?2 ORDER BY name")?;
        let rows = stmt.query_map(params![project, kind], |r| r.get::<_, String>(0))?;
        rows.collect()
    }

    /// Every object held in `project`, of `kind` when given, at its newest version, as `(kind, name,
    /// version)`, ordered by kind, then name (5.17, FS-515).
    pub fn newest_in(&self, project: &str, kind: Option<&str>) -> rusqlite::Result<Vec<(String, String, u64)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(
            "SELECT kind, name, MAX(version) FROM object_version WHERE project = ?1 AND (?2 IS NULL OR kind = ?2) \
             GROUP BY kind, name ORDER BY kind, name",
        )?;
        let rows = stmt.query_map(params![project, kind], |r| Ok((r.get(0)?, r.get(1)?, r.get::<_, i64>(2)? as u64)))?;
        rows.collect()
    }

    /// When the first version of `name` of `kind` in `project` was registered: its creation.
    pub fn created_in(&self, project: &str, kind: &str, name: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT at FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3 ORDER BY version LIMIT 1",
            params![project, kind, name],
            |r| r.get(0),
        )
        .optional()
    }

    /// The labels recorded for `digest`, as JSON text, if any.
    pub fn labels(&self, digest: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT labels FROM artifact_label WHERE digest = ?1", params![digest], |r| r.get(0)).optional()
    }

    /// Records `digest`'s labels as `merge` makes them from what it had, under the write lock, so
    /// that two labellings of the same bytes at once lose neither.
    pub fn label_with(&self, digest: &str, merge: impl FnOnce(Option<&str>) -> String) -> rusqlite::Result<()> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let old: Option<String> =
            tx.query_row("SELECT labels FROM artifact_label WHERE digest = ?1", params![digest], |r| r.get(0)).optional()?;
        let new = merge(old.as_deref());
        tx.execute(
            "INSERT INTO artifact_label (digest, labels) VALUES (?1, ?2) ON CONFLICT (digest) DO UPDATE SET labels = excluded.labels",
            params![digest, new],
        )?;
        tx.commit()
    }

    /// Records a member's post the conversation's agora took as its message `seq` (9.1, 10.10),
    /// from `(job, node, attempt)`: drome's copy of it stored by its digest as the canonical JSON
    /// `{"conversation", "seq", "from", "at", "text"}`, labelled `labels`, indexed, and the
    /// records `records` builds from its seq and digest appended to the posting job's log, all in
    /// one transaction. A copy already made of that number, by a push that read it from the agora
    /// first, is the one the records name. Returns the copy's digest.
    #[allow(clippy::too_many_arguments)]
    pub fn post(
        &self,
        store: &crate::store::Store,
        project: &str,
        conversation: &str,
        seq: u64,
        (job_id, node, attempt): (&str, &str, &str),
        text: &str,
        labels: &crate::labels::Labels,
        records: impl FnOnce(u64, &str) -> Vec<Record>,
    ) -> Result<String, AppendError> {
        self.check_refused(job_id)?;
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let poster = Poster::Member { job: job_id.into(), node: node.into(), attempt: attempt.into() };
        let digest = copy_in(&tx, store, project, conversation, seq, &poster, &now(), Some(text), labels)?;
        append_in(&tx, self.holder(), job_id, "", &records(seq, &digest))?;
        tx.commit()?;
        self.wake_stopper();
        Ok(digest)
    }

    /// Records a post of the owner or their session, `person`, that the conversation's agora took
    /// as its message `seq` (9.3, 10.10): as `post`, its stored `from` being `{"as", "by",
    /// "surface"}`; no job's log holds it. Returns the copy's digest.
    pub fn post_as(
        &self,
        store: &crate::store::Store,
        project: &str,
        conversation: &str,
        seq: u64,
        person: &Person,
        text: &str,
        labels: &crate::labels::Labels,
    ) -> Result<String, AppendError> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let digest = copy_in(&tx, store, project, conversation, seq, &Poster::Person(person.clone()), &now(), Some(text), labels)?;
        tx.commit()?;
        Ok(digest)
    }

    /// drome's copy of the message `seq` of a conversation, as its agora gave it (10.10, FS-826):
    /// the one it holds already, or one made now, stored with the conversation's labels and
    /// indexed. `text` is None for a message its agora gave as erased. Returns its index entry.
    #[allow(clippy::too_many_arguments)]
    pub fn copy(
        &self,
        store: &crate::store::Store,
        project: &str,
        conversation: &str,
        seq: u64,
        poster: &Poster,
        at: &str,
        text: Option<&str>,
        labels: &crate::labels::Labels,
    ) -> Result<MessageRow, AppendError> {
        if let Some(row) = self.copy_at(project, conversation, seq)? {
            return Ok(row);
        }
        {
            let mut conn = self.writer.lock().unwrap();
            let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
            copy_in(&tx, store, project, conversation, seq, poster, at, text, labels)?;
            tx.commit()?;
        }
        self.copy_at(project, conversation, seq)?.ok_or_else(|| AppendError::Text(format!("the copy of message {seq} of {conversation} was not kept")))
    }

    /// The index entry of drome's copy of the message `seq` of a conversation, if it holds one.
    pub fn copy_at(&self, project: &str, conversation: &str, seq: u64) -> rusqlite::Result<Option<MessageRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            &format!("SELECT {MESSAGE_COLUMNS} FROM message_copy WHERE project = ?1 AND conversation = ?2 AND seq = ?3"),
            params![project, conversation, seq as i64],
            message_row,
        )
        .optional()
    }

    /// The project and index entry of the copy whose digest is `digest`, if it is one.
    pub fn copy_of(&self, digest: &str) -> rusqlite::Result<Option<(String, MessageRow)>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(&format!("SELECT project, {MESSAGE_COLUMNS} FROM message_copy WHERE message = ?1 LIMIT 1"), params![digest], |r| {
            let project: String = r.get(0)?;
            Ok((project, message_row_from(r, 1)?))
        })
        .optional()
    }

    /// Every conversation drome holds a copy of, as `(project, conversation)`.
    pub fn copied_conversations(&self) -> rusqlite::Result<Vec<(String, String)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT DISTINCT project, conversation FROM message_copy ORDER BY project, conversation")?;
        let rows = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect()
    }

    /// Whether drome has asked the conversation's agora to erase its message `seq` (FS-830).
    pub fn agora_erased(&self, project: &str, conversation: &str, seq: u64) -> rusqlite::Result<bool> {
        let conn = self.reader.lock().unwrap();
        let found: Option<i64> = conn
            .query_row("SELECT 1 FROM agora_erased WHERE project = ?1 AND conversation = ?2 AND seq = ?3", params![project, conversation, seq as i64], |r| r.get(0))
            .optional()?;
        Ok(found.is_some())
    }

    /// Records that the conversation's agora erased its message `seq` at drome's asking.
    pub fn set_agora_erased(&self, project: &str, conversation: &str, seq: u64) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute("INSERT OR IGNORE INTO agora_erased (project, conversation, seq) VALUES (?1, ?2, ?3)", params![project, conversation, seq as i64])?;
        Ok(())
    }

    /// drome's participant name at the agora the Conversation names, once that agora gave it.
    pub fn agora_participant(&self, project: &str, conversation: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT participant FROM agora_participant WHERE project = ?1 AND conversation = ?2", params![project, conversation], |r| r.get(0)).optional()
    }

    pub fn set_agora_participant(&self, project: &str, conversation: &str, participant: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT INTO agora_participant (project, conversation, participant) VALUES (?1, ?2, ?3) \
             ON CONFLICT (project, conversation) DO UPDATE SET participant = excluded.participant",
            params![project, conversation, participant],
        )?;
        Ok(())
    }

    /// The copies drome holds of a conversation of `project` numbered above `after`, oldest first.
    pub fn messages(&self, project: &str, conversation: &str, after: u64) -> rusqlite::Result<Vec<MessageRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(&format!(
            "SELECT {MESSAGE_COLUMNS} FROM message_copy WHERE project = ?1 AND conversation = ?2 AND seq > ?3 ORDER BY seq"
        ))?;
        let rows = stmt.query_map(params![project, conversation, after as i64], message_row)?;
        rows.collect()
    }

    /// The log entry of the message whose digest is `digest`, if it is one.
    pub fn message(&self, digest: &str) -> rusqlite::Result<Option<MessageRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(&format!("SELECT {MESSAGE_COLUMNS} FROM message_copy WHERE message = ?1 LIMIT 1"), params![digest], message_row)
            .optional()
    }

    /// Records a join or a leave, `action`, of `who`, the owner or their session, in the
    /// conversation `conversation` of `project` (9.3), under the write lock: unless it changes
    /// nothing, a join of one already joined or a leave of one not joined, which records nothing.
    /// Returns whether it was recorded.
    pub fn join_change(&self, project: &str, conversation: &str, who: &str, action: &str, by: &str, surface: &str) -> rusqlite::Result<bool> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let last: Option<String> = tx
            .query_row(
                "SELECT action FROM conversation_join WHERE project = ?1 AND conversation = ?2 AND who = ?3 ORDER BY n DESC LIMIT 1",
                params![project, conversation, who],
                |r| r.get(0),
            )
            .optional()?;
        let joined = last.as_deref() == Some("join");
        if joined == (action == "join") {
            return Ok(false);
        }
        let n: i64 = tx.query_row(
            "SELECT COALESCE(MAX(n), 0) + 1 FROM conversation_join WHERE project = ?1 AND conversation = ?2",
            params![project, conversation],
            |r| r.get(0),
        )?;
        tx.execute(
            "INSERT INTO conversation_join (project, conversation, n, who, action, by_member, surface, at) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
            params![project, conversation, n, who, action, by, surface, now()],
        )?;
        tx.commit()?;
        Ok(true)
    }

    /// Every join and leave recorded in the conversation `conversation` of `project`, oldest first.
    pub fn joins(&self, project: &str, conversation: &str) -> rusqlite::Result<Vec<JoinRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT n, who, action, by_member, surface, at FROM conversation_join WHERE project = ?1 AND conversation = ?2 ORDER BY n",
        )?;
        let rows = stmt.query_map(params![project, conversation], |r| {
            Ok(JoinRow { n: r.get::<_, i64>(0)? as u64, who: r.get(1)?, action: r.get(2)?, by: r.get(3)?, surface: r.get(4)?, at: r.get(5)? })
        })?;
        rows.collect()
    }

    /// Records an item imported into a Dataset, its declaration at manifest version `declared`, as
    /// the next version of its series. Returns the item's number and that version.
    pub fn import(&self, dataset: &str, declared: u64, digest: &str, by: &str) -> rusqlite::Result<(u64, u64)> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let at = now();
        let version = next_version(&tx, dataset)?;
        tx.execute(
            &format!("INSERT INTO dataset_series (dataset, generation, version, by, at) VALUES (?1, {GENERATION}, ?2, ?3, ?4)"),
            params![dataset, version as i64, canon::to_string(&json!({"import": by})), at],
        )?;
        let n = add_item(&tx, dataset, digest, declared, by, &at, version, None, None)?;
        tx.commit()?;
        Ok((n, version))
    }

    /// Records an append to a Dataset, keyed by `call`, `<job>/<call>`: its items, each a digest and
    /// the item it supersedes, as the next version of the series, made by `by`. A call already
    /// applied adds nothing, and answers the version it made (FS-324). Returns the version and the
    /// items' numbers; or, adding nothing, why not: an item superseded that the Dataset does not
    /// hold, `unknown-item`.
    pub fn append_items(&self, dataset: &str, items: &[(String, Option<u64>)], by: &Value, call: &str) -> rusqlite::Result<Result<(u64, Vec<u64>), String>> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        if let Some(made) = appended_in(&tx, dataset, call)? {
            return Ok(Ok(made));
        }
        let held: u64 = tx.query_row(&format!("SELECT COALESCE(MAX(n), 0) FROM dataset_item WHERE dataset = ?1 AND generation = {GENERATION}"), params![dataset], |r| r.get::<_, i64>(0))? as u64;
        if let Some(s) = items.iter().filter_map(|(_, s)| *s).find(|s| *s == 0 || *s > held) {
            return Ok(Err(format!("unknown-item: {dataset} holds no item {s}")));
        }
        let declared: i64 = tx
            .query_row(
                "SELECT COALESCE(MAX(version), 0) FROM object_version WHERE kind = 'Dataset' AND name = ?1",
                params![dataset],
                |r| r.get(0),
            )?;
        let at = now();
        let version = next_version(&tx, dataset)?;
        tx.execute(
            &format!("INSERT INTO dataset_series (dataset, generation, version, by, at, call) VALUES (?1, {GENERATION}, ?2, ?3, ?4, ?5)"),
            params![dataset, version as i64, canon::to_string(by), at, call],
        )?;
        let who = by["append"]["job"].as_str().unwrap_or_default().to_string();
        let mut numbers = Vec::new();
        for (digest, supersedes) in items {
            numbers.push(add_item(&tx, dataset, digest, declared as u64, &who, &at, version, *supersedes, None)?);
        }
        tx.commit()?;
        Ok(Ok((version, numbers)))
    }

    /// The version an append's call made of the Dataset, and its items, if it made one.
    pub fn appended(&self, dataset: &str, call: &str) -> rusqlite::Result<Option<(u64, Vec<u64>)>> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction()?;
        appended_in(&tx, dataset, call)
    }

    /// The digests of the items a Dataset holds now, in order.
    pub fn dataset_items(&self, dataset: &str) -> rusqlite::Result<Vec<String>> {
        self.dataset_items_at(dataset, None)
    }

    /// The digests of the items of version `version` of a Dataset, or of the version now, in order.
    pub fn dataset_items_at(&self, dataset: &str, version: Option<u64>) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(&format!("SELECT digest FROM dataset_item WHERE dataset = ?1 AND generation = {GENERATION} AND (?2 IS NULL OR series <= ?2) ORDER BY n"))?;
        let rows = stmt.query_map(params![dataset, version.map(|v| v as i64)], |r| r.get(0))?;
        rows.collect()
    }

    /// The Dataset holding `digest` as an item now, in its current generation, if any does (1.15).
    pub fn dataset_holding(&self, digest: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT i.dataset FROM dataset_item i WHERE i.digest = ?1              AND i.generation = (SELECT COUNT(*) + 1 FROM dataset_deletion x WHERE x.dataset = i.dataset) LIMIT 1",
            params![digest],
            |r| r.get(0),
        )
        .optional()
    }

    /// The version a Dataset's series is at: 0 before anything is added.
    pub fn dataset_version(&self, dataset: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(&format!("SELECT COALESCE(MAX(version), 0) FROM dataset_series WHERE dataset = ?1 AND generation = {GENERATION}"), params![dataset], |r| r.get::<_, i64>(0))
            .map(|v| v as u64)
    }

    /// Every version of a Dataset's series past 0, oldest first, with what it added.
    pub fn dataset_series(&self, dataset: &str) -> rusqlite::Result<Vec<SeriesRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(&format!("SELECT version, by, at FROM dataset_series WHERE dataset = ?1 AND generation = {GENERATION} ORDER BY version"))?;
        let rows: Vec<(i64, String, String)> = stmt.query_map(params![dataset], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?.collect::<rusqlite::Result<_>>()?;
        let mut items = conn.prepare_cached(&format!("SELECT n FROM dataset_item WHERE dataset = ?1 AND generation = {GENERATION} AND series = ?2 ORDER BY n"))?;
        let mut out = Vec::new();
        for (version, by, at) in rows {
            let added = items.query_map(params![dataset, version], |r| r.get::<_, i64>(0).map(|n| n as u64))?.collect::<rusqlite::Result<_>>()?;
            out.push(SeriesRow { version: version as u64, added, by: serde_json::from_str(&by).unwrap_or(Value::Null), at });
        }
        Ok(out)
    }

    /// Item `n` of a Dataset, as it was added.
    pub fn dataset_item(&self, dataset: &str, n: u64) -> rusqlite::Result<Option<ItemRow>> {
        self.dataset_item_in(dataset, None, n)
    }

    /// Item `n` of a Dataset's generation `generation`, or of the generation its name reads now
    /// (5.22): a past job's lineage finds the items it read after the Dataset is deleted.
    pub fn dataset_item_in(&self, dataset: &str, generation: Option<u64>, n: u64) -> rusqlite::Result<Option<ItemRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            &format!(
                "SELECT i.n, i.digest, i.series, i.supersedes, s.by, i.path, i.generation FROM dataset_item i \
                 JOIN dataset_series s ON s.dataset = i.dataset AND s.generation = i.generation AND s.version = i.series \
                 WHERE i.dataset = ?1 AND i.generation = COALESCE(?3, {GENERATION}) AND i.n = ?2"
            ),
            params![dataset, n as i64, generation.map(|g| g as i64)],
            item_row,
        )
        .optional()
    }

    /// The items of version `version` of a Dataset, as the generation its name reads now holds
    /// them, in order (5.21: with their paths).
    pub fn dataset_rows_at(&self, dataset: &str, version: u64) -> rusqlite::Result<Vec<ItemRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(&format!(
            "SELECT i.n, i.digest, i.series, i.supersedes, s.by, i.path, i.generation FROM dataset_item i \
             JOIN dataset_series s ON s.dataset = i.dataset AND s.generation = i.generation AND s.version = i.series \
             WHERE i.dataset = ?1 AND i.generation = {GENERATION} AND i.series <= ?2 ORDER BY i.n"
        ))?;
        let rows = stmt.query_map(params![dataset, version as i64], item_row)?;
        rows.collect()
    }

    /// The generation of a Dataset its name reads now (5.22).
    pub fn dataset_generation(&self, dataset: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(&format!("SELECT {GENERATION}"), params![dataset], |r| r.get::<_, i64>(0)).map(|g| g as u64)
    }

    /// One import of `entries`, each a path and a digest, into the Dataset `dataset` declared at
    /// manifest version `declared`, by `by` (5.21, FS-623, FS-627, FS-628): against the latest item
    /// at each path, the same digest is present and adds nothing, another adds an item superseding
    /// it, none adds an item; a path given twice is present the second time. Whatever it adds is
    /// one new version, in one transaction; it adds no version when it adds nothing.
    pub fn import_entries(&self, dataset: &str, declared: u64, entries: &[(String, String)], by: &str) -> rusqlite::Result<Imported> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let mut out = Imported::default();
        let mut seen = std::collections::HashSet::new();
        let mut adding: Vec<(String, String, Option<u64>)> = Vec::new();
        {
            let mut latest = tx.prepare_cached(&format!(
                "SELECT n, digest FROM dataset_item WHERE dataset = ?1 AND generation = {GENERATION} AND path = ?2 ORDER BY n DESC LIMIT 1"
            ))?;
            for (path, digest) in entries {
                if !seen.insert(path.clone()) {
                    out.present.push(path.clone());
                    continue;
                }
                let at: Option<(i64, String)> = latest.query_row(params![dataset, path], |r| Ok((r.get(0)?, r.get(1)?))).optional()?;
                match at {
                    Some((_, held)) if &held == digest => out.present.push(path.clone()),
                    Some((n, _)) => adding.push((path.clone(), digest.clone(), Some(n as u64))),
                    None => adding.push((path.clone(), digest.clone(), None)),
                }
            }
        }
        if adding.is_empty() {
            return Ok(out);
        }
        let at = now();
        let version = next_version(&tx, dataset)?;
        tx.execute(
            &format!("INSERT INTO dataset_series (dataset, generation, version, by, at) VALUES (?1, {GENERATION}, ?2, ?3, ?4)"),
            params![dataset, version as i64, canon::to_string(&json!({"import": by})), at],
        )?;
        for (path, digest, supersedes) in adding {
            let n = add_item(&tx, dataset, &digest, declared, by, &at, version, supersedes, Some(&path))?;
            out.items.push(json!({"item": n, "path": path, "digest": digest, "supersedes": supersedes}));
        }
        tx.commit()?;
        out.version = Some(version);
        Ok(out)
    }

    /// The key a Dataset of `project` named `name` keeps its items, versions and deletions under
    /// (FS-965): its name, in the project that declared a Dataset of that name first, and
    /// `<project>/<name>` in any other, a Dataset's name holding no `/`. So two projects' Datasets
    /// of one name are two Datasets, and what was stored before batch fixes-20, under the name, is
    /// the first project's still.
    ///
    /// A Dataset moved into `project` keeps the key it had where it was, so its items are read
    /// through the move and none is copied; one applied again under a name `project` moved away is
    /// another Dataset, `<project>~<moves>/<name>`, a name holding no `~` (FS-985).
    pub fn dataset_key(&self, project: &str, name: &str) -> rusqlite::Result<String> {
        let conn = self.reader.lock().unwrap();
        dataset_key_on(&conn, project, name)
    }

    /// The deletion that ended the Dataset its name names now, if its name reads a deleted
    /// generation: deleted, and not applied again since (5.22, FS-635). `dataset` is its key.
    pub fn dataset_deleted(&self, dataset: &str) -> rusqlite::Result<Option<Value>> {
        let conn = self.reader.lock().unwrap();
        let declared = dataset_declared(&conn, dataset)?;
        let last = conn
            .query_row(
                "SELECT generation, at, by, items, erased, kept, declared FROM dataset_deletion WHERE dataset = ?1 ORDER BY generation DESC LIMIT 1",
                params![dataset],
                |r| Ok((deletion_json(dataset, r)?, r.get::<_, i64>(6)?)),
            )
            .optional()?;
        if let Some((d, _)) = last.filter(|(_, at)| *at >= declared) {
            return Ok(Some(d));
        }
        // One its project moved away reads nothing under its name there either, until it is applied
        // again (FS-985): what stands for its deletion names where it went.
        let (project, name) = dataset_owner(&conn, dataset)?;
        let Some(project) = project else { return Ok(None) };
        let moved: Option<(String, String)> = conn
            .query_row(
                "SELECT to_project, at FROM object_move WHERE project = ?1 AND kind = 'Dataset' AND name = ?2 AND declared >= ?3 ORDER BY declared LIMIT 1",
                params![project, name, declared],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?;
        Ok(moved.map(|(to, at)| json!({"dataset": name, "at": at, "moved": {"to": to, "at": at}})))
    }

    /// Whether generation `generation` of the Dataset was deleted (FS-637).
    pub fn generation_deleted(&self, dataset: &str, generation: u64) -> rusqlite::Result<bool> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT EXISTS (SELECT 1 FROM dataset_deletion WHERE dataset = ?1 AND generation = ?2)",
            params![dataset, generation as i64],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n != 0)
    }

    /// Records the deletion of the generation the Dataset's name reads now, by `by`, counting
    /// `items`, the payloads `erased` and those kept, the manifest's highest version then, and
    /// each payload it removes (FS-635, FS-636). The record is made before the payloads go.
    pub fn delete_dataset(&self, dataset: &str, by: &str, items: u64, erased_count: u64, kept: u64, erased: &[String]) -> rusqlite::Result<Value> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let generation: i64 = tx.query_row(&format!("SELECT {GENERATION}"), params![dataset], |r| r.get(0))?;
        let declared = dataset_declared(&tx, dataset)?;
        tx.execute(
            "INSERT INTO dataset_deletion (dataset, generation, at, by, items, erased, kept, declared) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
            params![dataset, generation, now(), by, items as i64, erased_count as i64, kept as i64, declared],
        )?;
        for digest in erased {
            tx.execute("INSERT OR IGNORE INTO dataset_erased (digest, dataset, generation) VALUES (?1, ?2, ?3)", params![digest, dataset, generation])?;
        }
        let row = tx.query_row(
            "SELECT generation, at, by, items, erased, kept FROM dataset_deletion WHERE dataset = ?1 AND generation = ?2",
            params![dataset, generation],
            |r| deletion_json(dataset, r),
        )?;
        tx.commit()?;
        Ok(row)
    }

    /// The deletion a payload resolves to, if one removed it and nothing holds it again: no item of
    /// a generation not deleted, and no artifact a job published (FS-636).
    pub fn deletion_of(&self, digest: &str) -> rusqlite::Result<Option<Value>> {
        let conn = self.reader.lock().unwrap();
        let found = conn
            .query_row(
                "SELECT x.dataset, d.generation, d.at, d.by, d.items, d.erased, d.kept FROM dataset_erased x \
                 JOIN dataset_deletion d ON d.dataset = x.dataset AND d.generation = x.generation \
                 WHERE x.digest = ?1 ORDER BY d.at DESC LIMIT 1",
                params![digest],
                |r| {
                    let dataset: String = r.get(0)?;
                    Ok(json!({"dataset": dataset_key_name(&dataset), "generation": r.get::<_, i64>(1)?, "at": r.get::<_, String>(2)?, "by": r.get::<_, String>(3)?,
                              "items": r.get::<_, i64>(4)?, "erased": r.get::<_, i64>(5)?, "kept": r.get::<_, i64>(6)?}))
                },
            )
            .optional()?;
        let Some(found) = found else { return Ok(None) };
        drop(conn);
        Ok((!self.payload_held(digest)?).then_some(found))
    }

    /// Whether a payload is held by something other than generation `generation` of `dataset`: an
    /// item of another Dataset or generation not deleted, or an artifact a job published (FS-636).
    pub fn held_beside(&self, digest: &str, dataset: &str, generation: u64) -> rusqlite::Result<bool> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT EXISTS (SELECT 1 FROM dataset_item i WHERE i.digest = ?1 AND NOT (i.dataset = ?2 AND i.generation = ?3)              AND NOT EXISTS (SELECT 1 FROM dataset_deletion x WHERE x.dataset = i.dataset AND x.generation = i.generation))              OR EXISTS (SELECT 1 FROM artifact WHERE digest = ?1 AND what = 'published')",
            params![digest, dataset, generation as i64],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n != 0)
    }

    /// Whether a payload is held by an item of a generation not deleted, or by an artifact a job
    /// published (FS-636).
    pub fn payload_held(&self, digest: &str) -> rusqlite::Result<bool> {
        if self.is_dataset_item(digest)? {
            return Ok(true);
        }
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT EXISTS (SELECT 1 FROM artifact WHERE digest = ?1 AND what = 'published')",
            params![digest],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n != 0)
    }

    /// Every payload a deletion removed that nothing holds again: removed at every start, in case
    /// a stop came between the record and the removal.
    pub fn dataset_erased_all(&self) -> rusqlite::Result<Vec<String>> {
        let digests: Vec<String> = {
            let conn = self.reader.lock().unwrap();
            let mut stmt = conn.prepare_cached("SELECT DISTINCT digest FROM dataset_erased")?;
            let rows = stmt.query_map([], |r| r.get(0))?;
            rows.collect::<rusqlite::Result<_>>()?
        };
        let mut out = Vec::new();
        for d in digests {
            if !self.payload_held(&d)? {
                out.push(d);
            }
        }
        Ok(out)
    }

    /// The job's records after `after` that match every filter given (5.24, FS-707): a record of
    /// one of `nodes` — its body names the node, or one of its attempts, or its claim is one — of
    /// one of `attempts` — its body or its claim names it — and of one of `kinds`.
    pub fn records_filtered(&self, job_id: &str, after: i64, nodes: &[String], attempts: &[String], kinds: &[String]) -> rusqlite::Result<Vec<LogRow>> {
        let conn = self.reader.lock().unwrap();
        let mut sql = String::from("SELECT seq, kind, at, claim, body, prev, hash FROM log WHERE job_id = ?1 AND seq > ?2");
        let mut args: Vec<rusqlite::types::Value> = vec![job_id.to_string().into(), after.into()];
        let place = |values: &[String], args: &mut Vec<rusqlite::types::Value>| -> String {
            let mut out = Vec::new();
            for v in values {
                args.push(v.clone().into());
                out.push(format!("?{}", args.len()));
            }
            out.join(", ")
        };
        if !nodes.is_empty() {
            let n = place(nodes, &mut args);
            let mine = format!("SELECT attempt FROM attempt WHERE job_id = ?1 AND node IN ({n})");
            sql.push_str(&format!(
                " AND (json_extract(body, '$.node') IN ({n}) OR json_extract(body, '$.attempt') IN ({mine}) OR claim IN ({mine}))"
            ));
        }
        if !attempts.is_empty() {
            let a = place(attempts, &mut args);
            sql.push_str(&format!(" AND (json_extract(body, '$.attempt') IN ({a}) OR claim IN ({a}))"));
        }
        if !kinds.is_empty() {
            let k = place(kinds, &mut args);
            sql.push_str(&format!(" AND kind IN ({k})"));
        }
        sql.push_str(" ORDER BY seq");
        let mut stmt = conn.prepare(&sql)?;
        let rows = stmt.query_map(rusqlite::params_from_iter(args), |r| {
            Ok(LogRow { seq: r.get(0)?, kind: r.get(1)?, at: r.get(2)?, claim: r.get(3)?, body: r.get(4)?, prev: r.get(5)?, hash: r.get(6)? })
        })?;
        rows.collect()
    }

    pub fn records(&self, job_id: &str, after: i64) -> rusqlite::Result<Vec<LogRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT seq, kind, at, claim, body, prev, hash FROM log WHERE job_id = ?1 AND seq > ?2 ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job_id, after], |r| {
            Ok(LogRow {
                seq: r.get(0)?,
                kind: r.get(1)?,
                at: r.get(2)?,
                claim: r.get(3)?,
                body: r.get(4)?,
                prev: r.get(5)?,
                hash: r.get(6)?,
            })
        })?;
        rows.collect()
    }

    pub fn job(&self, job_id: &str) -> rusqlite::Result<Option<JobRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT job_id, name, version, state, outcome, cancelled, declaration, policy FROM job WHERE job_id = ?1",
            params![job_id],
            |r| {
                Ok(JobRow {
                    job_id: r.get(0)?,
                    name: r.get(1)?,
                    version: r.get::<_, i64>(2)? as u64,
                    state: r.get(3)?,
                    outcome: r.get(4)?,
                    cancelled: r.get::<_, i64>(5)? != 0,
                    declaration: r.get(6)?,
                    policy: r.get(7)?,
                })
            },
        )
        .optional()
    }

    /// Who suspended the job and when, while its suspension lasts (5.14).
    pub fn suspension(&self, job_id: &str) -> rusqlite::Result<Option<(String, String)>> {
        let conn = self.reader.lock().unwrap();
        let row: Option<(Option<String>, Option<String>)> =
            conn.query_row("SELECT suspended_by, suspended_at FROM job WHERE job_id = ?1", params![job_id], |r| Ok((r.get(0)?, r.get(1)?))).optional()?;
        Ok(match row {
            Some((Some(by), Some(at))) => Some((by, at)),
            _ => None,
        })
    }

    /// The job's deadline as it now stands: its admission's, or the latest a suspension or a
    /// resumption set (5.4, 5.14).
    pub fn job_deadline(&self, job_id: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        Ok(conn.query_row("SELECT deadline FROM job WHERE job_id = ?1", params![job_id], |r| r.get(0)).optional()?.flatten())
    }

    /// The project a job is charged to (6.1).
    pub fn job_project(&self, job_id: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT project FROM job WHERE job_id = ?1", params![job_id], |r| r.get(0)).optional()
    }

    /// The jobs of a project, by id.
    pub fn jobs_of_project(&self, project: &str) -> rusqlite::Result<Vec<String>> {
        self.ids("SELECT job_id FROM job WHERE project = ?1 ORDER BY job_id", Some(project))
    }

    /// Jobs whose outcome is not yet decided: what recovery looks at after a restart.
    pub fn unfinished_jobs(&self) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        // A job discharged or abandoned whose nodes are not all ended still has work to recover and to
        // settle: a node blocked on a question, or one that reads what its result node published.
        let mut stmt = conn.prepare(
            "SELECT job_id FROM job WHERE outcome IS NULL              OR (outcome IN ('discharged', 'abandoned', 'failed') AND EXISTS                  (SELECT 1 FROM node WHERE node.job_id = job.job_id AND node.state IN ('admitted', 'running', 'blocked')))              ORDER BY rowid",
        )?;
        let rows = stmt.query_map([], |r| r.get(0))?;
        rows.collect()
    }

    /// The jobs with no outcome whose deadline has passed on the durable clock (FS-265).
    pub fn jobs_past_deadline(&self, now: &str) -> rusqlite::Result<Vec<String>> {
        self.ids("SELECT job_id FROM job WHERE outcome IS NULL AND deadline IS NOT NULL AND deadline <= ?1 ORDER BY rowid", Some(now))
    }

    /// The jobs with no outcome that have a node recorded failed: each may no longer be able to
    /// produce its result (FS-268).
    pub fn jobs_with_failed_nodes(&self) -> rusqlite::Result<Vec<String>> {
        self.ids(
            "SELECT job_id FROM job WHERE outcome IS NULL AND EXISTS (SELECT 1 FROM node WHERE node.job_id = job.job_id AND node.state IN ('failed', 'skipped')) ORDER BY rowid",
            None,
        )
    }

    /// The jobs abandoned or failed that still have a node not yet ended, which the stopper cancels
    /// (FS-435, fixes-8), and
    /// the jobs ended so, or discharged, that still have a question open, which it closes (#146);
    /// and the jobs discharged by their cost cap whose nodes after the result, cancelled, still have
    /// an attempt to end (5.16).
    pub fn jobs_to_stop(&self) -> rusqlite::Result<Vec<String>> {
        self.ids(
            "SELECT job_id FROM job WHERE (outcome IN ('abandoned', 'failed') AND EXISTS (SELECT 1 FROM node WHERE node.job_id = job.job_id AND node.state NOT IN ('success', 'failed', 'cancelled', 'unknown', 'skipped')))              OR (outcome IN ('abandoned', 'failed', 'discharged') AND EXISTS (SELECT 1 FROM question q WHERE q.job_id = job.job_id AND q.open = 1))              OR (outcome = 'discharged' AND EXISTS (SELECT 1 FROM node n WHERE n.job_id = job.job_id AND n.state = 'cancelled'                  AND EXISTS (SELECT 1 FROM attempt a WHERE a.job_id = n.job_id AND a.node = n.name AND a.outcome IS NULL)                  AND json_extract((SELECT body FROM log l WHERE l.kind = 'node' AND l.job_id = n.job_id AND json_extract(l.body, '$.node') = n.name ORDER BY seq DESC LIMIT 1), '$.cancelledBy') = 'budget')) ORDER BY rowid",
            None,
        )
    }

    fn ids(&self, sql: &str, arg: Option<&str>) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(sql)?;
        let rows = match arg {
            Some(a) => stmt.query_map(params![a], |r| r.get(0))?.collect(),
            None => stmt.query_map([], |r| r.get(0))?.collect(),
        };
        rows
    }

    /// Appends the job's `discharged` record if its result was accepted and every node after the
    /// result has ended, while it has no outcome: what drome does at its start for a job decided
    /// before a stop (5.16, FS-507). Whether it did.
    pub fn discharge_if_due(&self, job_id: &str) -> Result<bool, AppendError> {
        let Some(h) = self.holder() else { return Ok(false) };
        let mut done = false;
        self.append_with(job_id, "", |tx, _| {
            let due = discharge_due(tx, h, job_id)?;
            done = due.is_some();
            Ok(due.into_iter().collect())
        })?;
        Ok(done)
    }

    /// Appends `record`, which stops the job, only if the job has no outcome yet, in one
    /// transaction: of two things that stop a job, the first is the one recorded. Whether it was.
    pub fn stop_if_open(&self, job_id: &str, record: Record) -> Result<bool, AppendError> {
        let mut done = false;
        self.append_with(job_id, "", |tx, _| {
            let outcome: Option<Option<String>> = tx.query_row("SELECT outcome FROM job WHERE job_id = ?1", params![job_id], |r| r.get(0)).optional()?;
            done = matches!(outcome, Some(None));
            Ok(if done { vec![record] } else { vec![] })
        })?;
        Ok(done)
    }

    /// How many attempts of nodes named `node` have ended, in any job: the history of a task class
    /// (FS-272).
    pub fn history(&self, node: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT COUNT(*) FROM attempt WHERE node = ?1 AND outcome IS NOT NULL AND role IS NULL", params![node], |r| r.get::<_, i64>(0)).map(|n| n as u64)
    }

    pub fn nodes(&self, job_id: &str) -> rusqlite::Result<Vec<NodeRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(
            "SELECT name, kind, model, tools, state, outcome FROM node WHERE job_id = ?1 ORDER BY rowid",
        )?;
        let rows = stmt.query_map(params![job_id], |r| {
            Ok(NodeRow {
                name: r.get(0)?,
                kind: r.get(1)?,
                model: r.get(2)?,
                tools: serde_json::from_str(&r.get::<_, String>(3)?).unwrap_or_default(),
                state: r.get(4)?,
                outcome: r.get(5)?,
            })
        })?;
        rows.collect()
    }

    pub fn node(&self, job_id: &str, name: &str) -> rusqlite::Result<Option<NodeRow>> {
        Ok(self.nodes(job_id)?.into_iter().find(|n| n.name == name))
    }

    pub fn attempts(&self, job_id: &str, node: &str) -> rusqlite::Result<Vec<AttemptRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(
            "SELECT attempt, node, replaces, outcome, class, output, branch FROM attempt \
             WHERE job_id = ?1 AND node = ?2 AND resolves IS NULL AND role IS NULL ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job_id, node], |r| {
            Ok(AttemptRow {
                attempt: r.get(0)?,
                node: r.get(1)?,
                replaces: r.get(2)?,
                outcome: r.get(3)?,
                class: r.get(4)?,
                output: r.get(5)?,
                branch: r.get::<_, i64>(6)? as u64,
            })
        })?;
        rows.collect()
    }

    /// The node's questions, in the order raised, as `job()` gives them.
    pub fn questions(&self, job_id: &str, node: &str) -> rusqlite::Result<Vec<QuestionRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(&format!("SELECT {QUESTION_COLUMNS} FROM question WHERE job_id = ?1 AND node = ?2 ORDER BY rowid"))?;
        let rows = stmt.query_map(params![job_id, node], question_row)?;
        rows.collect()
    }

    /// One question: its node, whether it is open, what raised it, the attempt that did, what it
    /// names, and where on its route it is.
    pub fn question(&self, job_id: &str, question: &str) -> rusqlite::Result<Option<QuestionRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            &format!("SELECT {QUESTION_COLUMNS} FROM question WHERE job_id = ?1 AND question = ?2"),
            params![job_id, question],
            question_row,
        )
        .optional()
    }

    /// Every open question of a job not finished, with its job: what the question router looks
    /// at (4.2).
    pub fn open_questions(&self) -> rusqlite::Result<Vec<(String, QuestionRow)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(&format!(
            "SELECT q.job_id, {} FROM question q JOIN job j ON j.job_id = q.job_id \
             WHERE q.open = 1 AND j.outcome IS NULL ORDER BY q.rowid",
            QUESTION_COLUMNS.split(", ").map(|c| format!("q.{c}")).collect::<Vec<_>>().join(", ")
        ))?;
        let rows = stmt.query_map([], |r| {
            let job: String = r.get(0)?;
            Ok((job, question_row_at(r, 1)?))
        })?;
        rows.collect()
    }

    /// The entries of the inbox numbered above `after` that stand, oldest first (4.6): each the
    /// latest offer of a question still open, of a job not finished (FS-422).
    pub fn inbox_entries(&self, after: u64) -> rusqlite::Result<Vec<InboxRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT e.seq, e.job_id, e.question, e.offer, e.at, q.node, q.deadline FROM inbox_entry e              JOIN question q ON q.job_id = e.job_id AND q.question = e.question              JOIN job j ON j.job_id = e.job_id              WHERE e.seq > ?1 AND q.open = 1 AND j.outcome IS NULL              AND e.seq = (SELECT MAX(seq) FROM inbox_entry l WHERE l.job_id = e.job_id AND l.question = e.question)              ORDER BY e.seq",
        )?;
        let rows = stmt.query_map(params![after as i64], |r| {
            Ok(InboxRow {
                seq: r.get::<_, i64>(0)? as u64,
                job: r.get(1)?,
                question: r.get(2)?,
                offer: r.get::<_, i64>(3)? as u64,
                offered_at: r.get(4)?,
                node: r.get(5)?,
                deadline: r.get(6)?,
            })
        })?;
        rows.collect()
    }

    /// The bodies of the records of `kind` in a job's log, in order.
    pub fn bodies(&self, job_id: &str, kind: &str) -> rusqlite::Result<Vec<Value>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached("SELECT body FROM log WHERE job_id = ?1 AND kind = ?2 ORDER BY seq")?;
        let rows = stmt.query_map(params![job_id, kind], |r| r.get::<_, String>(0))?;
        let mut out = rows.map(|b| b.map(|b| serde_json::from_str(&b).unwrap_or(Value::Null))).collect::<rusqlite::Result<Vec<Value>>>()?;
        drop(stmt);
        drop(conn);
        for body in out.iter_mut() {
            self.resolve_text(kind, body);
        }
        Ok(out)
    }

    /// An attempt's calls, in the order their intents were recorded.
    pub fn calls(&self, job_id: &str, attempt: &str) -> rusqlite::Result<Vec<CallRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT call, attempt, target_kind, target_name, target_version, class, from_response, \
             from_index, arguments, state, outcome, output, content, purpose FROM call \
             WHERE job_id = ?1 AND attempt = ?2 ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job_id, attempt], call_row)?;
        rows.collect()
    }

    pub fn call(&self, job_id: &str, call: &str) -> rusqlite::Result<Option<CallRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT call, attempt, target_kind, target_name, target_version, class, from_response, \
             from_index, arguments, state, outcome, output, content, purpose FROM call WHERE job_id = ?1 AND call = ?2",
            params![job_id, call],
            call_row,
        )
        .optional()
    }

    /// How many calls the node has made to `target`: the nth call a crash point names counts
    /// these (ARCHITECTURE.md, "Seams").
    pub fn calls_to(&self, job_id: &str, node: &str, target: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT COUNT(*) FROM call c JOIN attempt a ON a.job_id = c.job_id AND a.attempt = c.attempt \
             WHERE c.job_id = ?1 AND a.node = ?2 AND c.target_name = ?3",
            params![job_id, node, target],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n as u64)
    }

    /// Which of the node's calls to `target` the call `call` is, from 1.
    pub fn call_ordinal(&self, job_id: &str, node: &str, target: &str, call: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT COUNT(*) FROM call c JOIN attempt a ON a.job_id = c.job_id AND a.attempt = c.attempt \
             WHERE c.job_id = ?1 AND a.node = ?2 AND c.target_name = ?3 \
             AND c.seq <= (SELECT seq FROM call WHERE job_id = ?1 AND call = ?4)",
            params![job_id, node, target, call],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n as u64)
    }

    /// How many `acts` calls the attempt has made without an approval: its pre-approved calls
    /// (FS-39).
    pub fn pre_approved_made(&self, job_id: &str, attempt: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT COUNT(*) FROM call c WHERE c.job_id = ?1 AND c.attempt = ?2 AND c.class = 'acts' \
             AND NOT EXISTS (SELECT 1 FROM question q WHERE q.job_id = c.job_id AND q.raised_by = 'approval' \
             AND json_extract(q.names, '$.call') = c.call)",
            params![job_id, attempt],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n as u64)
    }

    /// The calls of `attempt` that waited for an approval, were allowed and have settled: what
    /// the attempt that follows it reads first (FS-374).
    pub fn approved_calls(&self, job_id: &str, attempt: &str) -> rusqlite::Result<Vec<CallRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT call, attempt, target_kind, target_name, target_version, class, from_response, \
             from_index, arguments, state, outcome, output, content, purpose FROM call \
             WHERE job_id = ?1 AND attempt = ?2 AND state = 'settled' AND call IN \
             (SELECT json_extract(names, '$.call') FROM question WHERE job_id = ?1 AND raised_by = 'approval') \
             ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job_id, attempt], call_row)?;
        rows.collect()
    }

    /// The body of a call's intent record.
    pub fn intent(&self, job_id: &str, call: &str) -> rusqlite::Result<Option<Value>> {
        let conn = self.reader.lock().unwrap();
        let body: Option<String> = conn
            .query_row(
                "SELECT body FROM log WHERE job_id = ?1 AND kind = 'intent' AND json_extract(body, '$.call') = ?2 \
                 ORDER BY seq DESC LIMIT 1",
                params![job_id, call],
                |r| r.get(0),
            )
            .optional()?;
        Ok(body.and_then(|b| serde_json::from_str(&b).ok()))
    }

    /// The artifacts an attempt's `read` records name.
    pub fn reads(&self, job_id: &str, attempt: &str) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT json_extract(body, '$.artifact') FROM log WHERE job_id = ?1 AND kind = 'read' \
             AND json_extract(body, '$.attempt') = ?2 ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job_id, attempt], |r| r.get(0))?;
        rows.collect()
    }

    /// The artifacts an attempt's `read` records name as read `how`: `input`, `call-output` or
    /// `answer`.
    /// The inputs an attempt read, each with the attempt that published it, when another node's
    /// did (FS-147, FS-156).
    pub fn input_reads(&self, job_id: &str, attempt: &str) -> rusqlite::Result<Vec<(String, Option<String>)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT json_extract(body, '$.artifact'), json_extract(body, '$.producedBy') FROM log WHERE job_id = ?1 AND kind = 'read' \
             AND json_extract(body, '$.attempt') = ?2 AND json_extract(body, '$.as') = 'input' ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job_id, attempt], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect()
    }

    /// The labels the publication of `artifact` by `attempt` carries, as JSON, if one does: the
    /// labels belong to the record that stored the bytes (FS-156, issue #278).
    pub fn publication_labels(&self, job_id: &str, attempt: &str, artifact: &str) -> rusqlite::Result<Option<Value>> {
        let conn = self.reader.lock().unwrap();
        let body: Option<String> = conn
            .query_row(
                "SELECT body FROM log WHERE job_id = ?1 AND kind = 'publication' AND json_extract(body, '$.attempt') = ?2 \
                 AND json_extract(body, '$.artifact') = ?3 ORDER BY seq DESC LIMIT 1",
                params![job_id, attempt, artifact],
                |r| r.get(0),
            )
            .optional()?;
        Ok(body.and_then(|b| serde_json::from_str::<Value>(&b).ok()).map(|b| b["labels"].clone()).filter(|l| !l.is_null()))
    }

    pub fn reads_as(&self, job_id: &str, attempt: &str, how: &str) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT json_extract(body, '$.artifact') FROM log WHERE job_id = ?1 AND kind = 'read' \
             AND json_extract(body, '$.attempt') = ?2 AND json_extract(body, '$.as') = ?3 ORDER BY seq",
        )?;
        let rows = stmt.query_map(params![job_id, attempt, how], |r| r.get(0))?;
        rows.collect()
    }

    pub fn count(&self, sql: &str, job_id: &str) -> rusqlite::Result<u64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(sql, params![job_id], |r| r.get::<_, i64>(0)).map(|n| n as u64)
    }

    /// Every record of `kind` in the job's log, each with its seq, `at` and body, in order.
    pub fn records_of(&self, job_id: &str, kind: &str) -> rusqlite::Result<Vec<(i64, String, Value)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached("SELECT seq, at, body FROM log WHERE job_id = ?1 AND kind = ?2 ORDER BY seq")?;
        let rows = stmt.query_map(params![job_id, kind], |r| {
            Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?, serde_json::from_str(&r.get::<_, String>(2)?).unwrap_or(Value::Null)))
        })?;
        let rows = rows.collect::<rusqlite::Result<Vec<_>>>()?;
        drop(stmt);
        drop(conn);
        Ok(self.resolved(kind, rows))
    }

    /// The jobs that have published a candidate of a fanned-out node (3.4).
    pub fn jobs_with_candidates(&self) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT DISTINCT job_id FROM log WHERE kind = 'publication' AND json_extract(body, '$.branch') IS NOT NULL",
        )?;
        let rows = stmt.query_map([], |r| r.get(0))?;
        rows.collect()
    }

    /// Every publication of `digest`, in any job: its job, seq and body.
    pub fn publications_of(&self, digest: &str) -> rusqlite::Result<Vec<(String, i64, Value)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached(
            "SELECT job_id, seq, body FROM log WHERE kind = 'publication' AND json_extract(body, '$.artifact') = ?1 ORDER BY job_id, seq",
        )?;
        let rows = stmt.query_map(params![digest], |r| {
            Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?, serde_json::from_str(&r.get::<_, String>(2)?).unwrap_or(Value::Null)))
        })?;
        rows.collect()
    }

    /// Every `(job, attempt)` whose candidate retention has dropped.
    pub fn retained(&self) -> rusqlite::Result<Vec<(String, String)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached("SELECT job_id, json_extract(body, '$.attempt') FROM log WHERE kind = 'retention'")?;
        let rows = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect()
    }

    /// The body of the retention record that dropped `digest`, if the index marks it dropped.
    pub fn dropped(&self, digest: &str) -> rusqlite::Result<Option<Value>> {
        let conn = self.reader.lock().unwrap();
        let body: Option<String> = conn.query_row("SELECT body FROM dropped WHERE digest = ?1", params![digest], |r| r.get(0)).optional()?;
        Ok(body.and_then(|b| serde_json::from_str(&b).ok()))
    }

    /// Every digest the index marks dropped.
    pub fn dropped_digests(&self) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare_cached("SELECT digest FROM dropped")?;
        let rows = stmt.query_map([], |r| r.get(0))?;
        rows.collect()
    }

    /// Whether a record of a job other than `job_id` references `digest`.
    pub fn referenced_elsewhere(&self, job_id: &str, digest: &str) -> rusqlite::Result<bool> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT EXISTS (SELECT 1 FROM artifact WHERE digest = ?1 AND job_id != ?2)", params![digest, job_id], |r| r.get::<_, i64>(0))
            .map(|n| n != 0)
    }

    /// Whether `digest` is an item of a Dataset.
    pub fn is_dataset_item(&self, digest: &str) -> rusqlite::Result<bool> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT EXISTS (SELECT 1 FROM dataset_item i WHERE i.digest = ?1 AND NOT EXISTS \n             (SELECT 1 FROM dataset_deletion x WHERE x.dataset = i.dataset AND x.generation = i.generation))",
            params![digest],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n != 0)
    }

    /// Whether any record of any job references `digest` in a way a client may read.
    pub fn servable(&self, digest: &str) -> rusqlite::Result<bool> {
        let conn = self.reader.lock().unwrap();
        // An item of a Dataset is the owner's to read, as the import that made it was (7.1).
        conn.query_row(
            "SELECT EXISTS (SELECT 1 FROM artifact WHERE digest = ?1) OR EXISTS (SELECT 1 FROM dataset_item WHERE digest = ?1) \
             OR EXISTS (SELECT 1 FROM registration WHERE receipt = ?1)",
            params![digest],
            |r| r.get::<_, i64>(0),
        )
        .map(|n| n != 0)
    }

    pub fn catalogue(&self, job_id: &str, call: &str) -> rusqlite::Result<Option<records::Catalogue>> {
        let conn = self.reader.lock().unwrap();
        let body: Option<String> = conn
            .query_row(
                "SELECT body FROM log WHERE job_id = ?1 AND kind = 'catalogue' AND json_extract(body, '$.call') = ?2 \
                 ORDER BY seq LIMIT 1",
                params![job_id, call],
                |r| r.get(0),
            )
            .optional()?;
        Ok(body.and_then(|b| records::read(&b)))
    }

    /// Drops the state tables' rows and rebuilds them from the log. A component test compares
    /// the two; a difference is a bug in `apply`.
    pub fn rebuild_state(&self) -> rusqlite::Result<()> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        for t in ["job", "node", "attempt", "call", "question", "artifact", "dropped", "claim"] {
            tx.execute(&format!("DELETE FROM {t}"), [])?;
        }
        let rows: Vec<(String, i64, String, String, String)> = {
            let mut stmt = tx.prepare("SELECT job_id, seq, kind, at, body FROM log ORDER BY job_id, seq")?;
            let r = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)))?;
            r.collect::<rusqlite::Result<_>>()?
        };
        for (job_id, seq, kind, at, body) in rows {
            apply(&tx, &job_id, seq, &kind, &at, &body)?;
        }
        tx.commit()
    }

    /// The state tables as rows of text, for comparing two builds of them.
    pub fn dump_state(&self) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut out = Vec::new();
        for t in ["job", "node", "attempt", "call", "question", "artifact", "dropped", "claim"] {
            let mut stmt = conn.prepare(&format!("SELECT * FROM {t} ORDER BY 1, 2"))?;
            let n = stmt.column_count();
            let rows = stmt.query_map([], |r| {
                let cols = (0..n)
                    .map(|i| r.get::<_, rusqlite::types::Value>(i).map(|v| format!("{v:?}")))
                    .collect::<rusqlite::Result<Vec<String>>>()?;
                Ok(format!("{t}: {}", cols.join(" | ")))
            })?;
            for r in rows {
                out.push(r?);
            }
        }
        Ok(out)
    }
}

fn claim_from(r: &rusqlite::Row) -> rusqlite::Result<ClaimRow> {
    Ok(ClaimRow {
        job: r.get(0)?,
        attempt: r.get(1)?,
        runner: r.get(2)?,
        generation: r.get::<_, i64>(3)? as u64,
        until: r.get(4)?,
        state: r.get(5)?,
    })
}

/// Whether the job's cancellation is recorded, read in the transaction at hand.
fn job_cancelled_in(c: &Connection, job_id: &str) -> rusqlite::Result<bool> {
    Ok(c.query_row("SELECT cancelled FROM job WHERE job_id = ?1", params![job_id], |r| r.get::<_, i64>(0))
        .optional()?
        .is_some_and(|x| x != 0))
}

fn claim_row(c: &Connection, job_id: &str, attempt: &str) -> rusqlite::Result<Option<ClaimRow>> {
    c.query_row(
        "SELECT job_id, attempt, runner, generation, until, state FROM claim WHERE job_id = ?1 AND attempt = ?2",
        params![job_id, attempt],
        claim_from,
    )
    .optional()
}

fn call_row(r: &rusqlite::Row) -> rusqlite::Result<CallRow> {
    Ok(CallRow {
        call: r.get(0)?,
        attempt: r.get(1)?,
        target_kind: r.get(2)?,
        target_name: r.get(3)?,
        target_version: r.get::<_, i64>(4)? as u64,
        class: r.get(5)?,
        from_response: r.get(6)?,
        from_index: r.get::<_, Option<i64>>(7)?.map(|i| i as u64),
        arguments: r.get(8)?,
        state: r.get(9)?,
        outcome: r.get(10)?,
        output: r.get(11)?,
        content: r.get(12)?,
        purpose: r.get(13)?,
    })
}

#[derive(Clone, Debug)]
pub struct JobRow {
    pub job_id: String,
    pub name: String,
    pub version: u64,
    pub state: String,
    pub outcome: Option<String>,
    pub cancelled: bool,
    /// The digest of the manifest as admitted.
    pub declaration: String,
    /// `<name>@<version>`, or `base@1`.
    pub policy: String,
}

#[derive(Clone, Debug)]
pub struct QuestionRow {
    pub question: String,
    pub node: String,
    pub open: bool,
    pub raised_by: String,
    pub attempt: Option<String>,
    pub names: Option<records::Names>,
    pub addressed_to: String,
    /// Its route, as its record fixes it (FS-213).
    pub route: Vec<String>,
    /// How many times it was offered, and how many of those steps ended without an answer.
    pub offers: u64,
    pub declines: u64,
    /// Whom it was last offered to, and when, on the durable clock.
    pub offered_to: Option<String>,
    pub offered_at: Option<String>,
    /// Its deadline on the durable clock (FS-224), and whether it passed unanswered (4.3).
    pub deadline: Option<String>,
    pub expired: bool,
    /// Why it was closed with no answer, if it was: `cancelled`, with its job (FS-436).
    pub closed: Option<String>,
}

impl QuestionRow {
    /// The step it is offered to now, if its last offer has not been declined.
    pub fn at(&self) -> Option<&str> {
        (self.offers > self.declines).then_some(self.offered_to.as_deref()).flatten()
    }

    /// Whether its route is a person alone: a question reserved for a person (FS-215, FS-216).
    pub fn for_person_alone(&self) -> bool {
        self.route.iter().all(|s| s == "person")
    }
}

const QUESTION_COLUMNS: &str =
    "question, node, open, raised_by, attempt, names, addressed_to, route, offers, declines, offered_to, offered_at, deadline, expired, closed";

fn question_row(r: &rusqlite::Row) -> rusqlite::Result<QuestionRow> {
    question_row_at(r, 0)
}

fn question_row_at(r: &rusqlite::Row, i: usize) -> rusqlite::Result<QuestionRow> {
    let names: Option<String> = r.get(i + 5)?;
    let route: String = r.get(i + 7)?;
    Ok(QuestionRow {
        question: r.get(i)?,
        node: r.get(i + 1)?,
        open: r.get::<_, i64>(i + 2)? != 0,
        raised_by: r.get(i + 3)?,
        attempt: r.get(i + 4)?,
        names: names.and_then(|n| serde_json::from_str(&n).ok()),
        addressed_to: r.get(i + 6)?,
        route: serde_json::from_str(&route).unwrap_or_default(),
        offers: r.get::<_, i64>(i + 8)? as u64,
        declines: r.get::<_, i64>(i + 9)? as u64,
        offered_to: r.get(i + 10)?,
        offered_at: r.get(i + 11)?,
        deadline: r.get(i + 12)?,
        expired: r.get::<_, i64>(i + 13)? != 0,
        closed: r.get(i + 14)?,
    })
}

#[derive(Clone, Debug)]
pub struct NodeRow {
    pub name: String,
    pub kind: String,
    pub model: Option<String>,
    pub tools: Vec<String>,
    pub state: String,
    pub outcome: Option<String>,
}

#[derive(Clone, Debug)]
pub struct AttemptRow {
    pub attempt: String,
    pub node: String,
    pub replaces: Option<String>,
    pub outcome: Option<String>,
    pub class: Option<String>,
    pub output: Option<String>,
    /// The branch it runs in, from 1 (FS-168).
    pub branch: u64,
}

#[derive(Clone, Debug)]
pub struct CallRow {
    pub call: String,
    pub attempt: String,
    pub target_kind: String,
    pub target_name: String,
    pub target_version: u64,
    pub class: Option<String>,
    pub from_response: Option<String>,
    pub from_index: Option<u64>,
    pub arguments: String,
    /// `pending`, `settled` or `closed`.
    pub state: String,
    pub outcome: Option<String>,
    pub output: Option<String>,
    pub content: Option<String>,
    /// For a model request, `step` or `summary`.
    pub purpose: Option<String>,
}

fn migrate(conn: &Connection) -> Result<(), String> {
    let err = |e: rusqlite::Error| format!("migrating the database: {e}");
    conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied TEXT NOT NULL)",
    )
    .map_err(err)?;
    let current: i64 = conn
        .query_row("SELECT COALESCE(MAX(version), 0) FROM schema_version", [], |r| r.get(0))
        .map_err(err)?;
    if current as usize > MIGRATIONS.len() {
        return Err(format!(
            "the database is at schema version {current}, newer than this drome ({}); refusing to start",
            MIGRATIONS.len()
        ));
    }
    for (i, sql) in MIGRATIONS.iter().enumerate().skip(current as usize) {
        let version = i as i64 + 1;
        conn.execute_batch(&format!(
            "BEGIN IMMEDIATE; {sql}; INSERT INTO schema_version (version, applied) VALUES ({version}, '{}'); COMMIT;",
            now()
        ))
        .map_err(err)?;
    }
    Ok(())
}

/// The seq of the job's last record, 0 for none.
fn last_seq(tx: &Transaction, job_id: &str) -> rusqlite::Result<i64> {
    Ok(tx
        .query_row("SELECT seq FROM log WHERE job_id = ?1 ORDER BY seq DESC LIMIT 1", params![job_id], |r| r.get(0))
        .optional()?
        .unwrap_or(0))
}

/// The attempt's calls that are open � intent recorded, neither settled nor closed � each with
/// its target's name and its class, read under the write lock.
pub fn open_calls(tx: &Transaction, job_id: &str, attempt: &str) -> rusqlite::Result<Vec<(String, String, Option<String>)>> {
    let mut stmt = tx.prepare(
        "SELECT call, target_name, class FROM call WHERE job_id = ?1 AND attempt = ?2 AND state = 'pending' ORDER BY seq",
    )?;
    let rows = stmt.query_map(params![job_id, attempt], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?;
    rows.collect()
}

fn append_in(tx: &Transaction, texts: Option<&crate::store::Store>, job_id: &str, claim: &str, records: &[Record]) -> Result<Vec<i64>, AppendError> {
    let (mut seq, mut prev): (i64, String) = tx
        .query_row(
            "SELECT seq, hash FROM log WHERE job_id = ?1 ORDER BY seq DESC LIMIT 1",
            params![job_id],
            |r| Ok((r.get(0)?, r.get(1)?)),
        )
        .optional()?
        .unwrap_or((0, ZERO_HASH.to_string()));
    let mut seqs = Vec::with_capacity(records.len());
    // A stopped job makes no call and starts no attempt (FS-264): the log takes no intent and no
    // attempt after the record that stopped it.
    if records.iter().any(|r| r.kind == <records::Intent as records::Kind>::KIND || r.kind == <records::AttemptStarted as records::Kind>::KIND) && stopped(tx, job_id)? {
        return Err(AppendError::Stopped(job_id.to_string()));
    }
    // Nor does a cancelled job hand over or check an output: once its `cancelled` record is in, an
    // attempt the cancellation has yet to end can neither start, call, emit nor have its output
    // checked (FS-435, issue #139).
    let after_cancel = [
        <records::Intent as records::Kind>::KIND,
        <records::AttemptStarted as records::Kind>::KIND,
        <records::Emitted as records::Kind>::KIND,
        <records::Check as records::Kind>::KIND,
    ];
    if records.iter().any(|r| after_cancel.contains(&r.kind)) && job_cancelled_in(tx, job_id)? {
        return Err(AppendError::Stopped(job_id.to_string()));
    }
    // A claim is released in the append that ends its attempt, after every record the append was
    // given, so that none of theirs moves (ARCHITECTURE.md, "Release").
    let mut queue: std::collections::VecDeque<Record> = records.iter().cloned().collect();
    // At most one `discharged` per append: one given, or one this append adds (5.16).
    let mut discharging = records.iter().any(|r| r.kind == <records::Discharged as records::Kind>::KIND);
    // An append is one moment: every record it holds carries the same time, so that what is
    // recorded together reads as having happened together, a request and its first offer among
    // them (4.8, FS-519, FS-521), however long storing a record's written text takes.
    let at = now();
    while let Some(mut rec) = queue.pop_front() {
        seq += 1;
        // An inbox entry's number is the next of the whole drome's, under the write lock (4.6).
        if rec.kind == <records::Notified as records::Kind>::KIND && rec.body["seq"].as_u64().unwrap_or(0) == 0 {
            let next: i64 = tx.query_row("SELECT COALESCE(MAX(seq), 0) + 1 FROM inbox_entry", [], |r| r.get(0))?;
            rec.body["seq"] = json!(next);
        }
        // A call's catalogue entry carries the labels of what the call carried, as they stand in
        // this append, where its settlement is (FS-509); one given its labels keeps them.
        if rec.kind == <records::Catalogue as records::Kind>::KIND && rec.body["labels"].as_object().is_none_or(|m| m.is_empty()) {
            let call = rec.body["call"].as_str().unwrap_or_default().to_string();
            // The call's own result, given in this append, counts as read (FS-509, fixes-8).
            let results: Vec<String> = records
                .iter()
                .filter(|r| r.body["call"].as_str() == Some(call.as_str()))
                .filter_map(|r| match r.kind {
                    k if k == <records::Settlement as records::Kind>::KIND => r.body["output"].as_str(),
                    k if k == <records::Response as records::Kind>::KIND => r.body["content"].as_str(),
                    _ => None,
                })
                .map(str::to_string)
                .collect();
            rec.body["labels"] = texts::catalogue_labels(tx, job_id, &call, &results)?.to_json();
        }
        // Written text leaves the body for the store, labelled as its writer had read (OQ-22).
        if let Some(h) = texts {
            let mut stripped = rec.body.clone();
            if let Some(taken) = texts::take(rec.kind, &mut stripped) {
                let labels = texts::labels_in(tx, job_id, rec.kind, &rec.body)?;
                let bytes = canon::to_string(&texts::object(job_id, seq, taken));
                let digest = h.put(bytes.as_bytes()).map_err(|e| AppendError::Text(e.to_string()))?;
                label_in(tx, &digest, &labels)?;
                stripped[texts::TEXT] = json!(digest);
                rec.body = stripped;
            }
        }
        let body = canon::to_string(&rec.body);
        let hash = row_hash(&prev, job_id, seq, rec.kind, &at, &body);
        let claim = if claim.is_empty() { claim_column(tx, job_id, &rec)? } else { claim.to_string() };
        tx.execute(
            "INSERT INTO log (job_id, seq, kind, at, claim, body, prev, hash) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
            params![job_id, seq, rec.kind, at, claim, body, prev, hash],
        )?;
        apply(tx, job_id, seq, rec.kind, &at, &body)?;
        // The job's spend is judged where its settlement is appended, in the same transaction
        // (ARCHITECTURE.md, "The job's budget and deadline").
        if rec.kind == <records::Settlement as records::Kind>::KIND && rec.body["costUsd"].as_f64().is_some_and(|c| c > 0.0) {
            // A job whose result was accepted is not abandoned: what runs after its result is
            // cancelled, and the job discharged (5.16, FS-507).
            let after = match texts {
                Some(h) if over_budget(tx, job_id)?.is_some() || project_over_budget(tx, job_id)?.is_some() => budget_after(tx, h, job_id)?,
                _ => None,
            };
            if let Some(recs) = after {
                discharging |= recs.iter().any(|r| r.kind == <records::Discharged as records::Kind>::KIND);
                queue.extend(recs);
            } else if let Some(spent) = over_budget(tx, job_id)? {
                queue.push_back(records::Kind::record(&records::Abandoned { reason: "budget".into(), question: None, spent: Some(spent) }));
            } else if let Some((project, period, spent)) = project_over_budget(tx, job_id)? {
                // The project's cap, reached by the jobs charged to the period together (FS-301).
                let mut stop = records::Kind::record(&records::Abandoned { reason: "budget".into(), question: None, spent: Some(spent) });
                stop.body["budget"] = json!("project");
                stop.body["project"] = json!(project);
                stop.body["period"] = json!(period);
                queue.push_back(stop);
            }
        }
        // A job whose result was accepted is discharged in the append that ends the last of its
        // nodes after the result, or with the decision if none is left to run (5.16, FS-507).
        if !discharging && texts.is_some() && ends_after_decision(&rec) {
            if let Some(discharged) = discharge_due(tx, texts.unwrap(), job_id)? {
                discharging = true;
                queue.push_back(discharged);
            }
        }
        if [<records::Abandoned as records::Kind>::KIND, <records::Failed as records::Kind>::KIND, <records::Discharged as records::Kind>::KIND].contains(&rec.kind)
            || (rec.kind == <records::NodeState as records::Kind>::KIND && rec.body["state"] == "failed")
        {
            STOP_PENDING.store(true, std::sync::atomic::Ordering::SeqCst);
        }
        if seqs.len() < records.len() {
            seqs.push(seq);
        }
        prev = hash;
        if rec.kind == <records::AttemptEnded as records::Kind>::KIND {
            let attempt = rec.body["attempt"].as_str().unwrap_or_default();
            if let Some(held) = claim_row(tx, job_id, attempt)?.filter(|c| c.state == "held") {
                let release = records::Lease { attempt: attempt.into(), runner: held.runner, generation: held.generation, op: "release".into(), until: None, gpus: None, resources: None };
                queue.push_back(records::Kind::record(&release));
            }
        }
    }
    Ok(seqs)
}

/// Set when a record that stops a job, or fails a node, is appended: the stopper looks.
static STOP_PENDING: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

/// Whether the job was abandoned or failed.
fn stopped(tx: &Connection, job_id: &str) -> rusqlite::Result<bool> {
    let outcome: Option<Option<String>> = tx.query_row("SELECT outcome FROM job WHERE job_id = ?1", params![job_id], |r| r.get(0)).optional()?;
    Ok(matches!(outcome.flatten().as_deref(), Some("abandoned" | "failed")))
}

/// The project's cap per period, if its `Project` declares a budget (FS-301).
fn project_cap(c: &Connection, project: &str) -> rusqlite::Result<Option<f64>> {
    let cap: Option<Option<f64>> = c
        .query_row(
            "SELECT json_extract(manifest, '$.spec.budget.perPeriodUsd') FROM object_version WHERE project = ?1 AND kind = 'Project' AND name = ?2 ORDER BY version DESC LIMIT 1",
            params![PROJECTLESS, project],
            |r| r.get(0),
        )
        .optional()?;
    Ok(cap.flatten())
}

/// What the jobs charged to a period of the project cost together, from their settlements.
fn project_spent(c: &Connection, project: &str, period: i64) -> rusqlite::Result<f64> {
    c.query_row(
        "SELECT COALESCE(SUM(json_extract(l.body, '$.costUsd')), 0.0) FROM log l JOIN job j ON j.job_id = l.job_id          WHERE l.kind = 'settlement' AND j.project = ?1 AND j.project_period = ?2",
        params![project, period],
        |r| r.get(0),
    )
}

/// The project, the period and the spend of the job's project, if the spend has reached the
/// project's cap and the job has no outcome yet. The same slack as a job's own cap.
fn project_over_budget(tx: &Connection, job_id: &str) -> rusqlite::Result<Option<(String, i64, f64)>> {
    let row: Option<(String, Option<i64>, Option<String>)> = tx
        .query_row("SELECT project, project_period, outcome FROM job WHERE job_id = ?1", params![job_id], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))
        .optional()?;
    let Some((project, Some(period), None)) = row else { return Ok(None) };
    let Some(cap) = project_cap(tx, &project)? else { return Ok(None) };
    let spent = project_spent(tx, &project, period)?;
    Ok((spent + 1e-9 >= cap).then_some((project, period, spent)))
}

/// The job's spend, if it has reached the job's budget and the job has no outcome yet. A cent's
/// millionth of slack, so that sums of prices meet the cap they add up to.
/// Whether `rec` may end what a job whose result was accepted waits for: a node's end, or the
/// decision that accepts it (5.16).
fn ends_after_decision(rec: &Record) -> bool {
    match rec.kind {
        k if k == <records::NodeState as records::Kind>::KIND => rec.body["state"].as_str().is_some_and(|s| NODE_ENDS.contains(&s)),
        k if k == <records::Acceptance as records::Kind>::KIND => rec.body["decision"] == "accepted",
        _ => false,
    }
}

/// The node states that are ends.
const NODE_ENDS: [&str; 4] = ["success", "failed", "cancelled", "unknown"];

/// The result the job's contract accepted, while the job has no outcome.
fn accepted_open(tx: &Connection, job_id: &str) -> rusqlite::Result<Option<String>> {
    let outcome: Option<Option<String>> = tx.query_row("SELECT outcome FROM job WHERE job_id = ?1", params![job_id], |r| r.get(0)).optional()?;
    if !matches!(outcome, Some(None)) {
        return Ok(None);
    }
    tx.query_row(
        "SELECT json_extract(body, '$.result') FROM log WHERE kind = 'acceptance' AND job_id = ?1 AND json_extract(body, '$.decision') = 'accepted' ORDER BY seq LIMIT 1",
        params![job_id],
        |r| r.get(0),
    )
    .optional()
}

/// The job's declaration as it stands, with every node created at run time, as `runner::declaration`
/// reads it, for its edges alone; none if it cannot be read.
fn graph_in(tx: &Connection, store: &crate::store::Store, job_id: &str) -> rusqlite::Result<Option<Value>> {
    let digest: Option<String> = tx.query_row("SELECT declaration FROM job WHERE job_id = ?1", params![job_id], |r| r.get(0)).optional()?;
    let read = |d: &str| store.get(d).ok().flatten().and_then(|b| serde_json::from_slice::<Value>(&b).ok());
    let Some(mut decl) = digest.as_deref().and_then(read) else { return Ok(None) };
    let mut stmt = tx.prepare_cached("SELECT body FROM log WHERE kind = 'created' AND job_id = ?1 ORDER BY seq")?;
    let created: Vec<String> = stmt.query_map(params![job_id], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
    for body in created {
        let node = serde_json::from_str::<Value>(&body).ok().and_then(|b| b["declaration"].as_str().and_then(read));
        if let (Some(node), Some(nodes)) = (node, decl["spec"]["nodes"].as_array_mut()) {
            nodes.push(node);
        }
    }
    Ok(Some(decl))
}

/// The job's nodes after its result, in the order of its nodes; none if its graph cannot be read.
fn after_in(tx: &Connection, store: &crate::store::Store, job_id: &str) -> rusqlite::Result<Option<Vec<String>>> {
    Ok(graph_in(tx, store, job_id)?.map(|decl| crate::acceptance::after_of(&decl, decl["spec"]["result"].as_str().unwrap_or_default())))
}

fn node_state(tx: &Connection, job_id: &str, node: &str) -> rusqlite::Result<Option<String>> {
    tx.query_row("SELECT state FROM node WHERE job_id = ?1 AND name = ?2", params![job_id, node], |r| r.get(0)).optional()
}

/// The `discharged` record of a job whose result was accepted and whose every node after the
/// result has ended, if it has no outcome yet (5.16, FS-507).
fn discharge_due(tx: &Connection, store: &crate::store::Store, job_id: &str) -> rusqlite::Result<Option<Record>> {
    let Some(result) = accepted_open(tx, job_id)? else { return Ok(None) };
    let Some(after) = after_in(tx, store, job_id)? else { return Ok(None) };
    for n in &after {
        if node_state(tx, job_id, n)?.is_some_and(|s| !NODE_ENDS.contains(&s.as_str())) {
            return Ok(None);
        }
    }
    Ok(Some(records::Kind::record(&records::Discharged { result })))
}

/// The cancellation of every node of `after` that has not ended, `by` what cancelled it, as
/// records, and their names (5.16, FS-507).
pub fn after_cancellations(tx: &Connection, job_id: &str, after: &[String], by: &str, why: &str) -> rusqlite::Result<(Vec<Record>, Vec<String>)> {
    let mut recs = Vec::new();
    let mut names = Vec::new();
    for n in after {
        if node_state(tx, job_id, n)?.is_some_and(|s| !NODE_ENDS.contains(&s.as_str())) {
            let mut rec = records::NodeState::new(n, "cancelled", Some("cancelled"));
            rec.reason = Some(why.into());
            rec.cancelled_by = Some(by.into());
            recs.push(records::Kind::record(&rec));
            names.push(n.clone());
        }
    }
    Ok((recs, names))
}

/// What a job over its cost cap records once its result was accepted: each node after the result
/// that has not ended cancelled, `budget`, after which the job is discharged; or its `discharged`
/// record if none is left. None for a job whose result was not accepted, which is abandoned.
fn budget_after(tx: &Connection, store: &crate::store::Store, job_id: &str) -> rusqlite::Result<Option<Vec<Record>>> {
    let Some(result) = accepted_open(tx, job_id)? else { return Ok(None) };
    let Some(after) = graph_in(tx, store, job_id)?.map(|decl| crate::acceptance::bounded_of(&decl, decl["spec"]["result"].as_str().unwrap_or_default())) else {
        return Ok(None);
    };
    let (recs, _) = after_cancellations(tx, job_id, &after, "budget", "the job's cost cap was reached after its result was accepted")?;
    Ok(Some(if recs.is_empty() { vec![records::Kind::record(&records::Discharged { result })] } else { recs }))
}

fn over_budget(tx: &Connection, job_id: &str) -> rusqlite::Result<Option<f64>> {
    let row: Option<(Option<f64>, Option<String>)> =
        tx.query_row("SELECT cost_cap, outcome FROM job WHERE job_id = ?1", params![job_id], |r| Ok((r.get(0)?, r.get(1)?))).optional()?;
    let Some((Some(cap), None)) = row else { return Ok(None) };
    let spent: f64 = tx.query_row(
        "SELECT COALESCE(SUM(json_extract(body, '$.costUsd')), 0) FROM log WHERE job_id = ?1 AND kind = 'settlement'",
        params![job_id],
        |r| r.get(0),
    )?;
    Ok((spent + 1e-9 >= cap).then_some(spent))
}

/// What the log's `claim` column holds for `rec`: for a `lease` record, the claim it names, empty
/// for a lapse; for a record about an attempt, the claim that attempt holds, if any; otherwise
/// empty, for what drome appends itself (ARCHITECTURE.md, "The log's `claim` column").
fn claim_column(tx: &Transaction, job_id: &str, rec: &Record) -> rusqlite::Result<String> {
    if rec.kind == <records::Lease as records::Kind>::KIND {
        return Ok(serde_json::from_value::<records::Lease>(rec.body.clone()).map(|l| l.claim()).unwrap_or_default());
    }
    let Some(attempt) = rec.body["attempt"].as_str() else { return Ok(String::new()) };
    Ok(claim_row(tx, job_id, attempt)?.filter(|c| c.state == "held").map(|c| format!("{attempt}/{}", c.generation)).unwrap_or_default())
}

/// Records `labels` on `digest` in `tx`, joined with what it had: `labels::record` within an
/// append.
fn label_in(tx: &Transaction, digest: &str, labels: &crate::labels::Labels) -> rusqlite::Result<()> {
    let old: Option<String> = tx.query_row("SELECT labels FROM artifact_label WHERE digest = ?1", params![digest], |r| r.get(0)).optional()?;
    let old = old.and_then(|t| serde_json::from_str::<Value>(&t).ok()).and_then(|v| crate::labels::Labels::parse(&v));
    let now = old.map(|o| o.join(labels)).unwrap_or_else(|| labels.clone());
    tx.execute(
        "INSERT INTO artifact_label (digest, labels) VALUES (?1, ?2) ON CONFLICT (digest) DO UPDATE SET labels = excluded.labels",
        params![digest, canon::to_string(&now.to_json())],
    )?;
    Ok(())
}

fn refer(tx: &Transaction, job_id: &str, digest: &str, what: &str) -> rusqlite::Result<()> {
    tx.execute(
        "INSERT OR IGNORE INTO artifact (job_id, digest, what) VALUES (?1, ?2, ?3)",
        params![job_id, digest, what],
    )?;
    Ok(())
}

/// The row of a call drome did not make, or has not made yet; nothing if it has one.
#[allow(clippy::too_many_arguments)]
fn insert_call(
    tx: &Transaction,
    job_id: &str,
    seq: i64,
    call: &str,
    attempt: &str,
    target: &records::Target,
    from: Option<&records::FromResponse>,
    arguments: Option<&str>,
    state: &str,
) -> rusqlite::Result<()> {
    tx.execute(
        "INSERT OR IGNORE INTO call (job_id, call, attempt, target_kind, target_name, target_version, \
         from_response, from_index, arguments, state, seq) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11)",
        params![
            job_id,
            call,
            attempt,
            target.kind,
            target.key(),
            target.version.unwrap_or(0) as i64,
            from.map(|f| f.response.clone()),
            from.map(|f| f.index as i64),
            arguments.unwrap_or_default(),
            state,
            seq
        ],
    )?;
    Ok(())
}

/// Applies one record to the state tables. Everything here is recomputed from the log by
/// `rebuild_state`, so it reads nothing but the record and the rows earlier records made.
fn apply(tx: &Transaction, job_id: &str, seq: i64, kind: &str, at: &str, body: &str) -> rusqlite::Result<()> {
    use records::*;
    // A record's written text is readable as what it references (OQ-22).
    if !texts::fields(kind).is_empty() {
        if let Some(t) = serde_json::from_str::<Value>(body).ok().and_then(|b| b[texts::TEXT].as_str().map(str::to_string)) {
            refer(tx, job_id, &t, "text")?;
        }
    }
    match kind {
        Admitted::KIND => {
            let Some(a) = read::<Admitted>(body) else { return Ok(()) };
            tx.execute(
                "INSERT INTO job (job_id, name, version, declaration, state, policy, cost_cap, deadline, project, project_period) VALUES (?1, ?2, ?3, ?4, 'admitted', ?5, ?6, ?7, ?8, ?9)",
                params![
                    job_id,
                    a.name,
                    a.version as i64,
                    // A job made from a Template runs on what was made, and a re-application
                    // compares with it (8.2); `declaration` stays the manifest as submitted.
                    a.made.as_ref().unwrap_or(&a.declaration),
                    a.policy,
                    a.cost_cap_usd,
                    a.deadline,
                    a.project.as_deref().unwrap_or(DEFAULT),
                    a.project_period.as_ref().and_then(|p| p["index"].as_i64())
                ],
            )?;
            // The declaration as admitted is what the record names: a client reads it (4.4).
            refer(tx, job_id, &a.declaration, "declaration")?;
            if let Some(made) = &a.made {
                refer(tx, job_id, made, "declaration")?;
            }
            // And the acceptance contract it sealed (8.3).
            if let Some(contract) = &a.accepts {
                refer(tx, job_id, contract, "contract")?;
            }
            for n in a.nodes {
                // And each node as resolved from its Role (8.1).
                if let Some(r) = &n.resolved {
                    refer(tx, job_id, r, "declaration")?;
                }
                tx.execute(
                    "INSERT INTO node (job_id, name, kind, model, tools, state) VALUES (?1, ?2, ?3, ?4, ?5, 'admitted')",
                    params![job_id, n.name, n.kind, n.model, serde_json::to_string(&n.tools).unwrap()],
                )?;
            }
        }
        // A node created at run time joins the graph as a declared one does (4.4).
        Created::KIND => {
            let Some(c) = read::<Created>(body) else { return Ok(()) };
            tx.execute(
                "INSERT INTO node (job_id, name, kind, model, tools, state) VALUES (?1, ?2, ?3, ?4, ?5, 'admitted')",
                params![job_id, c.node, c.resolved.kind, c.resolved.model, serde_json::to_string(&c.resolved.tools).unwrap()],
            )?;
            refer(tx, job_id, &c.declaration, "declaration")?;
            if let Some(r) = &c.resolved.resolved {
                refer(tx, job_id, r, "declaration")?;
            }
        }
        // The declaration a re-application put in force is the one the job's nodes read from now
        // on; a node it adds joins the graph, and one it changes is as it resolved (5.5).
        Reapplied::KIND => {
            let Some(r) = read::<Reapplied>(body) else { return Ok(()) };
            tx.execute("UPDATE job SET declaration = ?2 WHERE job_id = ?1", params![job_id, r.to])?;
            refer(tx, job_id, &r.to, "declaration")?;
            for n in r.resolved.as_object().into_iter().flat_map(|o| o.values()) {
                let Ok(n) = serde_json::from_value::<AdmittedNode>(n.clone()) else { continue };
                if let Some(r) = &n.resolved {
                    refer(tx, job_id, r, "declaration")?;
                }
                let tools = serde_json::to_string(&n.tools).unwrap();
                let updated = tx.execute(
                    "UPDATE node SET kind = ?3, model = ?4, tools = ?5 WHERE job_id = ?1 AND name = ?2",
                    params![job_id, n.name, n.kind, n.model, tools],
                )?;
                if updated == 0 {
                    tx.execute(
                        "INSERT INTO node (job_id, name, kind, model, tools, state) VALUES (?1, ?2, ?3, ?4, ?5, 'admitted')",
                        params![job_id, n.name, n.kind, n.model, tools],
                    )?;
                }
            }
        }
        Cancelled::KIND => {
            tx.execute(
                "UPDATE job SET cancelled = 1, state = 'cancelled', outcome = 'cancelled' WHERE job_id = ?1",
                params![job_id],
            )?;
        }
        // A suspension stands until a `resumed` record; either may set the job's deadline (5.14).
        Suspended::KIND => {
            let Some(s) = read::<Suspended>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE job SET suspended_by = COALESCE(suspended_by, ?2), suspended_at = COALESCE(suspended_at, ?3), deadline = COALESCE(?4, deadline) WHERE job_id = ?1",
                params![job_id, s.by, at, s.deadline],
            )?;
        }
        Resumed::KIND => {
            let Some(r) = read::<Resumed>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE job SET suspended_by = NULL, suspended_at = NULL, deadline = COALESCE(?2, deadline) WHERE job_id = ?1",
                params![job_id, r.deadline],
            )?;
        }
        // The job can no longer produce its result (FS-268).
        Failed::KIND => {
            tx.execute("UPDATE job SET state = 'failed', outcome = 'failed' WHERE job_id = ?1 AND outcome IS NULL", params![job_id])?;
        }
        NodeState::KIND => {
            let Some(n) = read::<NodeState>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE node SET state = ?3, outcome = ?4 WHERE job_id = ?1 AND name = ?2",
                params![job_id, n.node, n.state, n.outcome],
            )?;
            if n.state == "running" {
                tx.execute(
                    "UPDATE job SET state = 'running' WHERE job_id = ?1 AND state = 'admitted'",
                    params![job_id],
                )?;
            }
        }
        AttemptStarted::KIND => {
            let Some(a) = read::<AttemptStarted>(body) else { return Ok(()) };
            tx.execute(
                "INSERT INTO attempt (job_id, attempt, node, replaces, seq, branch, resolves, role) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
                params![job_id, a.attempt, a.node, a.replaces, seq, a.branch() as i64, a.resolves, a.role],
            )?;
        }
        AttemptEnded::KIND => {
            let Some(a) = read::<AttemptEnded>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE attempt SET outcome = ?3, class = ?4 WHERE job_id = ?1 AND attempt = ?2",
                params![job_id, a.attempt, a.outcome, a.class],
            )?;
        }
        Emitted::KIND => {
            let Some(e) = read::<Emitted>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE attempt SET output = ?3 WHERE job_id = ?1 AND attempt = ?2",
                params![job_id, e.attempt, e.output],
            )?;
        }
        Intent::KIND => {
            let Some(i) = read::<Intent>(body) else { return Ok(()) };
            tx.execute(
                "INSERT INTO call (job_id, call, attempt, target_kind, target_name, target_version, class, \
                 from_response, from_index, arguments, state, seq, purpose) \
                 VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, 'pending', ?11, ?12) \
                 ON CONFLICT (job_id, call) DO UPDATE SET state = 'pending', outcome = NULL, \
                 target_version = excluded.target_version, class = excluded.class",
                params![
                    job_id,
                    i.call,
                    i.attempt,
                    i.target.kind,
                    i.target.key(),

                    i.target.version.unwrap_or(0) as i64,
                    i.class,
                    i.from.as_ref().map(|f| f.response.clone()),
                    i.from.as_ref().map(|f| f.index as i64),
                    i.arguments,
                    seq,
                    i.purpose
                ],
            )?;
            refer(tx, job_id, &i.arguments, "arguments")?;
        }
        Settlement::KIND => {
            let Some(s) = read::<Settlement>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE call SET state = 'settled', outcome = 'settled', output = ?3 WHERE job_id = ?1 AND call = ?2",
                params![job_id, s.call, s.output],
            )?;
            refer(tx, job_id, &s.output, "output")?;
        }
        Closing::KIND => {
            let Some(c) = read::<Closing>(body) else { return Ok(()) };
            // A call drome did not make has no intent: its closing brings it into state.
            if let (Some(t), Some(attempt)) = (&c.target, &c.attempt) {
                insert_call(tx, job_id, seq, &c.call, attempt, t, c.from.as_ref(), c.arguments.as_deref(), "closed")?;
            }
            if let Some(a) = &c.arguments {
                refer(tx, job_id, a, "arguments")?;
            }
            tx.execute(
                "UPDATE call SET state = 'closed', outcome = ?3 WHERE job_id = ?1 AND call = ?2",
                params![job_id, c.call, c.outcome],
            )?;
        }
        Response::KIND => {
            let Some(r) = read::<Response>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE call SET content = ?3 WHERE job_id = ?1 AND call = ?2",
                params![job_id, r.call, r.content],
            )?;
            refer(tx, job_id, &r.content, "response")?;
        }
        Read::KIND => {
            let Some(r) = read::<Read>(body) else { return Ok(()) };
            refer(tx, job_id, &r.artifact, "read")?;
        }
        // What Anthropic received through the pass-through, and what it answered, are readable by
        // the digests the record names (1.11).
        crate::claude_code::UPSTREAM => {
            let Ok(b) = serde_json::from_str::<Value>(body) else { return Ok(()) };
            for (field, what) in [("request", "upstream-request"), ("response", "upstream-response")] {
                if let Some(d) = b[field].as_str() {
                    refer(tx, job_id, d, what)?;
                }
            }
        }
        // A message posted, and what a request carried of its conversations, are readable by the
        // digests the records name (9.1).
        Posted::KIND => {
            let Some(p) = read::<Posted>(body) else { return Ok(()) };
            refer(tx, job_id, &p.message, "posted")?;
        }
        Pushed::KIND => {
            let Some(p) = read::<Pushed>(body) else { return Ok(()) };
            let mut named: Vec<&String> = p.messages.iter().chain(p.earlier.iter()).chain(p.earlier_by.values()).collect();
            named.dedup();
            for m in named {
                refer(tx, job_id, m, "pushed")?;
            }
        }
        Question::KIND => {
            let Some(q) = read::<Question>(body) else { return Ok(()) };
            let route = if q.route.is_empty() { vec![q.addressed_to.clone()] } else { q.route.clone() };
            tx.execute(
                "INSERT INTO question (job_id, question, node, addressed_to, names, open, raised_by, attempt, route, deadline) \
                 VALUES (?1, ?2, ?3, ?4, ?5, 1, ?6, ?7, ?8, ?9)",
                params![
                    job_id,
                    q.question,
                    q.node,
                    q.addressed_to,
                    q.names.as_ref().map(|n| serde_json::to_string(n).unwrap()),
                    q.raised_by,
                    q.attempt,
                    serde_json::to_string(&route).unwrap(),
                    q.deadline,
                ],
            )?;
            // A call that waits, for an approval or on a concern, has no intent yet.
            if let (Some(n), Some(attempt)) = (&q.names, &q.attempt) {
                if let (Some(tool), Some(args)) = (&n.tool, &n.arguments) {
                    let t = Target { kind: "tool".into(), name: tool.clone(), version: None, call: None };
                    insert_call(tx, job_id, seq, &n.call, attempt, &t, q.from.as_ref(), Some(args), "waiting")?;
                    refer(tx, job_id, args, "arguments")?;
                }
            }
        }
        Offered::KIND => {
            let Some(o) = read::<Offered>(body) else { return Ok(()) };
            tx.execute(
                "UPDATE question SET offers = offers + 1, offered_to = ?3, offered_at = ?4 WHERE job_id = ?1 AND question = ?2",
                params![job_id, o.question, o.to, at],
            )?;
        }
        records::Notified::KIND => {
            let Some(n) = read::<records::Notified>(body) else { return Ok(()) };
            tx.execute(
                "INSERT INTO inbox_entry (seq, job_id, question, offer, at) VALUES (?1, ?2, ?3, ?4, ?5)",
                params![n.seq as i64, job_id, n.question, n.offer as i64, at],
            )?;
        }
        Declined::KIND => {
            let Some(o) = read::<Declined>(body) else { return Ok(()) };
            tx.execute("UPDATE question SET declines = declines + 1 WHERE job_id = ?1 AND question = ?2", params![job_id, o.question])?;
        }
        Expired::KIND => {
            let Some(e) = read::<Expired>(body) else { return Ok(()) };
            tx.execute("UPDATE question SET open = 0, expired = 1 WHERE job_id = ?1 AND question = ?2", params![job_id, e.question])?;
        }
        Closed::KIND => {
            let Some(c) = read::<Closed>(body) else { return Ok(()) };
            // A re-application's closing is kept as `reapplied:<seq>`, so a refused answer names it.
            let closed = match c.reapplied {
                Some(seq) => format!("{REAPPLIED_PREFIX}{seq}"),
                None => c.reason.clone(),
            };
            tx.execute("UPDATE question SET open = 0, closed = ?3 WHERE job_id = ?1 AND question = ?2", params![job_id, c.question, closed])?;
        }
        Answer::KIND => {
            let Some(a) = read::<Answer>(body) else { return Ok(()) };
            tx.execute("UPDATE question SET open = 0 WHERE job_id = ?1 AND question = ?2", params![job_id, a.question])?;
            if let Some(d) = &a.digest {
                refer(tx, job_id, d, "arguments")?;
            }
        }
        // What a check reported is readable; the output it checked is not, until published: an
        // `emitted` record references nothing a client may read (FS-83).
        Check::KIND => {
            let Some(c) = read::<Check>(body) else { return Ok(()) };
            refer(tx, job_id, &c.detail, "check-detail")?;
            // An agent's answer as emitted, whose fence drome removed, stays readable by its
            // digest under its labels (1.18, FS-762).
            if let Some(e) = &c.emitted {
                refer(tx, job_id, e, "emitted")?;
            }
        }
        // A unit's kept stream, and an output that failed, readable by digest under the labels
        // stored with it, never published (1.16, FS-692, FS-694).
        crate::streams::KIND => {
            let v: Value = serde_json::from_str(body).unwrap_or(Value::Null);
            if let Some(d) = v["digest"].as_str() {
                refer(tx, job_id, d, "stream")?;
            }
        }
        Rejected::KIND => {
            let Some(r) = read::<Rejected>(body) else { return Ok(()) };
            refer(tx, job_id, &r.digest, "rejected")?;
        }
        // What an acceptance check reported is readable, as a fuse's checks' is (5.3).
        Acceptance::KIND => {
            let Some(a) = read::<Acceptance>(body) else { return Ok(()) };
            for c in &a.checks {
                refer(tx, job_id, &c.detail, "check-detail")?;
            }
        }
        // The job's result passed its contract, or it was abandoned: its outcome (FS-262, FS-357).
        Discharged::KIND => {
            tx.execute("UPDATE job SET state = 'discharged', outcome = 'discharged' WHERE job_id = ?1 AND outcome IS NULL", params![job_id])?;
        }
        Abandoned::KIND => {
            tx.execute("UPDATE job SET state = 'abandoned', outcome = 'abandoned' WHERE job_id = ?1 AND outcome IS NULL", params![job_id])?;
        }
        Publication::KIND => {
            let Some(p) = read::<Publication>(body) else { return Ok(()) };
            refer(tx, job_id, &p.artifact, "published")?;
            // Bytes retention dropped, published again, are in the store again.
            tx.execute("DELETE FROM dropped WHERE digest = ?1", params![p.artifact])?;
        }
        Retention::KIND => {
            let Some(r) = read::<Retention>(body) else { return Ok(()) };
            tx.execute(
                "INSERT OR REPLACE INTO dropped (digest, job_id, seq, body) VALUES (?1, ?2, ?3, ?4)",
                params![r.artifact, job_id, seq, body],
            )?;
        }
        records::Checkpoint::KIND => {
            let Some(c) = read::<records::Checkpoint>(body) else { return Ok(()) };
            refer(tx, job_id, &c.artifact, "checkpoint")?;
        }
        Lease::KIND => {
            let Some(l) = read::<Lease>(body) else { return Ok(()) };
            match l.op.as_str() {
                "claim" => {
                    tx.execute(
                        "INSERT OR REPLACE INTO claim (job_id, attempt, runner, generation, until, state, gpus, resources) VALUES (?1, ?2, ?3, ?4, ?5, 'held', ?6, ?7)",
                        params![
                            job_id,
                            l.attempt,
                            l.runner,
                            l.generation as i64,
                            l.until,
                            l.gpus.unwrap_or(0) as i64,
                            l.resources.as_ref().map(|r| r.to_string())
                        ],
                    )?;
                }
                "renew" => {
                    tx.execute(
                        "UPDATE claim SET until = ?4 WHERE job_id = ?1 AND attempt = ?2 AND generation = ?3",
                        params![job_id, l.attempt, l.generation as i64, l.until],
                    )?;
                }
                GIVE_BACK => {
                    tx.execute(
                        "UPDATE claim SET resources = NULL, gpus = 0 WHERE job_id = ?1 AND attempt = ?2 AND generation = ?3",
                        params![job_id, l.attempt, l.generation as i64],
                    )?;
                }
                op @ ("release" | "lapse") => {
                    let state = if op == "release" { "released" } else { "lapsed" };
                    tx.execute(
                        "UPDATE claim SET state = ?4 WHERE job_id = ?1 AND attempt = ?2 AND generation = ?3",
                        params![job_id, l.attempt, l.generation as i64, state],
                    )?;
                }
                _ => {}
            }
        }
        Proposed::KIND => {
            let Some(p) = read::<Proposed>(body) else { return Ok(()) };
            let t = Target { kind: "tool".into(), name: p.tool.clone(), version: None, call: None };
            insert_call(tx, job_id, seq, &p.call, &p.attempt, &t, p.from.as_ref(), Some(&p.arguments), "proposed")?;
            tx.execute("UPDATE call SET outcome = 'proposed' WHERE job_id = ?1 AND call = ?2", params![job_id, p.call])?;
            refer(tx, job_id, &p.arguments, "arguments")?;
        }
        _ => {}
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::records::*;
    use proptest::prelude::*;

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        (dir, db)
    }

    /// A directory for a property test's databases, in memory where the host offers that: each of
    /// its hundreds of cases makes a database and syncs every commit, as drome does, and need not
    /// wait for a disk each time. The syncs are still asked for, and a database closed and opened
    /// again is read from its files; what a loss of power would leave, on a disk or in memory, no
    /// test here shows.
    fn in_memory() -> tempfile::TempDir {
        tempfile::tempdir_in("/dev/shm").or_else(|_| tempfile::tempdir()).unwrap()
    }

    /// `db`, its file `in_memory`.
    fn db_in_memory() -> (tempfile::TempDir, Db) {
        let dir = in_memory();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        (dir, db)
    }

    #[test]
    fn newest_in_lists_each_object_of_a_project_at_its_newest_version() {
        let (_dir, db) = db();
        let m = json!({"spec": {}});
        for (p, k, n, v) in [("pa", "Model", "tm", 1), ("pa", "Model", "tm", 2), ("pa", "Check", "c1", 1), ("pb", "Model", "tm-b", 1)] {
            db.register_in(p, k, n, Some(v), &m, "owner").unwrap();
        }
        let got = db.newest_in("pa", None).unwrap();
        assert_eq!(got, vec![("Check".into(), "c1".into(), 1), ("Model".into(), "tm".into(), 2)]);
        assert_eq!(db.newest_in("pa", Some("Model")).unwrap(), vec![("Model".to_string(), "tm".to_string(), 2)]);
        assert!(db.newest_in("pa", Some("Tool")).unwrap().is_empty());
        assert!(db.newest_in("pc", None).unwrap().is_empty());
    }

    #[test]
    fn a_join_stands_until_its_leave_and_a_repeat_records_nothing() {
        let (_dir, db) = db();
        assert!(db.join_change("default", "c1", "owner", "join", "me", "cli").unwrap());
        assert!(!db.join_change("default", "c1", "owner", "join", "me", "api").unwrap());
        assert!(db.join_change("default", "c1", "session", "join", "me", "api").unwrap());
        assert!(db.join_change("default", "c1", "session", "leave", "me", "api").unwrap());
        assert!(!db.join_change("default", "c1", "session", "leave", "me", "api").unwrap());
        // Another conversation, or project, has joins of its own.
        assert!(!db.join_change("other", "c1", "owner", "leave", "me", "cli").unwrap());
        let rows = db.joins("default", "c1").unwrap();
        let got: Vec<(&str, &str, &str)> = rows.iter().map(|r| (r.who.as_str(), r.action.as_str(), r.surface.as_str())).collect();
        assert_eq!(got, vec![("owner", "join", "cli"), ("session", "join", "api"), ("session", "leave", "api")]);
        assert_eq!(rows.iter().map(|r| r.n).collect::<Vec<_>>(), vec![1, 2, 3]);
        let joined = joined_by(&rows);
        assert_eq!(joined.iter().map(|(w, _)| w.as_str()).collect::<Vec<_>>(), vec!["owner"]);
        assert_eq!(joined[0].1, rows[0].at);
        assert!(db.joins("other", "c1").unwrap().is_empty());
    }

    #[test]
    fn a_post_of_the_owner_names_the_person_and_no_job() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        let store = crate::store::Store::open(&dir.path().join("store")).unwrap();
        let labels = crate::labels::Labels::parse(&json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"})).unwrap();
        let person = Person { who: "owner".into(), by: "me".into(), surface: "cli".into() };
        // The number is the one its agora gave it (10.10).
        let digest = db.post_as(&store, "default", "c1", 1, &person, "hello", &labels).unwrap();
        let row = db.message(&digest).unwrap().unwrap();
        assert_eq!((row.seq, row.job.as_str(), row.node.as_str(), row.attempt.as_str()), (1, "", "", ""));
        assert_eq!(row.person, Some(person.clone()));
        let stored: Value = serde_json::from_slice(&store.get(&digest).unwrap().unwrap()).unwrap();
        assert_eq!(stored["from"], json!({"as": "owner", "by": "me", "surface": "cli"}));
        assert_eq!(stored["text"], "hello");
        db.post_as(&store, "default", "c1", 2, &Person { who: "session".into(), ..person }, "two", &labels).unwrap();
        assert_eq!(db.messages("default", "c1", 1).unwrap()[0].person.as_ref().unwrap().who, "session");
        assert_eq!(db.labels(&digest).unwrap().map(|l| l.contains("internal")), Some(true));
    }

    #[test]
    fn a_copy_is_kept_once_for_each_number_whoever_made_it_first() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        let store = crate::store::Store::open(&dir.path().join("store")).unwrap();
        let labels = crate::labels::Labels::parse(&json!({"confidentiality": {"level": "internal"}, "use": [], "integrity": "trusted"})).unwrap();
        // A message another participant posted, as its agora gave it: copied, labelled, indexed.
        let ana = Poster::Other { participant: "ana".into(), as_name: None };
        let row = db.copy(&store, "default", "c1", 1, &ana, "2026-11-23T10:00:00.000Z", Some("one"), &labels).unwrap();
        assert_eq!((row.seq, row.participant.as_deref(), row.as_name.as_deref(), row.job.as_str()), (1, Some("ana"), None, ""));
        let stored: Value = serde_json::from_slice(&store.get(&row.message).unwrap().unwrap()).unwrap();
        assert_eq!(stored, json!({"conversation": "c1", "seq": 1, "from": {"participant": "ana"}, "at": "2026-11-23T10:00:00.000Z", "text": "one"}));
        assert_eq!(db.labels(&row.message).unwrap().map(|l| l.contains("internal")), Some(true));
        // Read again, it is the copy held: nothing is stored twice, whatever is given now.
        let again = db.copy(&store, "default", "c1", 1, &ana, "2026-11-23T11:00:00.000Z", Some("other"), &labels).unwrap();
        assert_eq!(again, row);
        assert_eq!(db.copy_of(&row.message).unwrap(), Some(("default".to_string(), row.clone())));
        // One posted in another's name, and one its agora gave as erased.
        let d2 = Poster::Other { participant: "d2".into(), as_name: Some("p1 n1".into()) };
        let two = db.copy(&store, "default", "c1", 2, &d2, "2026-11-23T10:00:01.000Z", None, &labels).unwrap();
        assert_eq!((two.participant.as_deref(), two.as_name.as_deref()), (Some("d2"), Some("p1 n1")));
        let stored: Value = serde_json::from_slice(&store.get(&two.message).unwrap().unwrap()).unwrap();
        assert_eq!((stored.get("text"), &stored["erased"], &stored["from"]), (None, &json!(true), &json!({"participant": "d2", "as": "p1 n1"})));
        // A member's post whose number a push copied first names that copy in its records.
        db.append("j1", "", &[admitted("j1")]).unwrap();
        let member = Poster::Member { job: "j1".into(), node: "n1".into(), attempt: "j1-n1-a1".into() };
        let pushed = db.copy(&store, "default", "c1", 3, &member, "2026-11-23T10:00:02.000Z", Some("three"), &labels).unwrap();
        let mut named = String::new();
        let digest = db
            .post(&store, "default", "c1", 3, ("j1", "n1", "j1-n1-a1"), "three", &labels, |seq, message| {
                assert_eq!(seq, 3);
                named = message.to_string();
                vec![]
            })
            .unwrap();
        assert_eq!((digest.as_str(), named.as_str()), (pushed.message.as_str(), pushed.message.as_str()));
        assert_eq!(db.messages("default", "c1", 0).unwrap().iter().map(|r| r.seq).collect::<Vec<_>>(), vec![1, 2, 3]);
        assert_eq!(db.copied_conversations().unwrap(), vec![("default".to_string(), "c1".to_string())]);
        // What drome asked an agora to erase is asked once; its participant name there is kept.
        assert!(!db.agora_erased("default", "c1", 2).unwrap());
        db.set_agora_erased("default", "c1", 2).unwrap();
        db.set_agora_erased("default", "c1", 2).unwrap();
        assert!(db.agora_erased("default", "c1", 2).unwrap() && !db.agora_erased("default", "c1", 1).unwrap());
        assert_eq!(db.agora_participant("default", "c1").unwrap(), None);
        db.set_agora_participant("default", "c1", "drome-under-test").unwrap();
        assert_eq!(db.agora_participant("default", "c1").unwrap().as_deref(), Some("drome-under-test"));
    }

    fn admitted(name: &str) -> Record {
        Admitted {
            declaration: canon::sha256(name.as_bytes()),
            name: name.into(),
            version: 1,
            nodes: vec![AdmittedNode {
                name: "n1".into(),
                kind: "derivation".into(),
                model: None,
                tools: vec![],
                skills: vec![],
                invariants: vec![],
                checks: vec![],
                pool: vec![],
                inputs: vec![],
                carries_out: None,
                datasets: vec![],
                dataset_versions: Default::default(),
                imports: vec![],
                width: None,
                attempt_models: vec![],
                fuse: None,
                judge: None,
                fuse_checks: vec![],
                resolver: None,
                role: None,
                resolved: None,
                agora: vec![],
                models: vec![],
            }],
            policy: base_policy(),
            notify: None,
            by: None,
            policies: Default::default(),
            accepts: None,
            acceptance: None,
            cost_cap_usd: None,
            deadline: None,
            project: None,
            project_period: None,
            template: None,
            params: None,
            made: None,
        }
        .record()
    }

    fn identity() -> Identity {
        Identity { job: "j".into(), job_version: 1, node: "n1".into(), attempt: "a1".into(), policy_version: base_policy(), ..Default::default() }
    }

    #[test]
    fn the_inbox_numbers_its_entries_across_jobs_and_keeps_those_that_stand() {
        let (_d, db) = db();
        let question = |q: &str| Question {
            question: q.into(), node: "n1".into(), addressed_to: "person".into(), raised_by: "underspecified".into(),
            needed: "a repository".into(), why: String::new(), options: vec![], waiting: vec!["n1".into()],
            route: vec!["person".into()], deadline: None, on_expiry: None, default: None, attempt: None, from: None,
            names: None, labels: None, text: None,
        }.record();
        let offer = |q: &str, n: u64| vec![
            Offered { question: q.into(), to: "person".into(), attempt: None }.record(),
            Notified { question: q.into(), offer: n, channel: "inbox".into(), seq: 0 }.record(),
        ];
        let seen = db.inbox.subscribe();
        for (job, q) in [("j", "q1"), ("k", "q2")] {
            db.append(job, "", &[admitted(job), question(q)]).unwrap();
            db.append(job, "", &offer(q, 1)).unwrap();
        }
        assert!(seen.has_changed().unwrap());
        let got: Vec<(u64, String)> = db.inbox_entries(0).unwrap().into_iter().map(|e| (e.seq, e.question)).collect();
        assert_eq!(got, vec![(1, "q1".to_string()), (2, "q2".to_string())]);
        // The record carries the number the append gave it.
        assert_eq!(db.bodies("k", Notified::KIND).unwrap()[0]["seq"], 2);
        assert_eq!(db.inbox_entries(1).unwrap().len(), 1);
        // An answered question's entry leaves; a later offer is a new entry, the earlier one gone.
        db.append("j", "", &[Answer { question: "q1".into(), answer: json!("drome"), by: AnsweredBy { kind: "person".into(), identity: "u".into() },
            text: None, digest: None, note: None, surface: None }.record()]).unwrap();
        db.append("k", "", &offer("q2", 2)).unwrap();
        let got: Vec<(u64, u64)> = db.inbox_entries(0).unwrap().into_iter().map(|e| (e.seq, e.offer)).collect();
        assert_eq!(got, vec![(3, 2)]);
    }

    fn intent(call: &str) -> Record {
        Intent {
            call: call.into(),
            attempt: "a1".into(),
            identity: identity(),
            target: Target { kind: "tool".into(), name: "t".into(), version: Some(1), call: None },
            class: Some("reads".into()),
            compensation: None,
            secret: None,
            arguments: canon::sha256(call.as_bytes()),
            from: None,
            tokens: None,
            purpose: None,
            summarises: None,
            proposal: None,
            candidates: None,
            cache: None,
            people: None,
        }
        .record()
    }

    #[test]
    fn seq_counts_from_one_per_job_and_the_chain_holds() {
        let (_d, db) = db();
        assert_eq!(db.append("j", "", &[admitted("j1")]).unwrap(), vec![1]);
        assert_eq!(db.append("k", "", &[admitted("k1")]).unwrap(), vec![1]);
        assert_eq!(db.append("j", "", &[intent("c1"), intent("c2")]).unwrap(), vec![2, 3]);
        let rows = db.records("j", 0).unwrap();
        assert_eq!(rows.iter().map(|r| r.seq).collect::<Vec<_>>(), vec![1, 2, 3]);
        assert_eq!(rows[0].prev, ZERO_HASH);
        assert_eq!(chain_break("j", &rows), None);
        assert_eq!(db.records("j", 2).unwrap().len(), 1);
    }

    #[test]
    fn an_altered_row_breaks_the_chain() {
        let (_d, db) = db();
        db.append("j", "", &[admitted("j1"), intent("c1"), intent("c2")]).unwrap();
        let mut rows = db.records("j", 0).unwrap();
        rows[1].body = rows[1].body.replace("c1", "cX");
        assert_eq!(chain_break("j", &rows), Some(2));
        let mut rows = db.records("j", 0).unwrap();
        rows.remove(1);
        assert_eq!(chain_break("j", &rows), Some(3));
    }

    #[test]
    fn the_log_refuses_update_and_delete() {
        let (dir, db) = db();
        db.append("j", "", &[admitted("j1")]).unwrap();
        drop(db);
        let c = Connection::open(dir.path().join("drome.db")).unwrap();
        assert!(c.execute("UPDATE log SET kind = 'x'", []).is_err());
        assert!(c.execute("DELETE FROM log", []).is_err());
    }

    #[test]
    fn a_newer_database_is_refused() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("drome.db");
        drop(Db::open(&path).unwrap());
        let c = Connection::open(&path).unwrap();
        c.execute("INSERT INTO schema_version (version, applied) VALUES (99, 'later')", []).unwrap();
        drop(c);
        assert!(Db::open(&path).err().unwrap().contains("newer"));
    }

    #[test]
    fn registering_counts_versions_up() {
        let (_d, db) = db();
        let m = json!({"kind": "Tool"});
        assert_eq!(db.register("Tool", "t", 1, &m).unwrap(), 1);
        // A version the project holds is refused, never replaced (FS-297).
        assert!(matches!(db.register_in(DEFAULT, "Tool", "t", Some(1), &m, ""), Err(RegisterError::Exists(1))));
        assert_eq!(db.register_in(DEFAULT, "Tool", "t", None, &m, "").unwrap(), 2);
        assert_eq!(db.register("Tool", "t", 7, &m).unwrap(), 7);
        assert_eq!(db.resolve("Tool", "t", None).unwrap().unwrap().0, 7);
        assert_eq!(db.resolve("Tool", "t", Some(2)).unwrap().unwrap().0, 2);
        assert!(db.resolve("Tool", "t", Some(3)).unwrap().is_none());
    }

    #[test]
    fn a_name_is_an_object_per_project_and_resolves_in_its_own_then_in_shared() {
        let (_d, db) = db();
        let m = |n: u64| json!({"kind": "Tool", "spec": {"n": n}});
        assert_eq!(db.register_in("pa", "Tool", "t1", Some(1), &m(1), "o").unwrap(), 1);
        assert_eq!(db.register_in("pb", "Tool", "t1", Some(1), &m(2), "o").unwrap(), 1);
        assert_eq!(db.register_in(SHARED, "Tool", "t2", Some(1), &m(3), "o").unwrap(), 1);
        assert_eq!(db.resolve_from("pa", "Tool", "t1", None).unwrap().unwrap().2["spec"]["n"], 1);
        assert_eq!(db.resolve_from("pb", "Tool", "t1", None).unwrap().unwrap().2["spec"]["n"], 2);
        let (found, _, _) = db.resolve_from("pa", "Tool", "t2", None).unwrap().unwrap();
        assert_eq!(found, SHARED);
        assert!(db.resolve_from("pc", "Tool", "t1", None).unwrap().is_none());
        assert_eq!(db.project_holding("Tool", "t1", Some("pb")).unwrap().as_deref(), Some("pb"));
    }

    #[test]
    fn an_output_is_served_once_published_and_not_when_emitted() {
        let (_d, db) = db();
        let output = canon::sha256(b"{\"answer\": 42}");
        let detail = canon::sha256(b"report");
        db.append("j", "", &[admitted("j1"), Emitted { attempt: "a1".into(), output: output.clone() }.record()]).unwrap();
        assert!(!db.servable(&output).unwrap());
        let check = Check {
            fence_removed: None,
            emitted: None,
            attempt: "a1".into(),
            artifact: output.clone(),
            check: "schema".into(),
            version: json!("v"),
            result: "pass".into(),
            detail: detail.clone(),
            ran_in: "drome".into(),
            candidate: None,
            fuse: None,
            streams: None,
        };
        let seqs = db.append("j", "", &[check.record()]).unwrap();
        assert!(db.servable(&detail).unwrap());
        assert!(!db.servable(&output).unwrap());
        let p = Publication {
            attempt: "a1".into(),
            node: "n1".into(),
            artifact: output.clone(),
            checks: seqs,
            supersedes: None,
            labels: None,
            declassified: None,
            branch: None,
            fused: None,
            output: None,
            absent: None,
        };
        db.append("j", "", &[p.record()]).unwrap();
        assert!(db.servable(&output).unwrap());
        let before = db.dump_state().unwrap();
        db.rebuild_state().unwrap();
        assert_eq!(before, db.dump_state().unwrap());
    }

    #[cfg(feature = "test-seams")]
    #[test]
    fn a_refusing_log_appends_nothing() {
        let (_d, db) = db();
        db.append("j", "", &[admitted("j1")]).unwrap();
        db.refuse_appends("j");
        assert!(matches!(db.append("j", "", &[intent("c1")]), Err(AppendError::Refused(_))));
        assert_eq!(db.records("j", 0).unwrap().len(), 1);
    }

    fn started(db: &Db, job: &str, attempt: &str) {
        let s = AttemptStarted {
            attempt: attempt.into(),
            node: "n1".into(),
            replaces: None,
            identity: identity(),
            model: None,
            isolation: "full".into(),
            budget: None,
            recovery: None,
            branch: None,
            round: None,
            resolves: None,
            role: None,
            resources: None,
        };
        db.append(job, "", &[s.record()]).unwrap();
    }

    fn lease_ops(db: &Db, job: &str) -> Vec<(String, String, String)> {
        db.records(job, 0)
            .unwrap()
            .into_iter()
            .filter(|r| r.kind == "lease")
            .map(|r| {
                let b: Value = serde_json::from_str(&r.body).unwrap();
                (b["op"].as_str().unwrap().to_string(), b["runner"].as_str().unwrap().to_string(), r.claim)
            })
            .collect()
    }

    const LEASE: std::time::Duration = std::time::Duration::from_secs(10);

    #[test]
    fn of_runners_claiming_at_once_exactly_one_wins() {
        let (_d, db) = db();
        let db = std::sync::Arc::new(db);
        for round in 0..20 {
            let job = format!("j{round}");
            db.append(&job, "", &[admitted(&job)]).unwrap();
            started(&db, &job, "a1");
            let tries: Vec<_> = (0..8)
                .map(|r| {
                    let (db, job) = (db.clone(), job.clone());
                    std::thread::spawn(move || db.claim(&job, "a1", &format!("runner-{r}"), LEASE, None).unwrap())
                })
                .collect();
            let won = tries.into_iter().map(|t| t.join().unwrap()).filter(|c| *c == Claimed::Won(1)).count();
            assert_eq!(won, 1);
            let ops = lease_ops(&db, &job);
            assert_eq!(ops.len(), 1);
            assert_eq!(ops[0].2, "a1/1");
        }
    }

    #[test]
    fn a_cancelled_jobs_log_takes_no_claim_renewal_start_call_or_output_until_its_attempts_end() {
        let (_d, db) = db();
        db.append("j", "", &[admitted("j1")]).unwrap();
        started(&db, "j", "a1");
        started(&db, "j", "a2");
        assert_eq!(db.claim("j", "a1", "runner-1", LEASE, None).unwrap(), Claimed::Won(1));
        let before = db.records("j", 0).unwrap().len();
        db.append("j", "", &[Cancelled { by: "owner".into() }.record()]).unwrap();
        // An attempt the cancellation has yet to end is neither claimed nor renewed.
        assert_eq!(db.claim("j", "a2", "runner-1", LEASE, None).unwrap(), Claimed::Lost);
        assert_eq!(db.renew("j", "a1", 1, LEASE, None).unwrap(), Renewal::Refused);
        // Nor does it start, call, emit or have an output checked.
        let emitted = Emitted { attempt: "a1".into(), output: canon::sha256(b"out") }.record();
        let s = AttemptStarted {
            attempt: "a3".into(),
            node: "n1".into(),
            replaces: None,
            identity: identity(),
            model: None,
            isolation: "full".into(),
            budget: None,
            recovery: None,
            branch: None,
            round: None,
            resolves: None,
            role: None,
            resources: None,
        };
        for rec in [intent("c1"), emitted, s.record()] {
            let kind = rec.kind.to_string();
            assert!(matches!(db.append("j", "", &[rec]), Err(AppendError::Stopped(_))), "{kind} was taken");
        }
        assert_eq!(db.records("j", 0).unwrap().len(), before + 1);
        // What the cancellation records is taken: the attempts' ends, which release the claim.
        let ended = |a: &str| AttemptEnded { attempt: a.into(), outcome: "cancelled".into(), ..Default::default() }.record();
        db.append("j", "", &[ended("a1"), ended("a2"), NodeState::new("n1", "cancelled", Some("cancelled")).record()]).unwrap();
        assert_eq!(lease_ops(&db, "j").last().unwrap().0, "release");
    }

    #[test]
    fn records_carry_the_claim_held_and_an_end_releases_it() {
        let (_d, db) = db();
        db.append("j", "", &[admitted("j1")]).unwrap();
        started(&db, "j", "a1");
        assert_eq!(db.claim("j", "a1", "runner-1", LEASE, None).unwrap(), Claimed::Won(1));
        assert_eq!(db.renew("j", "a1", 1, LEASE, None).unwrap(), Renewal::Renewed);
        assert_eq!(db.renew("j", "a1", 2, LEASE, None).unwrap(), Renewal::Refused);
        db.append("j", "", &[intent("c1")]).unwrap();
        let ended = AttemptEnded { attempt: "a1".into(), outcome: "success".into(), ..Default::default() };
        let seqs = db.append("j", "", &[ended.record(), NodeState::new("n1", "success", Some("success")).record()]).unwrap();
        assert_eq!(seqs.len(), 2);
        let rows = db.records("j", 0).unwrap();
        let claims: Vec<(&str, &str)> = rows.iter().map(|r| (r.kind.as_str(), r.claim.as_str())).collect();
        // The release follows every record the ending append was given.
        assert_eq!(
            claims[2..],
            [("lease", "a1/1"), ("lease", "a1/1"), ("intent", "a1/1"), ("attempt-ended", "a1/1"), ("node", ""), ("lease", "a1/1")]
        );
        assert_eq!(lease_ops(&db, "j").last().unwrap().0, "release");
        assert_eq!(db.renew("j", "a1", 1, LEASE, None).unwrap(), Renewal::Refused);
        assert_eq!(db.claim("j", "a1", "runner-2", LEASE, None).unwrap(), Claimed::Lost);
        let before = db.dump_state().unwrap();
        db.rebuild_state().unwrap();
        assert_eq!(before, db.dump_state().unwrap());
    }

    /// A host with one GPU, and an attempt given it.
    struct OneGpu {
        given: crate::resources::Given,
        wanted: Value,
        inventory: crate::resources::Inventory,
    }

    impl OneGpu {
        fn new() -> OneGpu {
            let inventory = crate::resources::Inventory {
                cpus: 2,
                cpu_ids: vec![0, 1],
                memory_mib: 1024,
                gpus: vec![crate::resources::Gpu { index: 0, kind: "gpu".into(), devices: vec![], libraries: vec![], backend: None, facts: Default::default() }],
                disk_mib: 0,
                kvm: false,
                kvm_device: None,
            };
            let wanted = json!({"gpus": 1});
            OneGpu { given: crate::resources::plan(&inventory, &[], &wanted), wanted, inventory }
        }

        fn want(&self) -> Want<'_> {
            Want { given: &self.given, wanted: &self.wanted, inventory: &self.inventory, also: &[], memory: None }
        }
    }

    #[test]
    fn a_lease_past_its_end_is_not_renewed_and_its_lapse_frees_its_gpus() {
        let (_d, db) = db();
        db.append("j", "", &[admitted("j1")]).unwrap();
        started(&db, "j", "a1");
        started(&db, "j", "a2");
        let one_gpu = OneGpu::new();
        assert_eq!(db.claim("j", "a1", "runner-1", LEASE, Some(&one_gpu.want())).unwrap(), Claimed::Won(1));
        // The only GPU is held: a2 waits, recorded once, with what it wants and what is free.
        assert_eq!(db.claim("j", "a2", "runner-1", LEASE, Some(&one_gpu.want())).unwrap(), Claimed::Waiting);
        assert_eq!(db.claim("j", "a2", "runner-1", LEASE, Some(&one_gpu.want())).unwrap(), Claimed::Waiting);
        let waiting = db.records_of("j", "waiting").unwrap();
        assert_eq!(waiting.len(), 1);
        assert_eq!((&waiting[0].2["resources"], &waiting[0].2["free"]["gpus"]), (&json!({"gpus": 1}), &json!([])));
        assert_eq!(db.held_resources().unwrap(), vec![one_gpu.given.clone()]);
        // Looked at from past the lease's end, the renewal is refused as expired.
        let later = clock() + std::time::Duration::from_secs(11);
        assert_eq!(db.claims_ended_by(later).unwrap().len(), 1);
        assert_eq!(db.renew("j", "a1", 1, LEASE, Some(later)).unwrap(), Renewal::Expired);
        let lapse = Lease { attempt: "a1".into(), runner: "runner-1".into(), generation: 1, op: "lapse".into(), until: None, gpus: None, resources: None };
        let ended = AttemptEnded { attempt: "a1".into(), outcome: "stalled".into(), ..Default::default() };
        db.append("j", "", &[lapse.record(), ended.record()]).unwrap();
        // The lapse and the end are drome's own, and no release follows a lapse.
        let rows = db.records("j", 0).unwrap();
        let tail: Vec<(&str, &str)> = rows[rows.len() - 2..].iter().map(|r| (r.kind.as_str(), r.claim.as_str())).collect();
        assert_eq!(tail, [("lease", ""), ("attempt-ended", "")]);
        assert_eq!(db.renew("j", "a1", 1, LEASE, None).unwrap(), Renewal::Refused);
        assert_eq!(db.claim("j", "a2", "runner-1", LEASE, Some(&one_gpu.want())).unwrap(), Claimed::Won(1));
    }

    fn decision(result: &str) -> Record {
        Acceptance {
            attempt: "a1".into(),
            result: result.into(),
            decision: "accepted".into(),
            checks: vec![AcceptedCheck { check: "chk".into(), version: 1, outcome: "pass".into(), detail: canon::sha256(b"detail") }],
            judge: None,
            question: None,
            by: None,
            answer: None,
            text: None,
        }
        .record()
    }

    #[test]
    fn a_job_is_discharged_or_abandoned_by_its_log_alone() {
        let (_d, db) = db();
        db.append("j", "", &[admitted("j1"), NodeState::new("n1", "success", Some("success")).record()]).unwrap();
        assert_eq!(db.job("j").unwrap().unwrap().outcome, None);
        let result = canon::sha256(b"result");
        db.append("j", "", &[decision(&result), Discharged { result: result.clone() }.record()]).unwrap();
        let job = db.job("j").unwrap().unwrap();
        assert_eq!((job.state.as_str(), job.outcome.as_deref()), ("discharged", Some("discharged")));
        // What a check reported is readable by a client, as a fuse's checks' is.
        assert!(db.servable(&canon::sha256(b"detail")).unwrap());
        // A job decided is decided once: nothing after it changes its outcome, and a restart finds it so.
        db.append("j", "", &[Abandoned { reason: "acceptance-unanswered".into(), question: Some("q".into()), spent: None }.record()]).unwrap();
        db.rebuild_state().unwrap();
        assert_eq!(db.job("j").unwrap().unwrap().outcome.as_deref(), Some("discharged"));
        assert!(db.unfinished_jobs().unwrap().is_empty());
        // Its nodes not all ended, a job decided still has work to settle.
        db.append("j", "", &[NodeState::new("n1", "running", None).record()]).unwrap();
        assert_eq!(db.unfinished_jobs().unwrap(), vec!["j".to_string()]);
    }

    /// A Db holding a store, and a job `j` admitted with the result `p1` read by `e1`, `e2` reading
    /// `e1`, and `n2` beside them (5.16), its cost cap `cap`.
    fn after_job(cap: Option<f64>) -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        let store = crate::store::Store::open(&dir.path().join("store")).unwrap();
        let decl = json!({"kind": "Job", "metadata": {"name": "j1"}, "spec": {"result": "p1", "nodes": [
            {"name": "p1"}, {"name": "e1", "inputs": [{"from": "p1"}]}, {"name": "n2"}, {"name": "e2", "inputs": [{"from": "e1"}]}]}});
        let digest = store.put(&canon::to_vec(&decl)).unwrap();
        db.hold_texts(store);
        let mut admitted = admitted("j1");
        admitted.body["declaration"] = json!(digest);
        let one = admitted.body["nodes"][0].clone();
        admitted.body["nodes"] = json!(["p1", "e1", "n2", "e2"].iter().map(|n| { let mut x = one.clone(); x["name"] = json!(n); x }).collect::<Vec<_>>());
        if let Some(cap) = cap {
            admitted.body["costCapUsd"] = json!(cap);
        }
        db.append("j", "", &[admitted]).unwrap();
        (dir, db)
    }

    fn kinds(db: &Db) -> Vec<String> {
        db.records("j", 0).unwrap().into_iter().map(|r| r.kind).collect()
    }

    #[test]
    fn a_job_is_discharged_in_the_append_that_ends_the_last_node_after_its_result() {
        let (_d, db) = after_job(None);
        let result = canon::sha256(b"result");
        db.append("j", "", &[NodeState::new("p1", "success", Some("success")).record(), NodeState::new("n2", "running", None).record()]).unwrap();
        // The decision, with n2 cancelled: e1 and e2 are still to run, and the job has no outcome.
        db.append("j", "", &[decision(&result), NodeState::new("n2", "cancelled", Some("cancelled")).record()]).unwrap();
        assert_eq!(db.job("j").unwrap().unwrap().outcome, None);
        assert_eq!(db.unfinished_jobs().unwrap(), vec!["j".to_string()]);
        db.append("j", "", &[NodeState::new("e1", "running", None).record()]).unwrap();
        db.append("j", "", &[NodeState::new("e1", "success", Some("success")).record()]).unwrap();
        assert_eq!(db.job("j").unwrap().unwrap().outcome, None, "e2 reads e1, and is after the result too");
        let seqs = db.append("j", "", &[NodeState::new("e2", "failed", Some("failed")).record()]).unwrap();
        let rows = db.records("j", 0).unwrap();
        let discharged: Vec<&LogRow> = rows.iter().filter(|r| r.kind == "discharged").collect();
        assert_eq!(discharged.len(), 1);
        assert_eq!(discharged[0].seq, seqs[0] + 1, "in the same append, right after the node's end");
        assert_eq!(db.job("j").unwrap().unwrap().outcome.as_deref(), Some("discharged"));
        // Nothing after it adds another.
        db.append("j", "", &[NodeState::new("n2", "cancelled", Some("cancelled")).record()]).unwrap();
        assert_eq!(kinds(&db).iter().filter(|k| *k == "discharged").count(), 1);
        assert_eq!(db.discharge_if_due("j").unwrap(), false);
    }

    #[test]
    fn a_decision_with_nothing_after_the_result_left_to_run_discharges_at_once() {
        let (_d, db) = after_job(None);
        let result = canon::sha256(b"result");
        let ends = ["p1", "e1", "e2"].map(|n| NodeState::new(n, "success", Some("success")).record());
        db.append("j", "", &ends).unwrap();
        db.append("j", "", &[decision(&result)]).unwrap();
        assert_eq!(db.job("j").unwrap().unwrap().outcome.as_deref(), Some("discharged"));
        // A decision that carries its own discharged record gets no second one.
        let (_d2, db2) = after_job(None);
        db2.append("j", "", &ends).unwrap();
        db2.append("j", "", &[decision(&result), Discharged { result }.record()]).unwrap();
        assert_eq!(kinds(&db2).iter().filter(|k| *k == "discharged").count(), 1);
    }

    #[test]
    fn the_cost_cap_after_the_result_cancels_what_runs_after_it_and_discharges_the_job() {
        let (_d, db) = after_job(Some(1.0));
        let result = canon::sha256(b"result");
        db.append("j", "", &[NodeState::new("p1", "success", Some("success")).record(), decision(&result), NodeState::new("n2", "cancelled", Some("cancelled")).record()]).unwrap();
        db.append("j", "", &[NodeState::new("e1", "running", None).record(), costing("c1", 2.0)]).unwrap();
        let rows = db.records("j", 0).unwrap();
        assert!(rows.iter().all(|r| r.kind != "abandoned"), "{:?}", kinds(&db));
        let cancelled: Vec<Value> = rows.iter().filter(|r| r.kind == "node").map(|r| serde_json::from_str::<Value>(&r.body).unwrap()).filter(|b| b["state"] == "cancelled" && b["cancelledBy"] == "budget").collect();
        assert_eq!(cancelled.iter().map(|b| b["node"].as_str().unwrap()).collect::<Vec<_>>(), vec!["e1", "e2"]);
        assert_eq!(db.job("j").unwrap().unwrap().outcome.as_deref(), Some("discharged"));
        // A job whose result was not accepted is abandoned by its cap, as before.
        let (_d2, db2) = after_job(Some(1.0));
        db2.append("j", "", &[costing("c1", 2.0)]).unwrap();
        assert_eq!(db2.job("j").unwrap().unwrap().outcome.as_deref(), Some("abandoned"));
    }

    proptest! {
        #![proptest_config(ProptestConfig::with_cases(32))]
        /// However the nodes after the result end, and in whatever order, the job is discharged
        /// once, only after the last of them, and a rebuild of the state from the log finds it so.
        #[test]
        fn discharged_once_after_the_last_node_after_the_result(order in Just(vec!["e1", "e2"]).prop_shuffle(), outcomes in proptest::collection::vec(0usize..3, 2)) {
            let (_d, db) = after_job(None);
            let result = canon::sha256(b"result");
            db.append("j", "", &[NodeState::new("p1", "success", Some("success")).record(), decision(&result)]).unwrap();
            let names = ["success", "failed", "cancelled"];
            let mut last = 0;
            for (n, o) in order.iter().zip(&outcomes) {
                prop_assert_eq!(db.job("j").unwrap().unwrap().outcome, None);
                last = db.append("j", "", &[NodeState::new(n, names[*o], Some(names[*o])).record()]).unwrap()[0];
            }
            let rows = db.records("j", 0).unwrap();
            let discharged: Vec<i64> = rows.iter().filter(|r| r.kind == "discharged").map(|r| r.seq).collect();
            prop_assert_eq!(discharged, vec![last + 1]);
            db.rebuild_state().unwrap();
            let outcome = db.job("j").unwrap().unwrap().outcome;
            prop_assert_eq!(outcome.as_deref(), Some("discharged"));
        }
    }

    #[test]
    fn a_re_application_puts_its_declaration_in_force_and_is_replayed_from_the_log() {
        let (_d, db) = db();
        let to = canon::sha256(b"the new declaration");
        let node = |name: &str, model: &str| json!({"name": name, "kind": "derivation", "model": model, "tools": []});
        let reapplied = Reapplied {
            from: canon::sha256(b"j1"),
            to: to.clone(),
            by: "person-1".into(),
            changes: json!({"added": ["n2"], "cancelled": [], "rederived": [], "stale": [], "next": ["n1"]}),
            resolved: json!({"n1": node("n1", "tm@2"), "n2": node("n2", "tm@1")}),
        };
        db.append("j", "", &[admitted("j1"), reapplied.record(), NodeState::new("n2", "admitted", None).record()]).unwrap();
        // The job reads its new declaration; the node it changed has what it now resolves to, and
        // the one it added is in the graph, not started.
        assert_eq!(db.job("j").unwrap().unwrap().declaration, to);
        let nodes = db.nodes("j").unwrap();
        let held: Vec<(&str, Option<&str>, &str)> = nodes.iter().map(|n| (n.name.as_str(), n.model.as_deref(), n.state.as_str())).collect();
        assert_eq!(held, [("n1", Some("tm@2"), "admitted"), ("n2", Some("tm@1"), "admitted")]);
        // A restart recomputes the same state from the log.
        let before = db.dump_state().unwrap();
        db.rebuild_state().unwrap();
        assert_eq!(before, db.dump_state().unwrap());
    }

    /// A job admitted with a budget of `cap` dollars, and a deadline.
    fn admitted_with(name: &str, cap: f64, deadline: &str) -> Record {
        let mut r = admitted(name);
        r.body["costCapUsd"] = json!(cap);
        r.body["deadline"] = json!(deadline);
        r
    }

    fn costing(call: &str, usd: f64) -> Record {
        Settlement { cost_usd: Some(usd), ..Settlement::of(call, canon::sha256(call.as_bytes())) }.record()
    }

    #[test]
    fn the_settlement_that_reaches_the_job_budget_abandons_the_job_in_its_own_append() {
        let (_d, db) = db();
        db.append("j", "", &[admitted_with("j1", 1.0, "2999-01-01T00:00:00.000Z")]).unwrap();
        db.append("j", "", &[costing("c1", 0.4)]).unwrap();
        assert_eq!(db.job("j").unwrap().unwrap().outcome, None);
        let seqs = db.append("j", "", &[costing("c2", 0.3), costing("c3", 0.3)]).unwrap();
        let log = db.records_of("j", Abandoned::KIND).unwrap();
        assert_eq!(log.len(), 1);
        // It follows the settlement that reached the budget, and is the job's outcome.
        assert!(log[0].0 > seqs[1], "{log:?} after {seqs:?}");
        assert_eq!(log[0].2["reason"], "budget");
        assert_eq!(db.job("j").unwrap().unwrap().outcome.as_deref(), Some("abandoned"));
        // A stopped job's log takes no intent and no attempt, and is abandoned once.
        assert!(matches!(db.append("j", "", &[intent("c4")]), Err(AppendError::Stopped(_))));
        db.append("j", "", &[costing("c5", 0.5)]).unwrap();
        assert_eq!(db.records_of("j", Abandoned::KIND).unwrap().len(), 1);
    }

    /// A job of `project` charged to its period `index`.
    fn admitted_in(name: &str, project: &str, index: i64) -> Record {
        let mut r = admitted(name);
        r.body["project"] = json!(project);
        r.body["projectPeriod"] = json!({"index": index, "start": "2026-01-01T00:00:00.000Z", "end": "2026-01-01T01:00:00.000Z"});
        r
    }

    #[test]
    fn a_projects_jobs_reach_its_cap_together_period_by_period_and_a_restart_keeps_it() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("drome.db");
        let db = Db::open(&path).unwrap();
        let project = json!({"kind": "Project", "spec": {"members": [], "budget": {"perPeriodUsd": 1.0, "periodSeconds": 3600}}});
        db.register_in(PROJECTLESS, "Project", "pa", Some(1), &project, "owner").unwrap();
        db.append("j1", "", &[admitted_in("j1", "pa", 0), costing("c1", 0.6)]).unwrap();
        db.append("j2", "", &[admitted_in("j2", "pa", 0)]).unwrap();
        // Another project's spend, and the next period's, count for neither.
        db.append("j9", "", &[admitted_in("j9", "pb", 0), costing("c1", 5.0)]).unwrap();
        db.append("j4", "", &[admitted_in("j4", "pa", 1), costing("c1", 0.1)]).unwrap();
        assert_eq!(db.project_period("pa", 0).unwrap(), (0.6, Some(1.0)));
        assert_eq!(db.job("j1").unwrap().unwrap().outcome, None);
        // The settlement that takes the two jobs to the cap stops the job it is of, naming the
        // project's budget and the period.
        db.append("j2", "", &[costing("c1", 0.6)]).unwrap();
        let stop = db.records_of("j2", Abandoned::KIND).unwrap();
        assert_eq!(stop.len(), 1);
        assert_eq!((&stop[0].2["reason"], &stop[0].2["budget"], &stop[0].2["project"], &stop[0].2["period"]), (&json!("budget"), &json!("project"), &json!("pa"), &json!(0)));
        assert_eq!(db.project_period("pa", 1).unwrap().0, 0.1);
        assert_eq!(db.project_periods("pa", 11).unwrap(), vec![1, 0]);
        assert_eq!(db.jobs_of_project("pa").unwrap(), vec!["j1".to_string(), "j2".into(), "j4".into()]);
        // A restart: the state rebuilt from the log, and the database opened again, hold the same.
        let before = db.dump_state().unwrap();
        db.rebuild_state().unwrap();
        assert_eq!(before, db.dump_state().unwrap());
        drop(db);
        let db = Db::open(&path).unwrap();
        assert_eq!(db.project_period("pa", 0).unwrap(), (1.2, Some(1.0)));
        assert_eq!(db.job_project("j9").unwrap().as_deref(), Some("pb"));
        // A job admitted before area 6.1 is the default project's, with no period.
        db.append("j0", "", &[admitted("j0")]).unwrap();
        assert_eq!(db.job_project("j0").unwrap().as_deref(), Some(DEFAULT));
    }

    #[test]
    fn a_suspension_stands_until_resumed_and_its_deadlines_replace_the_admissions() {
        let (_d, db) = db();
        db.append("j", "", &[admitted_with("j1", 1.0, "2000-01-01T00:01:00.000Z")]).unwrap();
        assert_eq!(db.suspension("j").unwrap(), None);
        db.append("j", "", &[Suspended { by: "owner".into(), deadline: None }.record()]).unwrap();
        let (by, at) = db.suspension("j").unwrap().expect("suspended");
        assert_eq!(by, "owner");
        assert_eq!(db.job_deadline("j").unwrap().as_deref(), Some("2000-01-01T00:01:00.000Z"));
        // A second suspension with a deadline keeps who suspended it and since when.
        db.append("j", "", &[Suspended { by: "other".into(), deadline: Some("2000-01-01T00:03:00.000Z".into()) }.record()]).unwrap();
        assert_eq!(db.suspension("j").unwrap(), Some(("owner".into(), at)));
        assert_eq!(db.job_deadline("j").unwrap().as_deref(), Some("2000-01-01T00:03:00.000Z"));
        db.append("j", "", &[Resumed { by: "owner".into(), seconds: Some(5.0), deadline: Some("2000-01-01T00:02:00.000Z".into()) }.record()]).unwrap();
        assert_eq!(db.suspension("j").unwrap(), None);
        assert_eq!(db.job_deadline("j").unwrap().as_deref(), Some("2000-01-01T00:02:00.000Z"));
        // Recomputed from the log, the state is the same.
        db.append("j", "", &[Suspended { by: "owner".into(), deadline: None }.record()]).unwrap();
        let before = (db.suspension("j").unwrap(), db.job_deadline("j").unwrap());
        db.rebuild_state().unwrap();
        assert_eq!((db.suspension("j").unwrap(), db.job_deadline("j").unwrap()), before);
    }

    #[test]
    fn a_job_is_stopped_by_the_first_of_what_stops_it() {
        let (_d, db) = db();
        db.append("j", "", &[admitted_with("j1", 1.0, "2000-01-01T00:00:00.000Z"), NodeState::new("n1", "failed", Some("failed")).record()]).unwrap();
        assert_eq!(db.jobs_past_deadline("2000-01-01T00:00:00.001Z").unwrap(), vec!["j".to_string()]);
        assert_eq!(db.jobs_with_failed_nodes().unwrap(), vec!["j".to_string()]);
        let deadline = Abandoned { reason: "deadline".into(), question: None, spent: None }.record();
        let failed = Failed { node: "n1".into(), class: Some("policy".into()), reason: "denied".into(), text: None }.record();
        assert!(db.stop_if_open("j", deadline).unwrap());
        assert!(!db.stop_if_open("j", failed).unwrap());
        assert_eq!(db.job("j").unwrap().unwrap().outcome.as_deref(), Some("abandoned"));
        assert!(db.jobs_past_deadline("2999-01-01T00:00:00.000Z").unwrap().is_empty());
        // A restart finds the budget and the deadline as the log has them.
        db.rebuild_state().unwrap();
        assert_eq!(db.job("j").unwrap().unwrap().outcome.as_deref(), Some("abandoned"));
    }

    /// A job that has ended — abandoned, failed or discharged — with a question still open is one
    /// the stopper closes it for, and one with none is not (issue #146).
    #[test]
    fn a_job_ended_with_a_question_open_is_one_to_stop() {
        let (_d, db) = db();
        let question = |q: &str| Question {
            question: q.into(), node: "n1".into(), addressed_to: "person".into(), raised_by: "underspecified".into(),
            needed: "a repository".into(), why: String::new(), options: vec![], waiting: vec!["n1".into()],
            route: vec!["person".into()], deadline: None, on_expiry: None, default: None, attempt: None, from: None,
            names: None, labels: None, text: None,
        }.record();
        let ends = [
            Abandoned { reason: "deadline".into(), question: None, spent: None }.record(),
            Failed { node: "n2".into(), class: Some("policy".into()), reason: "denied".into(), text: None }.record(),
            Discharged { result: "r".into() }.record(),
        ];
        for (k, end) in ends.into_iter().enumerate() {
            let job = format!("j{k}");
            db.append(&job, "", &[admitted(&job), NodeState::new("n1", "blocked", None).record(), question("q")]).unwrap();
            assert!(!db.jobs_to_stop().unwrap().contains(&job), "{job} has not ended");
            db.append(&job, "", &[end]).unwrap();
            assert!(db.jobs_to_stop().unwrap().contains(&job), "{job}");
            db.append(&job, "", &[Closed { question: "q".into(), reason: "x".into(), reapplied: None, by: None }.record()]).unwrap();
            // A job abandoned or failed is still one to stop while its node is not ended (FS-435,
            // fixes-8); a discharged one leaves its nodes as they are.
            let discharged = k == 2;
            assert_eq!(db.jobs_to_stop().unwrap().contains(&job), !discharged, "{job}: its question is closed");
            db.append(&job, "", &[NodeState::new("n1", "cancelled", Some("cancelled")).record()]).unwrap();
            assert!(!db.jobs_to_stop().unwrap().contains(&job), "{job}: its node is cancelled");
        }
    }

    /// A job abandoned or failed with a node admitted and waiting, or blocked, is one the stopper
    /// cancels them for, as a cancellation would (FS-435, fixes-8).
    #[test]
    fn a_job_abandoned_or_failed_with_a_node_not_ended_is_one_to_stop() {
        let (_d, db) = db();
        let ends = [
            Abandoned { reason: "deadline".into(), question: None, spent: None }.record(),
            Failed { node: "n2".into(), class: Some("policy".into()), reason: "denied".into(), text: None }.record(),
        ];
        for (k, end) in ends.into_iter().enumerate() {
            for state in ["admitted", "blocked", "running"] {
                let job = format!("j{k}-{state}");
                db.append(&job, "", &[admitted(&job), NodeState::new("n1", state, None).record()]).unwrap();
                assert!(!db.jobs_to_stop().unwrap().contains(&job), "{job} has not ended");
                db.append(&job, "", &[end.clone()]).unwrap();
                assert!(db.jobs_to_stop().unwrap().contains(&job), "{job}");
                db.append(&job, "", &[NodeState::new("n1", "cancelled", Some("cancelled")).record()]).unwrap();
                assert!(!db.jobs_to_stop().unwrap().contains(&job), "{job}: its node is cancelled");
            }
        }
    }

    /// One call's life, chosen at random: an intent, then a settlement or a closing or nothing.
    fn life() -> impl Strategy<Value = Vec<(u8, u8)>> {
        prop::collection::vec((0u8..4, 0u8..3), 1..20)
    }

    proptest! {
        /// A project's spend in a period is the sum of what the jobs charged to it settled, never
        /// another project's or another period's; a job is stopped for the project's cap only by a
        /// settlement after which the period's spend has reached it; and a state rebuilt from the
        /// log, or a database opened again, says the same (FS-301).
        #[test]
        fn a_projects_spend_is_its_periods_settlements(steps in prop::collection::vec((0usize..4, 0i64..2, 0u8..2, 1u32..60), 1..14)) {
            let dir = in_memory();
            let path = dir.path().join("drome.db");
            let db = Db::open(&path).unwrap();
            let project = json!({"kind": "Project", "spec": {"members": [], "budget": {"perPeriodUsd": 1.0, "periodSeconds": 3600}}});
            db.register_in(PROJECTLESS, "Project", "pa", Some(1), &project, "owner").unwrap();
            // Four jobs: two of `pa` in period 0, one of `pa` in period 1, one of `pb` in period 0.
            let jobs = [("j0", "pa", 0), ("j1", "pa", 0), ("j2", "pa", 1), ("j3", "pb", 0)];
            for (job, p, period) in jobs {
                db.append(job, "", &[admitted_in(job, p, period)]).unwrap();
            }
            let mut spent = std::collections::BTreeMap::<(&str, i64), f64>::new();
            let mut stopped = std::collections::BTreeSet::new();
            for (i, (j, _, _, cents)) in steps.iter().enumerate() {
                let (job, p, period) = jobs[*j];
                let usd = f64::from(*cents) / 100.0;
                // A stopped job settles what was out; nothing new is appended to it.
                db.append(job, "", &[costing(&format!("c{i}"), usd)]).unwrap();
                let total = spent.entry((p, period)).or_insert(0.0);
                if !stopped.contains(job) {
                    *total += usd;
                    if p == "pa" && *total + 1e-9 >= 1.0 {
                        stopped.insert(job);
                    }
                } else {
                    *total += usd;
                }
            }
            for ((p, period), usd) in &spent {
                prop_assert!((db.project_period(p, *period).unwrap().0 - usd).abs() < 1e-6);
            }
            for (job, _, _) in jobs {
                let abandoned = db.records_of(job, Abandoned::KIND).unwrap();
                prop_assert_eq!(abandoned.len(), usize::from(stopped.contains(job)), "{}", job);
                if let Some(a) = abandoned.first() {
                    prop_assert_eq!(&a.2["budget"], &json!("project"));
                }
            }
            let before = db.dump_state().unwrap();
            db.rebuild_state().unwrap();
            prop_assert_eq!(&before, &db.dump_state().unwrap());
            drop(db);
            let db = Db::open(&path).unwrap();
            prop_assert_eq!(before, db.dump_state().unwrap());
        }
    }

    proptest! {
        /// A job's outcome is the first of `discharged` and `abandoned` its log holds, whatever
        /// decisions came between, and a state rebuilt from the log alone says the same (5.3).
        #[test]
        fn a_jobs_outcome_is_the_first_end_its_log_holds(steps in prop::collection::vec(0u8..3, 0..8)) {
            let (_d, db) = db_in_memory();
            db.append("j", "", &[admitted("j1"), NodeState::new("n1", "success", Some("success")).record()]).unwrap();
            let result = canon::sha256(b"r");
            let mut expected = None;
            for (i, what) in steps.iter().enumerate() {
                let rec = match what {
                    0 => decision(&canon::sha256(format!("r{i}").as_bytes())),
                    1 => Discharged { result: result.clone() }.record(),
                    _ => Abandoned { reason: "acceptance-unanswered".into(), question: Some(format!("q{i}")), spent: None }.record(),
                };
                if expected.is_none() && *what != 0 {
                    expected = Some(if *what == 1 { "discharged" } else { "abandoned" });
                }
                db.append("j", "", &[rec]).unwrap();
            }
            let outcome = |db: &Db| db.job("j").unwrap().unwrap().outcome;
            let before = outcome(&db);
            prop_assert_eq!(before.as_deref(), expected);
            db.rebuild_state().unwrap();
            let after = outcome(&db);
            prop_assert_eq!(after.as_deref(), expected);
            prop_assert_eq!(db.unfinished_jobs().unwrap().is_empty(), expected.is_some());
        }
    }

    proptest! {
        /// State rebuilt from the log alone equals state applied as records were appended.
        #[test]
        fn state_is_recomputed_from_the_log(steps in life()) {
            let (_d, db) = db_in_memory();
            db.append("j", "", &[admitted("j1"), AttemptStarted {
                attempt: "a1".into(), node: "n1".into(), replaces: None, identity: identity(),
                model: None, isolation: "partial".into(), budget: None, recovery: None, branch: None, round: None, resolves: None, role: None, resources: None }.record()]).unwrap();
            for (i, (what, ended)) in steps.iter().enumerate() {
                let call = format!("c{i}");
                let mut recs = vec![intent(&call)];
                match ended {
                    0 => recs.push(Settlement::of(&call, canon::sha256(&[*what])).record()),
                    1 => recs.push(Closing::of(&call, "interrupted", "r").record()),
                    _ => {}
                }
                if *what == 3 {
                    recs.push(NodeState::new("n1", "running", None).record());
                }
                db.append("j", "", &recs).unwrap();
            }
            let before = db.dump_state().unwrap();
            db.rebuild_state().unwrap();
            prop_assert_eq!(before, db.dump_state().unwrap());
            prop_assert_eq!(chain_break("j", &db.records("j", 0).unwrap()), None);
        }

        /// The same, for the calls area 1.2 adds: refused, proposed, waiting for an approval,
        /// then denied or allowed and made; and for an approval that expired (4.3), its deadline and
        /// its closing without an answer.
        #[test]
        fn calls_not_made_are_recomputed_from_the_log(steps in prop::collection::vec(0u8..6, 1..16)) {
            let (_d, db) = db_in_memory();
            db.append("j", "", &[admitted("j1"), AttemptStarted {
                attempt: "a1".into(), node: "n1".into(), replaces: None, identity: identity(),
                model: None, isolation: "full".into(), budget: None, recovery: None, branch: None, round: None, resolves: None, role: None, resources: None }.record()]).unwrap();
            let tool = || Target { kind: "tool".into(), name: "t".into(), version: Some(1), call: None };
            let from = |i: usize| Some(FromResponse { response: "a1-c0".into(), index: i as u64 });
            for (i, what) in steps.iter().enumerate() {
                let call = format!("a1-c{}", i + 1);
                let args = canon::sha256(call.as_bytes());
                let mut recs = Vec::new();
                match what {
                    0 => recs.push(Closing { target: Some(tool()), from: from(i), attempt: Some("a1".into()),
                        arguments: Some(args.clone()), ..Closing::of(&call, "refused", "not granted") }.record()),
                    1 => recs.push(Proposed { attempt: "a1".into(), call: call.clone(), tool: "t".into(),
                        arguments: args.clone(), from: from(i) }.record()),
                    _ => {
                        recs.push(Question {
                            question: format!("{call}-q"), node: "n1".into(), addressed_to: "person".into(),
                            raised_by: "approval".into(), needed: String::new(), why: String::new(),
                            options: vec![], waiting: vec!["n1".into()], route: vec![],
                            deadline: (*what == 5).then(|| "2026-09-29T00:00:00.000Z".to_string()),
                            on_expiry: None, default: None, attempt: Some("a1".into()), from: from(i),
                            names: Some(Names::of(&call, Some("t".into()), Some(args.clone()))),
                            labels: None,
                            text: None,
                        }.record());
                        if *what == 5 {
                            recs.push(Expired { question: format!("{call}-q"), action: "deny".into(), erasure: None }.record());
                        } else if *what >= 3 {
                            let allow = *what == 4;
                            recs.push(Answer { question: format!("{call}-q"), answer: json!(if allow { "allow" } else { "deny" }),
                                by: AnsweredBy { kind: "person".into(), identity: "u".into() },
                                text: None, surface: None,
                                digest: Some(args.clone()), note: None }.record());
                            if allow {
                                let mut i = intent(&call);
                                if let Some(r) = i.body.get_mut("arguments") { *r = json!(args); }
                                recs.push(i);
                                recs.push(Settlement::of(&call, args.clone()).record());
                            } else {
                                recs.push(Closing::of(&call, "denied", "deny").record());
                            }
                        }
                    }
                }
                db.append("j", "", &recs).unwrap();
            }
            let before = db.dump_state().unwrap();
            db.rebuild_state().unwrap();
            prop_assert_eq!(before, db.dump_state().unwrap());
        }
    }

    /// The clock seam's advances are stored, so the durable clock never goes back when drome
    /// restarts over the same database (ARCHITECTURE.md, "The clock across a restart").
    #[cfg(feature = "test-seams")]
    #[test]
    fn the_clocks_advances_outlast_a_restart() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("d.db");
        let db = Db::open(&path).unwrap();
        db.advance_clock(3).unwrap();
        db.advance_clock(4).unwrap();
        drop(db);
        let db = Db::open(&path).unwrap();
        let stored: i64 = db.read(|c| c.query_row("SELECT SUM(ms) FROM clock_advance", [], |r| r.get(0))).unwrap();
        assert_eq!(stored, 7);
        assert!(ADVANCED_MS.load(std::sync::atomic::Ordering::SeqCst) >= 7);
        // Insert-only, as history is.
        assert!(db.read(|c| c.execute("DELETE FROM clock_advance", [])).is_err());
    }

    /// Moved back, as a host's clock steps back, the durable clock holds at the latest time it
    /// gave until it passes it again (FS-562).
    #[cfg(feature = "test-seams")]
    #[test]
    fn the_clock_never_goes_back() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let before = clock();
        db.advance_clock(-40).unwrap();
        let mut last = before;
        for _ in 0..20 {
            let t = clock();
            assert!(t >= last, "the clock went back");
            last = t;
        }
        db.advance_clock(40).unwrap();
        assert!(clock() >= before);
    }

    /// At its start the durable clock begins no earlier than the last `at` drome recorded, though
    /// the host's clock now reads earlier (FS-562).
    #[test]
    fn the_clock_starts_after_the_last_record() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("d.db");
        let later = std::time::SystemTime::now() + std::time::Duration::from_secs(2);
        {
            let db = Db::open(&path).unwrap();
            db.writer
                .lock()
                .unwrap()
                .execute(
                    "INSERT INTO log (job_id, seq, kind, at, claim, body, prev, hash) VALUES ('j', 1, 'k', ?1, '', '{}', '', '')",
                    params![at(later)],
                )
                .unwrap();
        }
        let _db = Db::open(&path).unwrap();
        assert!(at(clock()) >= at(later));
    }
}

#[cfg(all(test, feature = "test-seams"))]
mod acceptance_hold_tests {
    use super::*;

    #[test]
    fn a_hold_is_by_manifest_name_and_survives_a_restart_until_released() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("drome.db");
        let db = Db::open(&path).unwrap();
        // Armed before any job of the name exists, as crash_point is.
        assert!(!db.acceptance_held("j1").unwrap());
        db.hold_acceptance("j1").unwrap();
        db.hold_acceptance("j1").unwrap();
        assert!(db.acceptance_held("j1").unwrap() && !db.acceptance_held("j2").unwrap());
        // A restart over the same state keeps it.
        drop(db);
        let db = Db::open(&path).unwrap();
        assert!(db.acceptance_held("j1").unwrap());
        // A release removes it, once.
        assert!(db.release_acceptance("j1").unwrap());
        assert!(!db.release_acceptance("j1").unwrap());
        drop(db);
        assert!(!Db::open(&path).unwrap().acceptance_held("j1").unwrap());
    }
}

#[cfg(test)]
mod acceptance_hold_release_build_tests {
    use super::*;

    #[test]
    fn nothing_is_held_unless_a_test_build_held_it() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        assert!(!db.acceptance_held("j1").unwrap());
        assert!(db.jobs_named("j1").unwrap().is_empty());
    }
}

#[cfg(test)]
mod policy_version_tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn a_policys_versions_carry_their_author_and_the_digest_of_their_spec() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("drome.db")).unwrap();
        let p = |limit: u64| json!({"kind": "Policy", "metadata": {"name": "p", "version": 1}, "spec": {"loopThreshold": limit}});
        assert!(db.versions_of("Policy", "p").unwrap().is_empty());
        db.register_by("Policy", "p", 1, &p(10), "owner").unwrap();
        db.register_by("Policy", "p", 2, &p(20), "owner").unwrap();
        let got = db.versions_of("Policy", "p").unwrap();
        assert_eq!(got.iter().map(|v| (v.0, v.1.as_str())).collect::<Vec<_>>(), vec![(1, "owner"), (2, "owner")]);
        assert_ne!(got[0].3, got[1].3);
        assert!(got[0].3.starts_with("sha256:"));
        // The digest is of the spec alone: the same spec registered again has the same digest.
        db.register_by("Policy", "p", 3, &p(10), "owner").unwrap();
        assert_eq!(db.versions_of("Policy", "p").unwrap()[2].3, got[0].3);
    }
}

/// A version of a Model or a Skill a job registered (7.2).
#[derive(Clone, Debug, PartialEq)]
pub struct RegistrationRow {
    pub project: String,
    pub kind: String,
    pub name: String,
    pub version: u64,
    pub job: String,
    pub node: String,
    pub call: String,
    pub digest: String,
    pub receipt: String,
    pub comparison: Option<i64>,
    /// `{"answer", "by"}`: the owner's.
    pub answer: Value,
    pub at: String,
}

impl RegistrationRow {
    /// As `object()` and `registrations()` show it.
    pub fn to_json(&self) -> Value {
        json!({
            "kind": self.kind, "name": self.name, "version": self.version, "project": self.project,
            "job": self.job, "node": self.node, "call": self.call, "digest": self.digest, "receipt": self.receipt,
            "comparison": self.comparison, "answer": self.answer, "at": self.at,
        })
    }
}

/// One version of a Dataset's series (7.1): the items it added, by number, and what made it,
/// `{"import": <caller>}` or `{"append": {job, node, attempt, call}}`.
#[derive(Clone, Debug, PartialEq)]
pub struct SeriesRow {
    pub version: u64,
    pub added: Vec<u64>,
    pub by: Value,
    pub at: String,
}

/// One item of a Dataset (7.1): its number, its digest, the version that added it and what made
/// that version, and the item it supersedes, if it is a correction.
#[derive(Clone, Debug, PartialEq)]
pub struct ItemRow {
    pub item: u64,
    pub digest: String,
    pub version: u64,
    pub supersedes: Option<u64>,
    pub by: Value,
    /// Its path (5.21), none for an item imported without one.
    pub path: Option<String>,
    /// The generation of the Dataset it is an item of (5.22).
    pub generation: u64,
}

/// An item's row, as `dataset_item_in` and `dataset_rows_at` select it.
fn item_row(r: &rusqlite::Row) -> rusqlite::Result<ItemRow> {
    Ok(ItemRow {
        item: r.get::<_, i64>(0)? as u64,
        digest: r.get(1)?,
        version: r.get::<_, i64>(2)? as u64,
        supersedes: r.get::<_, Option<i64>>(3)?.map(|s| s as u64),
        by: serde_json::from_str(&r.get::<_, String>(4)?).unwrap_or(Value::Null),
        path: r.get(5)?,
        generation: r.get::<_, i64>(6)? as u64,
    })
}

/// What one import added (5.21): the version it made, if any, each item it added as
/// `{"item", "path", "digest", "supersedes"}`, and each path it found present.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Imported {
    pub version: Option<u64>,
    pub items: Vec<Value>,
    pub present: Vec<String>,
}

/// A deletion's record, `{"dataset", "generation", "at", "by", "items", "erased", "kept"}`, from a
/// row selecting those six after the name.
/// The project that declared a Dataset named `name` first, if any did (FS-965).
fn first_dataset_project(conn: &Connection, name: &str) -> rusqlite::Result<Option<String>> {
    conn.query_row("SELECT project FROM object_version WHERE kind = 'Dataset' AND name = ?1 ORDER BY at, rowid LIMIT 1", params![name], |r| r.get(0))
        .optional()
}

/// `Db::dataset_key`, on a connection.
fn dataset_key_on(conn: &Connection, project: &str, name: &str) -> rusqlite::Result<String> {
    let arrived: Option<String> = conn
        .query_row(
            "SELECT held FROM object_move WHERE kind = 'Dataset' AND name = ?1 AND to_project = ?2 AND held IS NOT NULL ORDER BY rowid DESC LIMIT 1",
            params![name, project],
            |r| r.get(0),
        )
        .optional()?;
    if let Some(key) = arrived {
        return Ok(key);
    }
    let left: i64 = conn.query_row("SELECT COUNT(*) FROM object_move WHERE kind = 'Dataset' AND name = ?1 AND project = ?2", params![name, project], |r| r.get(0))?;
    if left > 0 {
        return Ok(format!("{project}~{left}/{name}"));
    }
    Ok(match first_dataset_project(conn, name)? {
        Some(first) if first != project => format!("{project}/{name}"),
        _ => name.to_string(),
    })
}

/// The project whose Dataset a key stores now, and the Dataset's name: the project it was moved
/// into, if it was moved; else the project its key names, or the first that declared the name.
fn dataset_owner(conn: &Connection, key: &str) -> rusqlite::Result<(Option<String>, String)> {
    let moved: Option<(String, String)> = conn
        .query_row("SELECT to_project, name FROM object_move WHERE kind = 'Dataset' AND held = ?1 ORDER BY rowid DESC LIMIT 1", params![key], |r| Ok((r.get(0)?, r.get(1)?)))
        .optional()?;
    Ok(match moved {
        Some((project, name)) => (Some(project), name),
        None => match key.split_once('/') {
            Some((p, n)) => (Some(p.split('~').next().unwrap_or(p).to_string()), n.to_string()),
            None => (first_dataset_project(conn, key)?, key.to_string()),
        },
    })
}

/// The Dataset's name a key stores, without its project.
pub fn dataset_key_name(key: &str) -> &str {
    key.rsplit_once('/').map(|(_, n)| n).unwrap_or(key)
}

/// The highest version the Dataset a key stores has been declared at, in its own project: 0 when
/// it was never declared.
fn dataset_declared(conn: &Connection, key: &str) -> rusqlite::Result<i64> {
    let (project, name) = dataset_owner(conn, key)?;
    conn.query_row(
        "SELECT COALESCE(MAX(version), 0) FROM object_version WHERE kind = 'Dataset' AND name = ?1 AND (?2 IS NULL OR project = ?2)",
        params![name, project],
        |r| r.get(0),
    )
}

fn deletion_json(dataset: &str, r: &rusqlite::Row) -> rusqlite::Result<Value> {
    Ok(json!({
        "dataset": dataset_key_name(dataset), "generation": r.get::<_, i64>(0)?, "at": r.get::<_, String>(1)?, "by": r.get::<_, String>(2)?,
        "items": r.get::<_, i64>(3)?, "erased": r.get::<_, i64>(4)?, "kept": r.get::<_, i64>(5)?,
    }))
}

/// The next version of a Dataset's series, within `tx`.
fn next_version(tx: &Transaction, dataset: &str) -> rusqlite::Result<u64> {
    tx.query_row(&format!("SELECT COALESCE(MAX(version), 0) + 1 FROM dataset_series WHERE dataset = ?1 AND generation = {GENERATION}"), params![dataset], |r| r.get::<_, i64>(0))
        .map(|v| v as u64)
}

/// Adds the next item of a Dataset, within `tx`, and returns its number.
#[allow(clippy::too_many_arguments)]
fn add_item(tx: &Transaction, dataset: &str, digest: &str, declared: u64, by: &str, at: &str, version: u64, supersedes: Option<u64>, path: Option<&str>) -> rusqlite::Result<u64> {
    let n: i64 = tx.query_row(&format!("SELECT COALESCE(MAX(n), 0) + 1 FROM dataset_item WHERE dataset = ?1 AND generation = {GENERATION}"), params![dataset], |r| r.get(0))?;
    tx.execute(
        &format!(
            "INSERT INTO dataset_item (dataset, generation, n, digest, dataset_version, by, at, series, supersedes, path) \n             VALUES (?1, {GENERATION}, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9)"
        ),
        params![dataset, n, digest, declared as i64, by, at, version as i64, supersedes.map(|s| s as i64), path],
    )?;
    // Bytes retention dropped, added again, are in the store again.
    tx.execute("DELETE FROM dropped WHERE digest = ?1", params![digest])?;
    Ok(n as u64)
}

/// The version the append `call` made of the Dataset, and its items, if it made one.
fn appended_in(tx: &Transaction, dataset: &str, call: &str) -> rusqlite::Result<Option<(u64, Vec<u64>)>> {
    let Some(version) = tx
        .query_row(&format!("SELECT version FROM dataset_series WHERE dataset = ?1 AND generation = {GENERATION} AND call = ?2"), params![dataset, call], |r| r.get::<_, i64>(0))
        .optional()?
    else {
        return Ok(None);
    };
    let mut stmt = tx.prepare_cached(&format!("SELECT n FROM dataset_item WHERE dataset = ?1 AND generation = {GENERATION} AND series = ?2 ORDER BY n"))?;
    let items = stmt.query_map(params![dataset, version], |r| r.get::<_, i64>(0).map(|n| n as u64))?.collect::<rusqlite::Result<_>>()?;
    Ok(Some((version as u64, items)))
}

/// One version of an import, as `import` holds it (6.2): what crossed into `project` under `name`,
/// its digest and labels, and the act of the exporting project that made it, `record`.
#[derive(Clone, Debug, PartialEq)]
pub struct ImportRow {
    pub project: String,
    pub name: String,
    pub version: u64,
    pub digest: String,
    /// The exported artifact's labels, as JSON.
    pub labels: String,
    pub from_project: String,
    pub from_job: String,
    pub from_node: String,
    pub record: String,
    pub at: String,
}

/// The owner's approval of a version of an outside tool or model for one project (6.2).
#[derive(Clone, Debug, PartialEq)]
pub struct OutsideApproval {
    pub kind: String,
    pub name: String,
    pub version: u64,
    pub project: String,
    pub digest: String,
    pub by: String,
    pub at: String,
}

/// An approval that was withdrawn, or whose object was deleted (5.30, FS-854).
#[derive(Clone, Debug, PartialEq)]
pub struct EndedApproval {
    pub approval: OutsideApproval,
    pub ended_at: String,
    pub ended_by: String,
    /// `withdrawn` or `deleted`.
    pub why: String,
}

/// A job as `views` lists it (5.28).
#[derive(Clone, Debug, PartialEq)]
pub struct ListedJob {
    pub id: String,
    pub name: String,
    pub version: u64,
    pub state: String,
    pub outcome: Option<String>,
    pub suspended: bool,
    pub admitted: String,
    /// `{"name", "version", "firing", "period"}`, as its admission records the firing.
    pub schedule: Option<Value>,
}

/// Ends, within `tx`, each approval that stands of the outside object `name` of `kind`: of
/// `version` when given, for `project` when given, else every one. Each is moved to the ended
/// approvals with `by`, `ended_at` and `why`. Those it ended.
#[allow(clippy::too_many_arguments)]
fn end_outside_on(
    tx: &rusqlite::Transaction,
    kind: &str,
    name: &str,
    version: Option<u64>,
    project: Option<&str>,
    by: &str,
    why: &str,
    ended_at: &str,
) -> rusqlite::Result<Vec<EndedApproval>> {
    let version = version.map(|v| v as i64);
    let found: Vec<OutsideApproval> = {
        let mut stmt = tx.prepare(
            "SELECT kind, name, version, project, digest, by, at FROM outside_approval \
             WHERE kind = ?1 AND name = ?2 AND (?3 IS NULL OR version = ?3) AND (?4 IS NULL OR project = ?4) ORDER BY at, version, project",
        )?;
        let rows = stmt.query_map(params![kind, name, version, project], outside_row)?;
        rows.collect::<rusqlite::Result<_>>()?
    };
    let mut out = Vec::new();
    for a in found {
        tx.execute(
            "INSERT INTO approval_ended (kind, name, version, project, digest, by, at, ended_at, ended_by, why) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10)",
            params![a.kind, a.name, a.version as i64, a.project, a.digest, a.by, a.at, ended_at, by, why],
        )?;
        tx.execute(
            "DELETE FROM outside_approval WHERE kind = ?1 AND name = ?2 AND version = ?3 AND project = ?4",
            params![a.kind, a.name, a.version as i64, a.project],
        )?;
        out.push(EndedApproval { approval: a, ended_at: ended_at.into(), ended_by: by.into(), why: why.into() });
    }
    Ok(out)
}

fn outside_row(r: &rusqlite::Row) -> rusqlite::Result<OutsideApproval> {
    Ok(OutsideApproval { kind: r.get(0)?, name: r.get(1)?, version: r.get::<_, i64>(2)? as u64, project: r.get(3)?, digest: r.get(4)?, by: r.get(5)?, at: r.get(6)? })
}

/// Moves the write-ahead log into the database file and empties it, so that no page it carried
/// is left on disk. Tried again while a reader holds it back.
fn checkpoint_truncate(conn: &Connection) -> rusqlite::Result<()> {
    for _ in 0..50 {
        let (busy, _log, _moved): (i64, i64, i64) = conn.query_row("PRAGMA wal_checkpoint(TRUNCATE)", [], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?;
        if busy == 0 {
            return Ok(());
        }
        std::thread::sleep(std::time::Duration::from_millis(20));
    }
    Ok(())
}

/// One firing of a schedule, as `schedule_firing` holds it (5.8).
#[derive(Clone, Debug, PartialEq)]
pub struct FiringRow {
    pub schedule: String,
    /// 0 for a firing not yet numbered: it takes the schedule's next.
    pub firing: i64,
    pub version: u64,
    pub due: String,
    /// `ran`, `skipped`, `missed`, or `queued` while an overlap holds it back.
    pub outcome: String,
    pub job: Option<String>,
    pub reason: Option<String>,
    pub detail: Option<Value>,
    pub period_index: i64,
    pub period_start: String,
    pub period_end: String,
    pub at: String,
}

const FIRING_COLUMNS: &str = "schedule, firing, version, due, outcome, job, reason, detail, period_index, period_start, period_end, at";

fn firing_from(r: &rusqlite::Row) -> rusqlite::Result<FiringRow> {
    Ok(FiringRow {
        schedule: r.get(0)?,
        firing: r.get(1)?,
        version: r.get::<_, i64>(2)? as u64,
        due: r.get(3)?,
        outcome: r.get(4)?,
        job: r.get(5)?,
        reason: r.get(6)?,
        detail: r.get::<_, Option<String>>(7)?.and_then(|d| serde_json::from_str(&d).ok()),
        period_index: r.get(8)?,
        period_start: r.get(9)?,
        period_end: r.get(10)?,
        at: r.get(11)?,
    })
}

/// Schedules, their firings and what people decided of them (5.8).
impl Db {
    pub fn schedule_names(&self) -> rusqlite::Result<Vec<String>> {
        self.ids("SELECT DISTINCT name FROM object_version WHERE kind = 'Schedule' ORDER BY name", None)
    }

    /// `(state, processed_until)`: `active` and none for a schedule nothing was decided of.
    pub fn schedule_state(&self, name: &str) -> rusqlite::Result<(String, Option<String>)> {
        let conn = self.reader.lock().unwrap();
        let row = conn
            .query_row("SELECT state, processed_until FROM schedule_state WHERE name = ?1", params![name], |r| Ok((r.get(0)?, r.get(1)?)))
            .optional()?;
        Ok(row.unwrap_or(("active".into(), None)))
    }

    pub fn set_schedule_state(&self, name: &str, state: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT INTO schedule_state (name, state) VALUES (?1, ?2) ON CONFLICT (name) DO UPDATE SET state = ?2",
            params![name, state],
        )?;
        Ok(())
    }

    /// Records that every due time up to `until` has been decided.
    pub fn set_processed(&self, name: &str, until: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT INTO schedule_state (name, processed_until) VALUES (?1, ?2) ON CONFLICT (name) DO UPDATE SET processed_until = ?2",
            params![name, until],
        )?;
        Ok(())
    }

    /// Records what crossed into `project` under `name`, as the next version of that name, unless the
    /// act `record` names has already made one: an export made again by its key is the same import.
    /// Returns the version it is.
    pub fn record_import(&self, i: &ImportRow) -> rusqlite::Result<u64> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let made: Option<i64> = tx.query_row("SELECT version FROM import WHERE record = ?1", params![i.record], |r| r.get(0)).optional()?;
        let version = match made {
            Some(v) => v,
            None => {
                let v: i64 = tx.query_row(
                    "SELECT COALESCE(MAX(version), 0) + 1 FROM import WHERE project = ?1 AND name = ?2",
                    params![i.project, i.name],
                    |r| r.get(0),
                )?;
                tx.execute(
                    "INSERT INTO import (project, name, version, digest, labels, from_project, from_job, from_node, record, at) \
                     VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10)",
                    params![i.project, i.name, v, i.digest, i.labels, i.from_project, i.from_job, i.from_node, i.record, now()],
                )?;
                v
            }
        };
        tx.commit()?;
        Ok(version as u64)
    }

    /// The imports of `project`, every version, by name then version; of one name if `name` says.
    pub fn imports(&self, project: &str, name: Option<&str>) -> rusqlite::Result<Vec<ImportRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(
            "SELECT project, name, version, digest, labels, from_project, from_job, from_node, record, at FROM import \
             WHERE project = ?1 AND (?2 IS NULL OR name = ?2) ORDER BY name, version",
        )?;
        let rows = stmt.query_map(params![project, name], |r| {
            Ok(ImportRow {
                project: r.get(0)?,
                name: r.get(1)?,
                version: r.get::<_, i64>(2)? as u64,
                digest: r.get(3)?,
                labels: r.get(4)?,
                from_project: r.get(5)?,
                from_job: r.get(6)?,
                from_node: r.get(7)?,
                record: r.get(8)?,
                at: r.get(9)?,
            })
        })?;
        rows.collect()
    }

    /// The import a node of a job made, if it made one: a node exports at most once (6.2).
    pub fn import_of_node(&self, job: &str, node: &str) -> rusqlite::Result<Option<(String, String, u64, String, String)>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT project, name, version, digest, record FROM import WHERE from_job = ?1 AND from_node = ?2 ORDER BY at LIMIT 1",
            params![job, node],
            |r| Ok((r.get(0)?, r.get(1)?, r.get::<_, i64>(2)? as u64, r.get(3)?, r.get(4)?)),
        )
        .optional()
    }

    /// The import the act `record` made, if it made one.
    pub fn import_by_record(&self, record: &str) -> rusqlite::Result<Option<(String, String, u64)>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT project, name, version FROM import WHERE record = ?1", params![record], |r| {
            Ok((r.get(0)?, r.get(1)?, r.get::<_, i64>(2)? as u64))
        })
        .optional()
    }

    /// The projects whose jobs' records reference `digest`: those that hold it.
    pub fn projects_holding(&self, digest: &str) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(
            "SELECT DISTINCT j.project FROM artifact a JOIN job j ON j.job_id = a.job_id WHERE a.digest = ?1 ORDER BY j.project",
        )?;
        let rows = stmt.query_map(params![digest], |r| r.get(0))?;
        rows.collect()
    }

    /// Records the owner's approval of an outside object's version for a project, bound to the
    /// digest of that version (FS-308). One already recorded is kept as it was.
    pub fn approve_outside(&self, a: &OutsideApproval) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT OR IGNORE INTO outside_approval (kind, name, version, project, digest, by, at) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7)",
            params![a.kind, a.name, a.version as i64, a.project, a.digest, a.by, now()],
        )?;
        Ok(())
    }

    /// Every approval of an outside object, oldest first.
    pub fn outside_approvals(&self) -> rusqlite::Result<Vec<OutsideApproval>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT kind, name, version, project, digest, by, at FROM outside_approval ORDER BY at, kind, name, version, project")?;
        let rows = stmt.query_map([], |r| {
            Ok(OutsideApproval {
                kind: r.get(0)?,
                name: r.get(1)?,
                version: r.get::<_, i64>(2)? as u64,
                project: r.get(3)?,
                digest: r.get(4)?,
                by: r.get(5)?,
                at: r.get(6)?,
            })
        })?;
        rows.collect()
    }

    /// The digest an approval of that version for `project` is bound to, if the owner gave one.
    pub fn outside_approval(&self, kind: &str, name: &str, version: u64, project: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT digest FROM outside_approval WHERE kind = ?1 AND name = ?2 AND version = ?3 AND project = ?4",
            params![kind, name, version as i64, project],
            |r| r.get(0),
        )
        .optional()
    }

    /// Records the deletion of the object `name` of `kind` in `project`, by `by`, at its highest
    /// version (5.29, FS-845): that version and the time. A Dataset's is `delete_dataset`.
    pub fn delete_object(&self, project: &str, kind: &str, name: &str, by: &str) -> rusqlite::Result<(u64, String)> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let declared: i64 = tx.query_row(
            "SELECT COALESCE(MAX(version), 0) FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3",
            params![project, kind, name],
            |r| r.get(0),
        )?;
        let at = now();
        tx.execute(
            "INSERT INTO object_deletion (project, kind, name, declared, at, by) VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
            params![project, kind, name, declared, at, by],
        )?;
        tx.commit()?;
        Ok((declared as u64, at))
    }

    /// When version `version` of the object was deleted, if a delete since took it: the first
    /// deletion that came after it was applied (FS-845, FS-689).
    ///
    /// A version its project moved away is gone from it as a deleted one is (FS-985): every reader
    /// that asks whether a version was deleted is answered the time of its move, and `version_moved`
    /// tells the two apart.
    pub fn version_deleted(&self, project: &str, kind: &str, name: &str, version: u64) -> rusqlite::Result<Option<String>> {
        Ok(self.version_gone(project, kind, name, version)?.map(|g| match g {
            Gone::Deleted { at } | Gone::Moved { at, .. } => at,
        }))
    }

    /// Where version `version` of the object went, and when, if a move since took it out of
    /// `project` (FS-985): the first move that came after it was applied, unless a delete came
    /// before that move.
    pub fn version_moved(&self, project: &str, kind: &str, name: &str, version: u64) -> rusqlite::Result<Option<(String, String)>> {
        Ok(match self.version_gone(project, kind, name, version)? {
            Some(Gone::Moved { to, at }) => Some((to, at)),
            _ => None,
        })
    }

    /// How version `version` of the object left `project`, if it did: by the first delete or the
    /// first move that came after it was applied, whichever came first.
    pub fn version_gone(&self, project: &str, kind: &str, name: &str, version: u64) -> rusqlite::Result<Option<Gone>> {
        let conn = self.reader.lock().unwrap();
        let moved: Option<(i64, String, String, Option<String>)> = conn
            .query_row(
                "SELECT declared, to_project, at, held FROM object_move WHERE project = ?1 AND kind = ?2 AND name = ?3 AND declared >= ?4 ORDER BY declared LIMIT 1",
                params![project, kind, name, version as i64],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)),
            )
            .optional()?;
        let deleted: Option<(i64, String)> = if kind == "Dataset" {
            // Under the key the version was stored with: the one its move kept, for one moved.
            let key = match &moved {
                Some((_, _, _, Some(held))) => held.clone(),
                _ => dataset_key_on(&conn, project, name)?,
            };
            conn.query_row(
                "SELECT declared, at FROM dataset_deletion WHERE dataset = ?1 AND declared >= ?2 ORDER BY generation LIMIT 1",
                params![key, version as i64],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?
        } else {
            conn.query_row(
                "SELECT declared, at FROM object_deletion WHERE project = ?1 AND kind = ?2 AND name = ?3 AND declared >= ?4 ORDER BY declared LIMIT 1",
                params![project, kind, name, version as i64],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?
        };
        Ok(match (deleted, moved) {
            (Some((d, at)), Some((m, _, _, _))) if d < m => Some(Gone::Deleted { at }),
            (_, Some((_, to, at, _))) => Some(Gone::Moved { to, at }),
            (Some((_, at)), None) => Some(Gone::Deleted { at }),
            (None, None) => None,
        })
    }

    /// Moves the object `name` of `kind` out of `project` and into `to`, by `by` (FS-985): every
    /// version it has is recorded in `to` as it was, numbered as before, with the deletions that
    /// took its earlier versions; each approval that stood of it for `project` stands for `to`, and
    /// those of an object of `shared`, for whichever project, end as `moved` at the move's time,
    /// none going to `to` (FS-988); a
    /// Conversation's copies, joins and participant name, and what is known of a Tool's server,
    /// follow it; and the move is recorded at its highest version, with what it holds under a key
    /// of its own. One transaction. Its highest version and the time.
    pub fn move_object(&self, project: &str, kind: &str, name: &str, to: &str, by: &str) -> rusqlite::Result<(u64, String)> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let declared: i64 = tx.query_row(
            "SELECT COALESCE(MAX(version), 0) FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3",
            params![project, kind, name],
            |r| r.get(0),
        )?;
        // A Dataset's items stay under the key they have, which `to` reads from now on.
        let held: Option<String> = if kind == "Dataset" { Some(dataset_key_on(&tx, project, name)?) } else { None };
        tx.execute(
            "INSERT INTO object_version (project, kind, name, version, manifest, at, by) \
             SELECT ?4, kind, name, version, \
                    CASE WHEN json_extract(manifest, '$.metadata.project') IS NULL THEN manifest ELSE json_set(manifest, '$.metadata.project', ?4) END, at, by \
             FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3 ORDER BY version",
            params![project, kind, name, to],
        )?;
        tx.execute(
            "INSERT INTO object_deletion (project, kind, name, declared, at, by) \
             SELECT ?4, kind, name, declared, at, by FROM object_deletion WHERE project = ?1 AND kind = ?2 AND name = ?3",
            params![project, kind, name, to],
        )?;
        let at = now();
        if project == SHARED {
            // An object of `shared` is approved for each project that sends to it, and none of
            // those approvals is one for `to`: each ends with the move, at its time (FS-988).
            end_outside_on(&tx, kind, name, None, None, by, "moved", &at)?;
        } else {
            tx.execute(
                "UPDATE OR REPLACE outside_approval SET project = ?4 WHERE project = ?1 AND kind = ?2 AND name = ?3",
                params![project, kind, name, to],
            )?;
        }
        match kind {
            "Conversation" => {
                for table in ["message_copy", "conversation_join", "agora_erased", "agora_participant"] {
                    tx.execute(&format!("UPDATE {table} SET project = ?3 WHERE project = ?1 AND conversation = ?2"), params![project, name, to])?;
                }
            }
            "Tool" => {
                tx.execute(
                    "INSERT OR IGNORE INTO tool_changed (project, name, version, at, calls) SELECT ?3, name, version, at, calls FROM tool_changed WHERE project = ?1 AND name = ?2",
                    params![project, name, to],
                )?;
            }
            _ => {}
        }
        tx.execute(
            "INSERT INTO object_move (project, kind, name, declared, to_project, at, by, held) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
            params![project, kind, name, declared, to, at, by, held],
        )?;
        tx.commit()?;
        Ok((declared as u64, at))
    }

    /// The highest version a move took out of `project`, and how many moves took the name out of
    /// it: `(0, 0)` for a name never moved away.
    pub fn moves_from(&self, project: &str, kind: &str, name: &str) -> rusqlite::Result<(u64, u64)> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT COALESCE(MAX(declared), 0), COUNT(*) FROM object_move WHERE project = ?1 AND kind = ?2 AND name = ?3",
            params![project, kind, name],
            |r| Ok((r.get::<_, i64>(0)? as u64, r.get::<_, i64>(1)? as u64)),
        )
    }

    /// The project the object `name` of `kind` held in `project` was moved from, if a move brought
    /// it there.
    pub fn moved_from(&self, project: &str, kind: &str, name: &str) -> rusqlite::Result<Option<String>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT project FROM object_move WHERE to_project = ?1 AND kind = ?2 AND name = ?3 ORDER BY rowid DESC LIMIT 1",
            params![project, kind, name],
            |r| r.get(0),
        )
        .optional()
    }

    /// When the object was deleted, if it is: its newest version is one a delete took, and nothing
    /// was applied under its name since.
    pub fn object_deleted(&self, project: &str, kind: &str, name: &str) -> rusqlite::Result<Option<String>> {
        let newest: Option<i64> = {
            let conn = self.reader.lock().unwrap();
            conn.query_row("SELECT MAX(version) FROM object_version WHERE project = ?1 AND kind = ?2 AND name = ?3", params![project, kind, name], |r| r.get(0))?
        };
        match newest {
            Some(v) => self.version_deleted(project, kind, name, v as u64),
            None => Ok(None),
        }
    }

    /// Removes the value of every version of the Secret `name` of `project` from what the database
    /// holds (FS-848): from its rows, from the pages they left free, and from the write-ahead log.
    pub fn erase_secret(&self, project: &str, name: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.pragma_update(None, "secure_delete", "ON")?;
        let done = conn.execute(
            "UPDATE object_version SET manifest = json_remove(manifest, '$.spec.value') WHERE project = ?1 AND kind = 'Secret' AND name = ?2",
            params![project, name],
        );
        conn.pragma_update(None, "secure_delete", "OFF")?;
        done?;
        // A page freed before this, when nothing overwrote what it had held, may still hold a
        // value: the file is written anew, and the log that carried the old pages emptied.
        conn.execute_batch("VACUUM")?;
        checkpoint_truncate(&conn)
    }

    /// Ends each approval that stands of the outside object `name` of `kind`: of `version` when
    /// given, for `project` when given, else every one. Each is moved to the ended approvals with
    /// `by`, now and `why`, `withdrawn` or `deleted` (FS-853, FS-850). Those it ended.
    pub fn end_outside_approvals(&self, kind: &str, name: &str, version: Option<u64>, project: Option<&str>, by: &str, why: &str) -> rusqlite::Result<Vec<EndedApproval>> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let out = end_outside_on(&tx, kind, name, version, project, by, why, &now())?;
        tx.commit()?;
        Ok(out)
    }

    /// Ends each approval that stands of the Schedule `name`, of `version` when given, as
    /// `end_outside_approvals` does; `project` is the Schedule's, which its ended record names.
    pub fn end_schedule_approvals(&self, name: &str, version: Option<u64>, project: &str, by: &str, why: &str) -> rusqlite::Result<Vec<EndedApproval>> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let version = version.map(|v| v as i64);
        let found: Vec<(i64, String, String, String)> = {
            let mut stmt = tx.prepare("SELECT version, digest, by, at FROM schedule_approval WHERE schedule = ?1 AND (?2 IS NULL OR version = ?2) ORDER BY at, version")?;
            let rows = stmt.query_map(params![name, version], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)))?;
            rows.collect::<rusqlite::Result<_>>()?
        };
        let ended_at = now();
        let mut out = Vec::new();
        for (v, digest, approved_by, at) in found {
            tx.execute(
                "INSERT INTO approval_ended (kind, name, version, project, digest, by, at, ended_at, ended_by, why) VALUES ('Schedule', ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9)",
                params![name, v, project, digest, approved_by, at, ended_at, by, why],
            )?;
            tx.execute("DELETE FROM schedule_approval WHERE schedule = ?1 AND version = ?2", params![name, v])?;
            let approval = OutsideApproval { kind: "Schedule".into(), name: name.into(), version: v as u64, project: project.into(), digest, by: approved_by, at };
            out.push(EndedApproval { approval, ended_at: ended_at.clone(), ended_by: by.into(), why: why.into() });
        }
        tx.commit()?;
        Ok(out)
    }

    /// Every approval that has ended, the oldest given first (FS-854).
    pub fn ended_approvals(&self) -> rusqlite::Result<Vec<EndedApproval>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT kind, name, version, project, digest, by, at, ended_at, ended_by, why FROM approval_ended ORDER BY at, ended_at, rowid")?;
        let rows = stmt.query_map([], |r| Ok(EndedApproval { approval: outside_row(r)?, ended_at: r.get(7)?, ended_by: r.get(8)?, why: r.get(9)? }))?;
        rows.collect()
    }

    /// A Schedule applied again under the name of one cancelled and then deleted (FS-851): it is
    /// active, nothing of the cancellation stands, and its due times count from now.
    pub fn reopen_schedule(&self, name: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "UPDATE schedule_state SET state = 'active', cancelled_by = NULL, cancelled_at = NULL, processed_until = ?2 WHERE name = ?1",
            params![name, now()],
        )?;
        Ok(())
    }

    /// The jobs of `project`, the last admitted first, each with what `views` lists of it (5.28,
    /// FS-842): its id, name, version, state, outcome, whether it is suspended, when it was
    /// admitted, and the firing that admitted it, if one did.
    pub fn jobs_listed(&self, project: &str) -> rusqlite::Result<Vec<ListedJob>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(
            "SELECT j.job_id, j.name, j.version, j.state, j.outcome, j.suspended_at, l.at, json_extract(l.body, '$.schedule') \
             FROM job j JOIN log l ON l.job_id = j.job_id AND l.seq = (SELECT MIN(seq) FROM log WHERE job_id = j.job_id) \
             WHERE j.project = ?1 ORDER BY l.at DESC, j.rowid DESC",
        )?;
        let rows = stmt.query_map(params![project], |r| {
            Ok(ListedJob {
                id: r.get(0)?,
                name: r.get(1)?,
                version: r.get::<_, i64>(2)? as u64,
                state: r.get(3)?,
                outcome: r.get(4)?,
                suspended: r.get::<_, Option<String>>(5)?.is_some(),
                admitted: r.get(6)?,
                schedule: r.get::<_, Option<String>>(7)?.and_then(|s| serde_json::from_str(&s).ok()),
            })
        })?;
        rows.collect()
    }

    pub fn approve_schedule(&self, name: &str, version: u64, digest: &str, by: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "INSERT OR IGNORE INTO schedule_approval (schedule, version, digest, by, at) VALUES (?1, ?2, ?3, ?4, ?5)",
            params![name, version as i64, digest, by, now()],
        )?;
        Ok(())
    }

    /// The versions of the schedule a person approved, with the digest each was approved at.
    pub fn schedule_approvals(&self, name: &str) -> rusqlite::Result<Vec<(u64, String)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT version, digest FROM schedule_approval WHERE schedule = ?1 ORDER BY version")?;
        let rows = stmt.query_map(params![name], |r| Ok((r.get::<_, i64>(0)? as u64, r.get(1)?)))?;
        rows.collect()
    }

    /// Records a firing under the next number of its schedule when it has none, and, in the same
    /// transaction, how far the schedule has been processed when `processed` says. Returns its
    /// number.
    pub fn record_firing(&self, f: &FiringRow, processed: Option<&str>) -> rusqlite::Result<i64> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let n = if f.firing > 0 { f.firing } else { next_firing(&tx, &f.schedule)? };
        tx.execute(
            &format!("INSERT INTO schedule_firing ({FIRING_COLUMNS}) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12)"),
            params![
                f.schedule,
                n,
                f.version as i64,
                f.due,
                f.outcome,
                f.job,
                f.reason,
                f.detail.as_ref().map(canon::to_string),
                f.period_index,
                f.period_start,
                f.period_end,
                f.at
            ],
        )?;
        if let Some(until) = processed {
            tx.execute(
                "INSERT INTO schedule_state (name, processed_until) VALUES (?1, ?2) ON CONFLICT (name) DO UPDATE SET processed_until = ?2",
                params![f.schedule, until],
            )?;
        }
        tx.commit()?;
        self.firings.send_modify(|c| *c += 1);
        Ok(n)
    }

    /// Who cancelled the schedule and when, if it is cancelled (5.12).
    pub fn schedule_cancelled(&self, name: &str) -> rusqlite::Result<Option<(String, String)>> {
        let conn = self.reader.lock().unwrap();
        let row: Option<(Option<String>, Option<String>)> = conn
            .query_row("SELECT cancelled_by, cancelled_at FROM schedule_state WHERE name = ?1", params![name], |r| Ok((r.get(0)?, r.get(1)?)))
            .optional()?;
        Ok(match row {
            Some((Some(by), Some(at))) => Some((by, at)),
            _ => None,
        })
    }

    /// Records the schedule's cancellation by `by` at `at` and, in the same transaction, sets every
    /// firing it holds queued `skipped` for `cancelled` (FS-483). False, and nothing changed, when it
    /// is already cancelled.
    pub fn cancel_schedule(&self, name: &str, by: &str, at: &str) -> rusqlite::Result<bool> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let held: Option<Option<String>> = tx.query_row("SELECT cancelled_at FROM schedule_state WHERE name = ?1", params![name], |r| r.get(0)).optional()?;
        if matches!(held, Some(Some(_))) {
            return Ok(false);
        }
        tx.execute(
            "INSERT INTO schedule_state (name, cancelled_by, cancelled_at) VALUES (?1, ?2, ?3) \
             ON CONFLICT (name) DO UPDATE SET cancelled_by = ?2, cancelled_at = ?3",
            params![name, by, at],
        )?;
        tx.execute(
            "UPDATE schedule_firing SET outcome = 'skipped', reason = 'cancelled', at = ?2 WHERE schedule = ?1 AND outcome = 'queued'",
            params![name, at],
        )?;
        tx.commit()?;
        Ok(true)
    }

    /// Every person's approval of a schedule's version, oldest first: (schedule, version, digest,
    /// by, at).
    pub fn all_schedule_approvals(&self) -> rusqlite::Result<Vec<(String, u64, String, String, String)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT schedule, version, digest, by, at FROM schedule_approval ORDER BY at, schedule, version")?;
        let rows = stmt.query_map([], |r| Ok((r.get(0)?, r.get::<_, i64>(1)? as u64, r.get(2)?, r.get(3)?, r.get(4)?)))?;
        rows.collect()
    }

    /// The number the schedule's next firing takes.
    pub fn next_firing_number(&self, name: &str) -> rusqlite::Result<i64> {
        let conn = self.reader.lock().unwrap();
        next_firing(&conn, name)
    }

    /// A firing held back, decided now: it ran, with its job.
    pub fn decide_queued(&self, name: &str, firing: i64, job: &str, at: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "UPDATE schedule_firing SET outcome = 'ran', job = ?3, at = ?4 WHERE schedule = ?1 AND firing = ?2 AND outcome = 'queued'",
            params![name, firing, job, at],
        )?;
        Ok(())
    }

    /// A firing held back whose job could not be admitted when its turn came.
    pub fn reject_queued(&self, name: &str, firing: i64, detail: &Value, at: &str) -> rusqlite::Result<()> {
        let conn = self.writer.lock().unwrap();
        conn.execute(
            "UPDATE schedule_firing SET outcome = 'skipped', reason = 'rejected', detail = ?3, at = ?4 WHERE schedule = ?1 AND firing = ?2 AND outcome = 'queued'",
            params![name, firing, canon::to_string(detail), at],
        )?;
        Ok(())
    }

    /// The firings of a schedule, newest last.
    pub fn firings(&self, name: &str) -> rusqlite::Result<Vec<FiringRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(&format!("SELECT {FIRING_COLUMNS} FROM schedule_firing WHERE schedule = ?1 ORDER BY firing"))?;
        let rows = stmt.query_map(params![name], firing_from)?;
        rows.collect()
    }

    /// What the jobs charged to a period of the project cost, and the project's cap for it, if
    /// it has one (FS-301).
    pub fn project_period(&self, project: &str, period: i64) -> rusqlite::Result<(f64, Option<f64>)> {
        let conn = self.reader.lock().unwrap();
        Ok((project_spent(&conn, project, period)?, project_cap(&conn, project)?))
    }

    /// The periods of the project that have jobs charged to them, newest first.
    pub fn project_periods(&self, project: &str, limit: i64) -> rusqlite::Result<Vec<i64>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT DISTINCT project_period FROM job WHERE project = ?1 AND project_period IS NOT NULL ORDER BY project_period DESC LIMIT ?2")?;
        let rows = stmt.query_map(params![project, limit], |r| r.get(0))?;
        rows.collect()
    }

    /// What the jobs charged to a period of the schedule cost, from their settlements (FS-294).
    pub fn period_spend(&self, name: &str, index: i64) -> rusqlite::Result<f64> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(
            "SELECT COALESCE(SUM(json_extract(l.body, '$.costUsd')), 0.0) FROM log l \
             WHERE l.kind = 'settlement' AND l.job_id IN \
             (SELECT job FROM schedule_firing WHERE schedule = ?1 AND period_index = ?2 AND outcome = 'ran' AND job IS NOT NULL)",
            params![name, index],
            |r| r.get(0),
        )
    }
}

fn next_firing(c: &Connection, name: &str) -> rusqlite::Result<i64> {
    c.query_row("SELECT COALESCE(MAX(firing), 0) + 1 FROM schedule_firing WHERE schedule = ?1", params![name], |r| r.get(0))
}

// --- erasure (6.5)

/// One erasure, as its row holds it: `reached` is `{"artifacts": [digest...], "detail": [{"job",
/// "call", "host"}...]}` and `notReached` `[{"host", "entries": [{"job", "call"}...]}]`.
#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct ErasureRow {
    pub id: i64,
    pub principal: String,
    pub by: String,
    pub at: String,
    pub reached: Value,
    #[serde(rename = "notReached")]
    pub not_reached: Value,
}

/// What an erasure appends to one job's log: the artifacts of the job and the detail of its calls
/// that it removed, each detail `{"call", "host"}`.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct ErasedOfJob {
    pub artifacts: Vec<String>,
    pub detail: Vec<Value>,
}

fn erasure_row(r: &rusqlite::Row) -> rusqlite::Result<ErasureRow> {
    let json = |s: String| serde_json::from_str(&s).unwrap_or(Value::Null);
    Ok(ErasureRow {
        id: r.get(0)?,
        principal: r.get(1)?,
        by: r.get(2)?,
        at: r.get(3)?,
        reached: json(r.get(4)?),
        not_reached: json(r.get(5)?),
    })
}

const ERASURE_COLUMNS: &str = "id, principal, by, at, reached, not_reached";

/// Appends each job's `erased` record, and marks what it names erased, in `tx`.
fn append_erased(tx: &Transaction, id: i64, principal: &str, jobs: &std::collections::BTreeMap<String, ErasedOfJob>) -> Result<(), AppendError> {
    for (job, of) in jobs {
        for digest in &of.artifacts {
            tx.execute("INSERT OR IGNORE INTO erased_artifact (digest, erasure) VALUES (?1, ?2)", params![digest, id])?;
        }
        for d in &of.detail {
            tx.execute("INSERT OR IGNORE INTO erased_detail (job_id, call, erasure) VALUES (?1, ?2, ?3)", params![job, d["call"].as_str().unwrap_or_default(), id])?;
        }
        let rec = records::Erased { erasure: id, principal: principal.into(), artifacts: of.artifacts.clone(), detail: of.detail.clone() };
        append_in(tx, None, job, "", &[records::Kind::record(&rec)])?;
    }
    Ok(())
}

impl Db {
    /// Every labelled digest, with its labels as stored.
    pub fn labelled(&self) -> rusqlite::Result<Vec<(String, String)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT digest, labels FROM artifact_label")?;
        let rows = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?;
        rows.collect()
    }

    /// The jobs whose records reference `digest`.
    pub fn jobs_holding(&self, digest: &str) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT DISTINCT job_id FROM artifact WHERE digest = ?1 ORDER BY job_id")?;
        let rows = stmt.query_map(params![digest], |r| r.get(0))?;
        rows.collect()
    }

    /// Every record of these kinds, in every job: `(job, kind, body)`.
    pub fn records_of_kinds(&self, kinds: &[&str]) -> rusqlite::Result<Vec<(String, String, Value)>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT job_id, kind, body FROM log WHERE kind = ?1 ORDER BY job_id, seq")?;
        let mut out = Vec::new();
        for kind in kinds {
            let rows = stmt.query_map(params![kind], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?)))?;
            for row in rows {
                let (job, kind, body) = row?;
                out.push((job, kind, serde_json::from_str(&body).unwrap_or(Value::Null)));
            }
        }
        drop(stmt);
        drop(conn);
        for (_, kind, body) in out.iter_mut() {
            self.resolve_text(kind, body);
        }
        Ok(out)
    }

    /// Records an erasure in one transaction: its row, what it removed, and an `erased` record in
    /// each job it touched. Returns its id.
    pub fn erase(
        &self,
        principal: &str,
        by: &str,
        reached: &Value,
        not_reached: &Value,
        jobs: &std::collections::BTreeMap<String, ErasedOfJob>,
    ) -> Result<i64, AppendError> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        tx.execute(
            "INSERT INTO erasure (principal, by, at, reached, not_reached) VALUES (?1, ?2, ?3, ?4, ?5)",
            params![principal, by, now(), canon::to_string(reached), canon::to_string(not_reached)],
        )?;
        let id = tx.last_insert_rowid();
        // What drome reached of no job, a Dataset's item nothing has read, is erased all the same.
        for digest in reached["artifacts"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            tx.execute("INSERT OR IGNORE INTO erased_artifact (digest, erasure) VALUES (?1, ?2)", params![digest, id])?;
        }
        append_erased(&tx, id, principal, jobs)?;
        tx.commit()?;
        self.wake_stopper();
        Ok(id)
    }

    /// Records a sweep of `host` for the erasure `id`, in one transaction: `host` leaves its
    /// `notReached`, and each job whose detail it deleted gets an `erased` record naming it.
    pub fn swept(&self, id: i64, host: &str, jobs: &std::collections::BTreeMap<String, ErasedOfJob>) -> Result<(), AppendError> {
        let mut conn = self.writer.lock().unwrap();
        let tx = conn.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        let (principal, not_reached): (String, String) =
            tx.query_row("SELECT principal, not_reached FROM erasure WHERE id = ?1", params![id], |r| Ok((r.get(0)?, r.get(1)?)))?;
        let mut left: Value = serde_json::from_str(&not_reached).unwrap_or(json!([]));
        if let Some(hosts) = left.as_array_mut() {
            hosts.retain(|h| h["host"] != host);
        }
        tx.execute("UPDATE erasure SET not_reached = ?1 WHERE id = ?2", params![canon::to_string(&left), id])?;
        append_erased(&tx, id, &principal, jobs)?;
        tx.commit()?;
        Ok(())
    }

    pub fn erasure(&self, id: i64) -> rusqlite::Result<Option<ErasureRow>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row(&format!("SELECT {ERASURE_COLUMNS} FROM erasure WHERE id = ?1"), params![id], erasure_row).optional()
    }

    /// Every erasure, oldest first.
    pub fn erasures(&self) -> rusqlite::Result<Vec<ErasureRow>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(&format!("SELECT {ERASURE_COLUMNS} FROM erasure ORDER BY id"))?;
        let rows = stmt.query_map([], erasure_row)?;
        rows.collect()
    }

    /// The erasure that removed `digest`, if one did.
    pub fn erased_artifact(&self, digest: &str) -> rusqlite::Result<Option<i64>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT erasure FROM erased_artifact WHERE digest = ?1", params![digest], |r| r.get(0)).optional()
    }

    /// The erasure that deleted the detail of `call`, if one did.
    pub fn erased_detail(&self, job_id: &str, call: &str) -> rusqlite::Result<Option<i64>> {
        let conn = self.reader.lock().unwrap();
        conn.query_row("SELECT erasure FROM erased_detail WHERE job_id = ?1 AND call = ?2", params![job_id, call], |r| r.get(0)).optional()
    }

    /// Every job that delivered a result: discharged, or abandoned with its best (5.4).
    pub fn delivering_jobs(&self) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT job_id FROM job WHERE outcome IN ('discharged', 'abandoned') ORDER BY job_id")?;
        let rows = stmt.query_map([], |r| r.get(0))?;
        rows.collect()
    }

    /// Every job whose log holds the intent of an act or of a notification (OQ-19).
    pub fn acting_jobs(&self) -> rusqlite::Result<Vec<String>> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare(
            "SELECT DISTINCT job_id FROM log WHERE kind = 'intent' AND (json_extract(body, '$.class') = 'acts' \
             OR json_extract(body, '$.question') IS NOT NULL) ORDER BY job_id",
        )?;
        let rows = stmt.query_map([], |r| r.get(0))?;
        rows.collect()
    }

    /// Everything every erasure removed: the digests, and the calls whose detail went.
    pub fn erased_all(&self) -> rusqlite::Result<(Vec<String>, Vec<(String, String)>)> {
        let conn = self.reader.lock().unwrap();
        let mut stmt = conn.prepare("SELECT digest FROM erased_artifact")?;
        let digests = stmt.query_map([], |r| r.get(0))?.collect::<rusqlite::Result<Vec<String>>>()?;
        let mut stmt = conn.prepare("SELECT job_id, call FROM erased_detail")?;
        let calls = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?.collect::<rusqlite::Result<Vec<_>>>()?;
        Ok((digests, calls))
    }
}
