// SPDX-License-Identifier: Apache-2.0

//! drome: one service, its store, and the execution units it starts (ARCHITECTURE.md, "The
//! shape"). This crate is the service; `drome serve` is its binary.
pub mod acceptance;
pub mod admission;
pub mod agora_client;
pub mod cli;
pub mod claude_code;
pub mod approval;
pub mod api;
pub mod cancellation;
pub mod cascade;
pub mod cache;
pub mod canon;
pub mod cases;
pub mod checker;
pub mod claims;
pub mod complaint;
pub mod containerd;
pub mod conversations;
pub mod cron;
pub mod datasets;
pub mod context;
pub mod db;
pub mod defaults;
pub mod definitions;
pub mod detail;
pub mod direct;
pub mod erasure;
pub mod appends;
pub mod brings;
pub mod exports;
pub mod fanout;
pub mod gateway;
pub mod gpu_probes;
pub mod held;
pub mod growth;
pub mod kept;
pub mod hostload;
pub mod image;
pub mod inbox;
pub mod judging;
pub mod install;
pub mod installed_skills;
pub mod labels;
pub mod outputs;
pub mod plugins_db;
pub mod lineage;
pub mod mcp;
pub mod placement;
pub mod projects;
pub mod proxy;
pub mod queue;
pub mod questions;
pub mod reapply;
pub mod requests;
pub mod records;
pub mod register;
pub mod resources;
pub mod registrations;
pub mod registry;
pub mod recovery;
pub mod receipt;
pub mod report;
pub mod retention;
pub mod roles;
pub mod runner;
pub mod schedule;
pub mod scratch;
pub mod sandbox;
pub mod seams;
pub mod skills;
pub mod ssh;
pub mod serve;
pub mod server_tools;
pub mod staleness;
pub mod status;
pub mod stopper;
pub mod store;
pub mod streams;
pub mod templates;
#[cfg(test)]
pub(crate) mod testing;
pub mod texts;
pub mod tool_check;
pub mod tool_units;
pub mod tools;
pub mod unit_api;
pub mod unit_memory;
pub mod units;
pub mod vm;
pub mod windows;

use std::collections::HashMap;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

pub use serve::serve;

/// The agent loop, built static by build.rs and carried inside drome.
pub const LOOP_BIN: &[u8] = include_bytes!(env!("DROME_LOOP_BIN"));
/// drome-input, placed in every sandbox unit (1.13, FS-645).
pub const INPUT_BIN: &[u8] = include_bytes!(env!("DROME_INPUT_BIN"));

/// What every part of the service shares.
pub struct Drome {
    pub state: PathBuf,
    pub db: db::Db,
    pub store: store::Store,
    pub details: detail::Details,
    /// The host drome runs on: where execution detail lives (FS-24).
    pub host: String,
    /// Labels every unit of this drome, so a restart finds what an earlier run left.
    pub instance: String,
    pub ctrd: containerd::Containerd,
    pub agent_image: containerd::Image,
    /// The loop, as a file a sandbox unit's init runs from.
    pub loop_path: PathBuf,
    pub http: reqwest::Client,
    pub admission: admission::Admission,
    pub seams: seams::Seams,
    /// Attempts whose units this run of drome started, by id.
    pub attempts: Mutex<HashMap<String, Arc<runner::Attempt>>>,
    /// Every unit this run started, for `units()` (ARCHITECTURE.md, "Units").
    pub units: Mutex<Vec<runner::UnitInfo>>,
    /// Every token this run issued, with the attempt it names (FS-54, FS-55).
    pub tokens: Mutex<HashMap<String, runner::TokenState>>,
    /// Units killed through the API: their stop came from outside, so their attempts stall
    /// rather than fail (FS-119; ARCHITECTURE.md, "A unit that ends on its own").
    pub killed: Mutex<std::collections::HashSet<String>>,
    /// Every unit this run made and has not yet removed, whatever made it, and the creations and
    /// removals in progress: what a clean stop removes (issue #134).
    pub made: std::sync::Arc<register::Register>,
    /// Set when drome stops cleanly: the units it removes then have not stopped of themselves.
    pub stopping: std::sync::atomic::AtomicBool,
    /// Held while a node's next attempt is numbered and recorded, so that two attempts starting
    /// at once, of one node or of two, never take one id, and a node is started once.
    pub starting: Mutex<()>,
    /// The starts a suspended job did not make, by job, in the order they were called for: made
    /// at its resumption (5.14, FS-493). Taken and filled under `starting`.
    pub deferred: Mutex<HashMap<String, Vec<(String, runner::Start)>>>,
    /// Held while stale nodes are handled, so that each is handled once (2.3).
    pub staleness: Mutex<()>,
    /// Held while a node waiting on its complaint is resumed or asks, so that each is once (2.4).
    pub complaints: Mutex<()>,
    /// Wakes retention to look at its windows at once: after the clock seam moves the clock (3.4).
    pub retention: tokio::sync::Notify,
    /// The agora drome started for itself, which holds every Conversation that names no
    /// endpoint (10.10, FS-823); none in a drome that does not serve, as in a unit test.
    pub agora: Option<agora_client::Own>,
    /// The runners, and the attempts they hold or have yet to claim (4.1).
    pub runners: Mutex<claims::Runners>,
    /// What the host offers, as `drome serve --host-resources` and `--gpus` declare it and what
    /// they leave out is detected (4.1, 7.3).
    pub inventory: resources::Inventory,
    /// What the Checks running hold, by unit: the ledger's part that no claim records. Held while
    /// a claim decides on resources, or a Check takes them, so that the two never take the same
    /// (7.3).
    pub ledger: Mutex<HashMap<String, resources::Given>>,
    /// Held while the attempts waiting for their resources are offered, one at a time, in the
    /// order they began to wait (7.3).
    pub waking: tokio::sync::Mutex<()>,
    /// Held while a claim is renewed, lapses are checked, or the clock seam moves the clock, so
    /// that a lease never lapses between the clock moving and its renewal (4.1).
    pub leases: tokio::sync::Mutex<()>,
    /// The user that is the scheduling agent, as `drome serve --scheduling-agent` names it; none,
    /// and a route skips it (4.2).
    pub scheduling_agent: Option<String>,
    /// The owner, as `drome serve --owner` names it: the one caller who declares Projects and
    /// writes `shared`; none, and every caller in the group `drome` is the owner (6.1).
    pub owner: Option<String>,
    /// The base policy's notification channel, a Tool, as `drome serve --notify` names it
    /// (FS-354).
    pub notify: Option<String>,
    /// The registries drome speaks to over plain HTTP, `--insecure-registry` (5.2).
    pub insecure_registries: Vec<String>,
    /// The base policy's question deadline and expiry action, `{"deadlineSeconds", "onExpiry"}`,
    /// as `drome serve --question-deadline` and `--on-expiry` give them; none, and they are drome's
    /// own, `base_questions` (FS-429).
    pub questions: Option<serde_json::Value>,
    /// Held while a question moves along its route or is answered, so that each step is offered
    /// once and nothing is offered once it is answered (4.2).
    pub routing: tokio::sync::Mutex<()>,
    /// Claude Code's wire: the pass-through and proxy listener, the calls whose `claude` runs, and
    /// where it forwards (1.11).
    pub claude_code: crate::claude_code::Hub,
    /// How long a GPU probe's unit may run, `drome serve --gpu-probe-seconds` (7.6).
    pub gpu_probe_seconds: u64,
    /// One lock a pair, held while its probe runs, so that a pair is probed once (7.6, FS-586).
    pub probing: Mutex<HashMap<String, Arc<tokio::sync::Mutex<()>>>>,
    /// The manifest digests of the images GPU nodes run, with their backend labels, as the API
    /// resolved them for admission (7.6, FS-587; 7.7, FS-604).
    pub admission_images: Mutex<HashMap<String, Option<gpu_probes::Resolved>>>,
    /// When this drome started: a probe's result on a GPU with no facts holds only for the drome
    /// that recorded it (7.7, FS-606).
    pub started: String,
}

impl Drome {
    pub fn log(&self, what: impl std::fmt::Display) {
        eprintln!("{} drome: {what}", db::now());
    }

    /// The base policy's question deadline and expiry action: the ones drome is started with, else
    /// drome's own, 3600 s and `fail` (FS-429).
    pub fn base_questions(&self) -> serde_json::Value {
        self.questions.clone().unwrap_or_else(defaults::questions)
    }

    /// What admission knows of the host and the base policy (4.1, FS-354, FS-429).
    pub fn host(&self) -> admission::Host {
        admission::Host { inventory: self.inventory.clone(), notify: self.notify.clone(), questions: Some(self.base_questions()) }
    }

    /// The owner, by name: the user `--owner` names, else the user drome runs as. The base policy's
    /// approvers where every layer leaves them absent (FS-429).
    pub fn owner_name(&self) -> String {
        self.owner.clone().unwrap_or_else(|| api::user_name(unsafe { libc::getuid() }))
    }
}
