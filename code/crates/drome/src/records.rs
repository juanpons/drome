// SPDX-License-Identifier: Apache-2.0

//! The job log's records, one Rust type per kind (ARCHITECTURE.md, "The log's records, as area
//! 1.1 reads them"). A body is written as canonical JSON; the fields and their names are what the
//! tests read, so a field is never renamed here without the area that changes it.
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use serde_json::Value;

/// A record about to be appended: its kind and its body.
#[derive(Clone, Debug, PartialEq)]
pub struct Record {
    pub kind: &'static str,
    pub body: Value,
}

pub trait Kind: Serialize + DeserializeOwned {
    const KIND: &'static str;

    fn record(&self) -> Record {
        Record { kind: Self::KIND, body: serde_json::to_value(self).expect("a record serialises") }
    }
}

macro_rules! kind {
    ($t:ty, $k:literal) => {
        impl Kind for $t {
            const KIND: &'static str = $k;
        }
    };
}

/// The policy a job that declares none runs under.
pub fn base_policy() -> String {
    "base@1".into()
}

/// Reads a body as the kind `T`.
pub fn read<T: Kind>(body: &str) -> Option<T> {
    serde_json::from_str(body).ok()
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct AdmittedNode {
    pub name: String,
    /// `derivation` or `effect`, as recorded (FS-27).
    pub kind: String,
    /// The model, resolved to an exact version, as `name@version` (FS-248).
    pub model: Option<String>,
    /// The granted tools, each resolved to an exact version.
    pub tools: Vec<String>,
    /// The skills it loads, each resolved to an exact version, in the order it names them.
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub skills: Vec<String>,
    /// The Checks its output contract names, each resolved to an exact version, in order:
    /// invariants, then executable checks (1.4).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub invariants: Vec<String>,
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub checks: Vec<String>,
    /// Its escalation pool, each model resolved to an exact version, in its order (FS-100).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub pool: Vec<String>,
    /// The nodes whose outputs it declares as inputs, in the order it declares them (2.1).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub inputs: Vec<String>,
    /// The node whose proposed actions it carries out, for a program effect node (2.4).
    #[serde(rename = "carriesOut", skip_serializing_if = "Option::is_none", default)]
    pub carries_out: Option<String>,
    /// The Datasets it declares as inputs, each read whole, every item imported so far (2.5).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub datasets: Vec<String>,
    /// The version of each Dataset it reads, resolved at its admission: what it reads, whatever is
    /// appended while it runs (7.1, FS-323, FS-248).
    #[serde(rename = "datasetVersions", skip_serializing_if = "std::collections::BTreeMap::is_empty", default)]
    pub dataset_versions: std::collections::BTreeMap<String, u64>,
    /// The imports of its project it declares as inputs, each pinned at admission to the version
    /// then latest, as `name@version` (6.2, FS-306, FS-248).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub imports: Vec<String>,
    /// Its width as declared, a number; absent, 1 (FS-168).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub width: Option<u64>,
    /// The models its branches are spread across, each resolved to an exact version, in order
    /// (FS-170).
    #[serde(rename = "attemptModels", skip_serializing_if = "Vec::is_empty", default)]
    pub attempt_models: Vec<String>,
    /// For a fuse: what it fuses, its mode and its judge, as declared (3.1).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub fuse: Option<Value>,
    /// For a fuse: its judge, resolved to an exact version (3.2).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub judge: Option<String>,
    /// For a fuse: the Checks it runs on every candidate, each resolved to an exact version, in
    /// the order declared (FS-181, FS-198).
    #[serde(rename = "fuseChecks", skip_serializing_if = "Vec::is_empty", default)]
    pub fuse_checks: Vec<String>,
    /// Its resolver, as declared, with its model and tools resolved to exact versions (4.2).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub resolver: Option<Value>,
    /// The Role it names, resolved to `name@version`, or null for a node naming none (8.1, FS-391).
    #[serde(default)]
    pub role: Option<String>,
    /// The digest of its declaration as resolved from its Role, which it runs on for the whole job;
    /// null for a node naming none, which runs on its declaration (8.1).
    #[serde(default)]
    pub resolved: Option<String>,
    /// The Conversations of its job's project it joined, `[]` for none (9.1, FS-400).
    #[serde(default)]
    pub agora: Vec<String>,
    /// The Models whose weights it reads, each resolved at admission to one version and its
    /// `weights` digest, in the order declared (7.4, FS-546).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub models: Vec<ModelInput>,
}

/// A Model input of a node, as admission resolved it (7.4): `{"name", "version", "weights"}`.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ModelInput {
    pub name: String,
    pub version: u64,
    pub weights: String,
}

impl ModelInput {
    /// `name@version`, as a ready input names it.
    pub fn reference(&self) -> String {
        format!("{}@{}", self.name, self.version)
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Admitted {
    /// The digest of the manifest as admitted.
    pub declaration: String,
    pub name: String,
    pub version: u64,
    pub nodes: Vec<AdmittedNode>,
    /// The policy the job runs under, resolved to `name@version`; `base@1` for a job that
    /// declares none, which runs under the base policy.
    #[serde(default = "base_policy")]
    pub policy: String,
    /// The channel a person is notified through, resolved to `name@version`: the policy's
    /// `notify`, or the base policy's, which drome is started with (FS-222, FS-354).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub notify: Option<String>,
    /// The caller's user who declared the job (5.1); the one place the log names a declarer.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub by: Option<String>,
    /// The version of each policy layer in force at admission, which a layer that is pinned keeps
    /// for the whole run (5.2, FS-256).
    #[serde(default)]
    pub policies: Policies,
    /// The digest of the acceptance contract as declared: the SHA-256 of its canonical JSON (5.3).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub accepts: Option<String>,
    /// What the contract's checks and judge resolved to, each at an exact version (FS-248):
    /// `{"checks": ["name@version"], "judge": "name@version" | null}` (5.3).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub acceptance: Option<Value>,
    /// The job's budget across all its nodes, `costCapUsd`, and the moment its deadline passes on
    /// the durable clock: `deadlineSeconds` from this admission (5.4).
    #[serde(rename = "costCapUsd", skip_serializing_if = "Option::is_none", default)]
    pub cost_cap_usd: Option<f64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub deadline: Option<String>,
    /// The project the job is declared into (5.5; from 6.1, its manifest's or its declarer's only
    /// project).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub project: Option<String>,
    /// The period of the project's budget the job is charged to, `{"index", "start", "end"}`, for
    /// good (6.1, FS-301).
    #[serde(rename = "projectPeriod", skip_serializing_if = "Option::is_none", default)]
    pub project_period: Option<Value>,
    /// The Template the job is made from, resolved to `name@version`, or null for a job naming
    /// none (8.2, FS-397).
    #[serde(default)]
    pub template: Option<String>,
    /// Every parameter's value as used, defaults included, or null for a job naming no Template.
    #[serde(default)]
    pub params: Option<Value>,
    /// The digest of the job's manifest as made from its Template, which the job runs on for its
    /// whole run; null for a job naming none, which runs on its declaration (8.2).
    #[serde(default)]
    pub made: Option<String>,
}
kind!(Admitted, "admitted");

/// A declaration re-applied to a job that has not finished (5.5): the digest of the declaration it
/// replaces and of the new one, who re-applied, what it changed, and each changed or added node's
/// references at exact versions, `{"<node>": <the node as `admitted` holds it>}`.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Reapplied {
    pub from: String,
    pub to: String,
    pub by: String,
    pub changes: Value,
    pub resolved: Value,
}
kind!(Reapplied, "reapplied");

/// The versions of the three policy layers at admission (FS-964): the owner's, the Policy `owner`
/// of `shared` or null; the project's, or null; and the job's own, `base@1` for a job under the
/// base policy. A record written before batch fixes-20 has no `job`, and holds the job's own
/// policy under `owner`: it reads as that, with no owner's layer.
#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct Policies {
    pub owner: Option<String>,
    pub project: Option<String>,
    pub job: String,
}

impl Default for Policies {
    fn default() -> Self {
        Policies { owner: None, project: None, job: base_policy() }
    }
}

impl<'de> Deserialize<'de> for Policies {
    fn deserialize<D: serde::Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        #[derive(Deserialize)]
        struct Written {
            #[serde(default)]
            owner: Option<String>,
            #[serde(default)]
            project: Option<String>,
            #[serde(default)]
            job: Option<String>,
        }
        let w = Written::deserialize(d)?;
        Ok(match w.job {
            Some(job) => Policies { owner: w.owner, project: w.project, job },
            None => Policies { owner: None, project: w.project, job: w.owner.unwrap_or_else(base_policy) },
        })
    }
}

/// A program node's image drome fetched before its unit started (5.2, FS-252).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ImageFetch {
    pub attempt: String,
    /// The image as the node declares it.
    pub image: String,
    /// The registry's `host:port`.
    pub host: String,
    /// The digest of the manifest fetched, as `units()` gives an image's.
    pub digest: String,
}
kind!(ImageFetch, "image-fetch");

/// An attempt waited on the probe of a pair, its image on one of its GPUs, before its unit (7.6,
/// FS-586): the probe's id in `GET /v0/gpu-probes`, and its result.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct GpuProbe {
    pub attempt: String,
    pub probe: String,
    pub result: String,
}
kind!(GpuProbe, "gpu-probe");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Cancelled {
    pub by: String,
}
kind!(Cancelled, "cancelled");

/// A job suspended (5.14, FS-493): by whom, and the deadline it set, `seconds` from the act, or
/// null for none.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Suspended {
    pub by: String,
    pub deadline: Option<String>,
}
kind!(Suspended, "suspended");

/// A job resumed (5.14): by whom, how long its suspension lasted, null for a job that was not
/// suspended, and the deadline it set, or null.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Resumed {
    pub by: String,
    pub seconds: Option<f64>,
    pub deadline: Option<String>,
}
kind!(Resumed, "resumed");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct NodeState {
    pub node: String,
    pub state: String,
    pub outcome: Option<String>,
    /// Why the node is in this state, where nothing else records it: a node whose attempt was
    /// not started, say (FS-53).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub reason: Option<String>,
    /// For a fanned-out node that failed with no candidate: the strictest of its branches' last
    /// classes (FS-178), and each branch's, `[{branch, class}]`.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub class: Option<String>,
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub classes: Vec<Value>,
    /// For a fanned-out node whose round has ended: every attempt of the round, retries included,
    /// and how many published a candidate (FS-204).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub attempts: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub candidates: Option<u64>,
    /// For a node cancelled through the API, and every node created below it: the caller's user
    /// (FS-238).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub by: Option<String>,
    /// For a node failed with no attempt, by a person's answer to its `no-placement` question:
    /// `structural`, beside its class `policy` (6.4).
    #[serde(rename = "classSource", skip_serializing_if = "Option::is_none", default)]
    pub class_source: Option<String>,
    /// For a node blocked on an exhausted escalation pool: each pool model passed over because
    /// placement forbids it, `{"model", "reason": "placement", "labels"}` (6.4).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub skipped: Vec<Value>,
    /// For a node after the result cancelled when its job reached its deadline or its cost cap
    /// after the result was accepted: `deadline` or `budget` (5.16, FS-507).
    #[serde(rename = "cancelledBy", skip_serializing_if = "Option::is_none", default)]
    pub cancelled_by: Option<String>,
    /// The digest of its written text, in the store (OQ-22, texts.rs).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub text: Option<String>,
    /// For a node skipped, since none of its inputs will ever exist: those inputs (2.8, FS-699).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub absent: Option<Vec<String>>,
}

impl NodeState {
    pub fn new(node: &str, state: &str, outcome: Option<&str>) -> NodeState {
        NodeState {
            node: node.into(),
            state: state.into(),
            outcome: outcome.map(Into::into),
            reason: None,
            class: None,
            classes: vec![],
            attempts: None,
            candidates: None,
            by: None,
            class_source: None,
            skipped: vec![],
            cancelled_by: None,
            text: None,
            absent: None,
        }
    }
}
kind!(NodeState, "node");

/// A node created at run time, added to the graph (ARCHITECTURE.md, "Creating a node"; FS-237):
/// the node that created it, the attempt that asked, the declaring node whose allowance it is
/// charged to, its depth, the digest of its declaration as created, and what it resolved to, as
/// `admitted` records a declared node. For a consultation, the node consulted and the new round.
/// `labels` are what the creating attempt had read: the created node's attempts start with them
/// (FS-235).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Created {
    pub node: String,
    pub owner: String,
    pub attempt: String,
    pub allowance: String,
    pub depth: u64,
    pub declaration: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub again: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub round: Option<u64>,
    pub labels: Value,
    #[serde(flatten)]
    pub resolved: AdmittedNode,
}
kind!(Created, "created");

#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Identity {
    pub job: String,
    pub job_version: u64,
    pub node: String,
    pub attempt: String,
    /// `<name>@<version>`, or `base@1` (ARCHITECTURE.md, "The log's records").
    pub policy_version: String,
    /// The project layer's version, `<name>@<version>`; null when there is no project layer (5.2).
    #[serde(default)]
    pub project_policy_version: Option<String>,
    /// The owner's policy's version, `owner@<version>`; null when `shared` held no Policy `owner`
    /// (FS-964).
    #[serde(default)]
    pub owner_policy_version: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct AttemptStarted {
    pub attempt: String,
    pub node: String,
    pub replaces: Option<String>,
    pub identity: Identity,
    pub model: Option<String>,
    /// `full` or `partial` (FS-52): what the unit was given, never what was hoped for.
    pub isolation: String,
    /// The context budget the attempt runs with, in tokens, `auto` resolved (FS-67, FS-68); an
    /// agent's alone.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub budget: Option<u64>,
    /// Why this attempt follows the one it replaces (area 1.5).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub recovery: Option<Recovery>,
    /// The node's branch it runs in, from 1: a node of width 1 has the one (FS-168). Absent in
    /// records of earlier areas, which is branch 1.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub branch: Option<u64>,
    /// For a fanned-out node, the round it runs in once a fuse has rejected every candidate of
    /// the one before: 2 and on. Absent, round 1 (FS-370).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub round: Option<u64>,
    /// For a resolver's attempt: the question it was started for. It is not an attempt of the
    /// node its record names (4.2).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub resolves: Option<String>,
    /// For an attempt that is not the node's own work: `comparison`, one of a registration's
    /// comparison attempts (7.2). It is not an attempt of the node its record names.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub role: Option<String>,
    /// For a program node that declares resources: what its unit is given, the GPUs and
    /// processors by index (7.3, FS-335). It is claimed once all of it is free (FS-337).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub resources: Option<Value>,
}
kind!(AttemptStarted, "attempt-started");

impl AttemptStarted {
    /// Whether it is an attempt of its node: neither a resolver's (4.2) nor a comparison's (7.2).
    pub fn is_of_node(&self) -> bool {
        self.resolves.is_none() && self.role.is_none()
    }

    pub fn branch(&self) -> u64 {
        self.branch.unwrap_or(1)
    }

    pub fn round(&self) -> u64 {
        self.round.unwrap_or(1)
    }
}

/// Why a new attempt follows the one it replaces ("Recovery", area 1.5): `kind` is `retry`,
/// `escalation`, `stall` or `answer`, `interrupted` for a derivation re-derived after drome
/// stopped (1.1), and `rederive` for one re-derived through the API (2.1), with `by` the caller;
/// `k` is the retry's or escalation's number, `allowance` the node's retry allowance (FS-346),
/// `model` the model it runs on.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Recovery {
    pub after: String,
    pub kind: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub k: Option<u64>,
    pub allowance: u64,
    pub model: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub by: Option<String>,
    /// For a new round of a fanned-out node, `rejected` after its fuse's attempt: the round
    /// (FS-370).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub round: Option<u64>,
    /// For an escalation: each pool model passed over because placement forbids it, `{"model",
    /// "reason": "placement", "labels"}` (6.4).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub skipped: Vec<Value>,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct AttemptEnded {
    pub attempt: String,
    pub outcome: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub class: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub class_source: Option<String>,
    pub evidence: Vec<String>,
    /// The `seq` of each record that shows the fact the class rests on (FS-91).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub evidence_records: Vec<i64>,
    /// Why the attempt ended, as drome recorded it: a task's own reason for a class it gave.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub reason: Option<String>,
    /// Classes other sources gave that a stricter one overruled (FS-95), each `{"class",
    /// "source"}`: recorded, and lost.
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub overruled: Vec<Value>,
    /// The digest of its written text, in the store (OQ-22, texts.rs).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub text: Option<String>,
    /// A program's kept streams, `{"stdout", "stderr"}`, by digest (1.16, FS-692).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub streams: Option<Value>,
}
kind!(AttemptEnded, "attempt-ended");

/// A registration's comparison with the object's current version on the owner's adoption cases
/// (7.2, FS-327, FS-328): each case with both versions' results, the passes of each, the margin,
/// and whether the registration is offered to the owner or did not beat the current version.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Comparison {
    pub call: String,
    /// `{"kind", "name"}`.
    pub object: Value,
    /// The version compared against.
    pub current: u64,
    /// `[{"case", "task"?, "check", "current", "candidate", "attempts": {"current", "candidate"}}]`.
    pub cases: Vec<Value>,
    /// `{"current", "candidate"}`.
    pub passes: Value,
    pub margin: u64,
    /// `offered` or `did-not-beat`.
    pub outcome: String,
}
kind!(Comparison, "comparison");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Target {
    /// `tool` or `model`.
    pub kind: String,
    pub name: String,
    /// The exact version called; absent only for a tool a closing names that is not registered.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub version: Option<u64>,
    /// For a call of a server Tool, the call's name (11.1, FS-880); none for drome's own Tools.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub call: Option<String>,
}

impl Target {
    /// A call's target: a Tool's version and, for a server Tool, the call.
    pub fn tool(name: impl Into<String>, version: Option<u64>, call: Option<String>) -> Target {
        Target { kind: "tool".into(), name: name.into(), version, call }
    }

    /// The name the call's row is kept under: the name a model is offered for it (11.1), which
    /// counts the calls of one pair apart from another's.
    pub fn key(&self) -> String {
        crate::server_tools::offered(&self.name, self.call.as_deref())
    }
}


#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Secret {
    pub name: String,
    pub version: u64,
}

/// Which tool call of which settled response an agent's call is: drome makes only those
/// (ARCHITECTURE.md, "An agent names a call; it never supplies arguments").
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct FromResponse {
    pub response: String,
    pub index: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Intent {
    pub call: String,
    /// Empty only in an intent of drome's own that no attempt makes: a notification (4.2).
    #[serde(default)]
    pub attempt: String,
    #[serde(default)]
    pub identity: Identity,
    pub target: Target,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub class: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub compensation: Option<Value>,
    pub secret: Option<Secret>,
    /// The digest of the arguments the target receives (FS-343).
    pub arguments: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub from: Option<FromResponse>,
    /// For a model request: its size as the gateway counts it (FS-66).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub tokens: Option<u64>,
    /// For a model request: `step` or `summary` (FS-75).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub purpose: Option<String>,
    /// For a summary request: the last step response of the range it summarises.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub summarises: Option<String>,
    /// For a call that carries out a proposal: the proposal's call id (FS-148).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub proposal: Option<String>,
    /// For a fuse's request to its judge: the candidates' digests, in the order the request
    /// presented them, drawn at random for each request (FS-185).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub candidates: Option<Vec<String>>,
    /// For a model request: the cache step its server got, and the scope it carried (6.3, FS-309).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub cache: Option<Value>,
    /// For a member's step request: the people its agora line named for each conversation,
    /// `owner` and `session` as joined when it was built, only when it named any (9.3, FS-468).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub people: Option<std::collections::BTreeMap<String, Vec<String>>>,
}
kind!(Intent, "intent");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Settlement {
    pub call: String,
    pub output: String,
    /// For a model request: what it cost, in US dollars, priced by its Model from the usage the
    /// server reported, or else from drome's count of what was sent and what arrived. A node's
    /// spend is the sum over its attempts' settlements (FS-108).
    #[serde(rename = "costUsd", skip_serializing_if = "Option::is_none", default)]
    pub cost_usd: Option<f64>,
    /// For a model request: the tokens it was sent and the tokens that arrived, as the server
    /// reported them, or else as drome counted them; the source `costUsd` is priced from (area 5.6).
    #[serde(rename = "tokensIn", skip_serializing_if = "Option::is_none", default)]
    pub tokens_in: Option<u64>,
    #[serde(rename = "tokensOut", skip_serializing_if = "Option::is_none", default)]
    pub tokens_out: Option<u64>,
    /// For an act drome refused at the act, such as an export whose content its labels keep in its
    /// project: why, naming the rule (6.2, FS-305).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub refused: Option<String>,
    /// For a model request on Claude Code's wire: the cost `claude` reported (`total_cost_usd`),
    /// beside the spend priced from what Anthropic counted; it counts against no cap (FS-540).
    #[serde(rename = "claudeCostUsd", skip_serializing_if = "Option::is_none", default)]
    pub claude_cost_usd: Option<f64>,
    /// For a call of a started Tool that declares `stateMiB`: the sum of the sizes of the files
    /// `/state` held once the call had ended, 0 when drome removed it (FS-839).
    #[serde(rename = "stateBytes", skip_serializing_if = "Option::is_none", default)]
    pub state_bytes: Option<u64>,
}
kind!(Settlement, "settlement");

impl Settlement {
    pub fn of(call: &str, output: String) -> Settlement {
        Settlement { call: call.into(), output, cost_usd: None, tokens_in: None, tokens_out: None, refused: None, claude_cost_usd: None, state_bytes: None }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Closing {
    pub call: String,
    /// `unknown`, `interrupted`, `refused` or `denied`.
    pub outcome: String,
    #[serde(default)]
    pub reason: String,
    /// For a call with no intent, which names none of these: what it was to call, which tool
    /// call of which response asked for it, the attempt that asked, and its arguments (1.2).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub target: Option<Target>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub from: Option<FromResponse>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub attempt: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub arguments: Option<String>,
    /// The digest of its written text, in the store (OQ-22, texts.rs).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub text: Option<String>,
}
kind!(Closing, "closing");

impl Closing {
    /// The closing of a call that has an intent.
    pub fn of(call: &str, outcome: &str, reason: impl Into<String>) -> Closing {
        Closing { call: call.into(), outcome: outcome.into(), reason: reason.into(), target: None, from: None, attempt: None, arguments: None, text: None }
    }
}

/// A call to a tool the node declares under `proposes`: recorded, never made (FS-32, FS-33).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Proposed {
    pub attempt: String,
    pub call: String,
    pub tool: String,
    /// The digest of the arguments the model gave.
    pub arguments: String,
    pub from: Option<FromResponse>,
}
kind!(Proposed, "proposed");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct AnsweredBy {
    /// `resolver`, `scheduler` or `person` (FS-218), `error` for an answer that did not arrive
    /// whole, or `expiry` for the answer a deadline gave (4.3). `identity` is the resolver's
    /// attempt, or the caller's user; the expiry has none.
    pub kind: String,
    #[serde(skip_serializing_if = "String::is_empty", default)]
    pub identity: String,
}

impl AnsweredBy {
    /// Who answers a question whose deadline passed unanswered (ARCHITECTURE.md, "Expiry").
    pub fn expiry() -> AnsweredBy {
        AnsweredBy { kind: "expiry".into(), identity: String::new() }
    }
}

/// An answer to a question (FS-218); for an approval, bound to the digest of the call's
/// arguments (FS-220).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Answer {
    pub question: String,
    /// What came: `allow`, `deny`, anything else, or null when nothing came whole.
    #[serde(default)]
    pub answer: Value,
    pub by: AnsweredBy,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub digest: Option<String>,
    /// For people: it never enters a model's request (FS-81).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub note: Option<String>,
    /// The digest of its written text, in the store (OQ-22, texts.rs).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub text: Option<String>,
    /// The surface a response came by, `api`, `cli` or `mcp`, from area 4.8 (FS-523); none for
    /// an answer that came by no surface, a resolver's or an expiry's.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub surface: Option<String>,
}
kind!(Answer, "answer");

impl Answer {
    /// Its record, naming the policy that trusted the session's response, if one did (FS-705).
    pub fn record_trusted(self, trusted_by: Option<Value>) -> Record {
        let mut r = self.record();
        if let Some(t) = trusted_by {
            r.body["trustedBy"] = t;
        }
        r
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Catalogue {
    pub call: String,
    #[serde(rename = "ref")]
    pub reference: String,
    pub digest: String,
    pub host: String,
    /// The labels of what the call carried (FS-509). Given as `{}`, the log's append fills them
    /// in (`texts::catalogue_labels`).
    pub labels: Value,
}
kind!(Catalogue, "catalogue");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Response {
    pub call: String,
    /// The digest of the response's bytes as they arrived on the wire.
    pub content: String,
    pub error: bool,
}
kind!(Response, "response");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Read {
    pub attempt: String,
    pub artifact: String,
    #[serde(rename = "as")]
    pub read_as: String,
    /// For an input from another node: the attempt that produced it, and that it is reused, not
    /// recomputed (FS-147).
    #[serde(rename = "producedBy", skip_serializing_if = "Option::is_none", default)]
    pub produced_by: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub reused: Option<bool>,
}
kind!(Read, "read");

impl Read {
    pub fn of(attempt: &str, artifact: &str, read_as: &str) -> Read {
        Read { attempt: attempt.into(), artifact: artifact.into(), read_as: read_as.into(), produced_by: None, reused: None }
    }
}

/// A call its tool keeps running as a task of MCP's extension `io.modelcontextprotocol/tasks`
/// (10.2, FS-772): appended before drome first asks about the task, so that a drome that starts
/// again asks about it and sends the call no second time. `started` is true for a Tool drome
/// started, whose unit does not outlive the drome that started it.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Task {
    pub call: String,
    pub task_id: String,
    pub poll_interval_ms: u64,
    #[serde(skip_serializing_if = "std::ops::Not::not", default)]
    pub started: bool,
}
kind!(Task, "task");

/// A status message a call's task gave that differs from the one before it (10.2, FS-777).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct TaskStatus {
    pub call: String,
    pub message: String,
}
kind!(TaskStatus, "task-status");

/// A message an attempt posted to a conversation (9.1): its number there and its digest. The
/// text is the message's, never the record's.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Posted {
    pub attempt: String,
    pub conversation: String,
    pub seq: u64,
    pub message: String,
}
kind!(Posted, "posted");

/// What a model request of a member's attempt carried of its conversations (9.1, FS-410): the
/// digests of the messages, in the order carried, and the reference to those left out, or null.
/// From area 9.2, the tag each message carried was signed with, in the same order, so that a
/// rebuild is the request sent; the digests of the messages left out, which count as pushed; and,
/// when they are of several conversations, each one's reference, `earlier` being the first's.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Pushed {
    pub attempt: String,
    pub call: String,
    pub messages: Vec<String>,
    #[serde(default)]
    pub earlier: Option<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub tags: Vec<String>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub left: Vec<String>,
    #[serde(default, skip_serializing_if = "std::collections::BTreeMap::is_empty")]
    pub earlier_by: std::collections::BTreeMap<String, String>,
}
kind!(Pushed, "pushed");

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Names {
    /// The call a question is about; empty, and left out, for a declassification, which is about
    /// an output (2.5).
    #[serde(skip_serializing_if = "String::is_empty", default)]
    pub call: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub tool: Option<String>,
    /// For a call that waits — for an approval, or on a concern — the digest of its arguments,
    /// which an approval is bound to (FS-220).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub arguments: Option<String>,
    /// For a complaint, the digest of the input complained about and the node that published it
    /// (FS-107).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub input: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub producer: Option<String>,
    /// For a stale effect's question, the compensating tool of the act it names, as
    /// `name@version`, or `none` (FS-144).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub compensation: Option<String>,
    /// For an approval of a call that carries out a proposal: the proposal, which the call's
    /// intent names once it is made (FS-148).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub proposal: Option<String>,
    /// For a declassification: the output, the labels drome computed for it, and those it would
    /// have once released (FS-166).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub artifact: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub from: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub to: Option<Value>,
    /// For candidates a fuse rejected twice alike: the checks that rejected them, each
    /// `name@version`, and the fuse (FS-371).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub checks: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub fuse: Option<String>,
    /// For a result an acceptance contract rejected, and asks a person about: its digest (5.3).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub result: Option<String>,
    /// For a node no allowed model may run (FS-312): the labels its attempt could reach, the
    /// models refused for them, each `name@version`, and its escalation pool (6.4).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub labels: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub refused: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub pool: Option<Vec<String>>,
    /// For a registration (7.2): the object it would make a version of, `{"kind", "name"}`, the
    /// artifact it names, and the `seq` of its comparison record, null for a first version.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub object: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub reference: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub comparison: Option<Value>,
    /// For a node past its resource wait (7.3): the resources wanted, and those free.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub resources: Option<Value>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub free: Option<Value>,
    /// For a complaint about an input with no producer in the job (7.4, FS-559): the Dataset and
    /// its version the item was given from, or the Model version whose weights it is, and the
    /// complaint's reason.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub dataset: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub version: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub model: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub reason: Option<String>,
    /// For a failure whose output failed its contract or a Check: that output's digest, readable
    /// as the failure's evidence (1.16, FS-694).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub rejected: Option<String>,
    /// For a unit that stands at its memory limit (7.13, FS-738): the limit, and how long it stood
    /// there.
    #[serde(rename = "memoryMiB", skip_serializing_if = "Option::is_none", default)]
    pub memory_mib: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub seconds: Option<u64>,
}

impl Names {
    pub fn of(call: &str, tool: Option<String>, arguments: Option<String>) -> Names {
        Names {
            call: call.into(),
            tool,
            arguments,
            input: None,
            producer: None,
            compensation: None,
            proposal: None,
            artifact: None,
            from: None,
            to: None,
            checks: None,
            fuse: None,
            result: None,
            labels: None,
            refused: None,
            pool: None,
            object: None,
            reference: None,
            comparison: None,
            resources: None,
            free: None,
            dataset: None,
            version: None,
            model: None,
            reason: None,
            rejected: None,
            memory_mib: None,
            seconds: None,
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Question {
    pub question: String,
    pub node: String,
    /// `resolver`, `scheduler` or `person`.
    pub addressed_to: String,
    pub raised_by: String,
    #[serde(default)]
    pub needed: String,
    #[serde(default)]
    pub why: String,
    #[serde(default)]
    pub options: Vec<String>,
    pub waiting: Vec<String>,
    pub route: Vec<String>,
    pub deadline: Option<String>,
    pub on_expiry: Option<String>,
    /// The answer its expiry takes, when `onExpiry` is `default` (FS-226).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub default: Option<Value>,
    pub names: Option<Names>,
    /// The attempt that raised it, when one did.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub attempt: Option<String>,
    /// For a call that waits, which tool call of which response asked for it.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub from: Option<FromResponse>,
    /// The labels of the attempt it names, as FS-156 computes what that attempt had read when it
    /// raised it (FS-221).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub labels: Option<Value>,
    /// The digest of its written text, in the store (OQ-22, texts.rs).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub text: Option<String>,
}
kind!(Question, "question");

/// A question offered to the next step of its route (FS-213): `resolver`, `scheduler` or
/// `person`, and for a resolver the attempt started to answer it.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Offered {
    pub question: String,
    pub to: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub attempt: Option<String>,
}
kind!(Offered, "offered");

/// An offer to a person recorded in drome's own channel, the inbox, in place of a notification
/// call (FS-420): the question, which of its offers, and the entry's `seq`, one sequence for the
/// whole drome, which the append assigns under the write lock (`seq` 0 until then).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Notified {
    pub question: String,
    pub offer: u64,
    pub channel: String,
    pub seq: u64,
}
kind!(Notified, "notified");

/// A step of a question's route that ended without an answer: `by` the resolver's attempt, the
/// scheduling agent's user, or `timeout` (FS-213).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Declined {
    pub question: String,
    pub by: String,
    pub reason: String,
}
kind!(Declined, "declined");

/// A question whose deadline passed unanswered (FS-226 to FS-228): `action` is what its expiry did,
/// `fail`, `default` or `cancelSubgraph`, or `deny` for an approval, whatever it declared (FS-227).
/// It is appended with what the action does, and is what makes an expiry run once.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Expired {
    pub question: String,
    pub action: String,
    /// For a question whose text an erasure took: the erasure, which expired it at once (OQ-22).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub erasure: Option<i64>,
}
kind!(Expired, "expired");

/// A question closed with no answer: `reason` is `cancelled`, for an open question of a job whose
/// cancellation was recorded (FS-436, issue #129). It takes no answer after.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Closed {
    pub question: String,
    pub reason: String,
    /// For a question of a node a re-application cancelled while its job goes on: the `reapplied`
    /// record's seq (FS-436, issue #279).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub reapplied: Option<i64>,
    /// For a question drome raised after a failed or stalled attempt, closed when a newer attempt
    /// of its node started (`reason` `superseded`): that attempt (4.11, FS-755).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub by: Option<String>,
}
kind!(Closed, "closed");

/// The intent of drome's own call to its notification channel (FS-222, FS-369): no attempt makes
/// it, and it names the question it notifies.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct NotifyIntent {
    pub call: String,
    pub by: String,
    pub node: String,
    pub question: String,
    pub target: Target,
    pub class: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub compensation: Option<Value>,
    pub secret: Option<Secret>,
    pub arguments: String,
}
kind!(NotifyIntent, "intent");

/// An attempt's output, handed over and stored, referenced by nothing that makes it readable:
/// publishing is the checker's, outside the unit (FS-83, FS-86).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Emitted {
    pub attempt: String,
    pub output: String,
}
kind!(Emitted, "emitted");

/// One check applied to an output (FS-84, FS-85, FS-88).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Check {
    pub attempt: String,
    /// The output's digest.
    pub artifact: String,
    /// Its name: `schema`, `verdict`, or the Check's.
    pub check: String,
    /// The digest of the schema; `1` for drome's verdict check; the Check's version.
    pub version: Value,
    /// `pass`, `fail`, `undecided` or `error`.
    pub result: String,
    /// The digest of what the check reported.
    pub detail: String,
    /// `drome`, or the Check's own unit: never the producer's.
    pub ran_in: String,
    /// For a fuse's check of a candidate: the candidate's digest, which `artifact` names too,
    /// and the fuse's attempt that ran it (FS-181).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub candidate: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub fuse: Option<String>,
    /// A Check run in a unit of its own: its kept streams, `{"stdout", "stderr"}` (1.16, FS-692).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub streams: Option<Value>,
    /// For `drome/json` on an agent's answer that was one fenced block: true, and the answer's
    /// digest as emitted; `artifact` is then its content (1.18, FS-762).
    #[serde(rename = "fenceRemoved", skip_serializing_if = "Option::is_none", default)]
    pub fence_removed: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub emitted: Option<String>,
}
kind!(Check, "check");

/// An output an attempt handed over that failed its contract or a Check (1.16, FS-694): readable
/// by its digest under the attempt's labels, as the failure's evidence, and never published or
/// read by a node.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Rejected {
    pub attempt: String,
    pub digest: String,
    pub reason: String,
}
kind!(Rejected, "rejected");

/// The one append that makes an output readable, with the checks that passed on it (FS-83,
/// FS-87).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Publication {
    pub attempt: String,
    pub node: String,
    pub artifact: String,
    /// The `seq` of each `check` record that passed.
    pub checks: Vec<i64>,
    /// The node's earlier output this one supersedes, when it differs (FS-138).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub supersedes: Option<String>,
    /// The output's labels, as published (2.5).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub labels: Option<Value>,
    /// For a declassify node's output: the labels drome computed (`from`), those it is published
    /// with (`to`), and the `seq` of the answer that allowed it (FS-166).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub declassified: Option<Value>,
    /// For a fanned-out node's candidate: the branch that produced it (FS-175).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub branch: Option<u64>,
    /// For a fuse's output: the `seq` of the `fused` record that decided it (3.2).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub fused: Option<Value>,
    /// For a named output, its name (2.6, FS-671); none for the node's final answer, which every
    /// reader of "the node's output" means.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub output: Option<String>,
    /// On the final answer's publication: the optional named outputs the attempt did not hand
    /// over, each absent (2.8, FS-698).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub absent: Option<Vec<String>>,
}
kind!(Publication, "publication");

/// Whether a publication's body is of its node's final answer, not of a named output (2.6).
pub fn is_answer(body: &Value) -> bool {
    body.get("output").is_none_or(Value::is_null)
}

/// A named output an attempt holds until it ends (2.6, FS-667 to FS-669): the latest publish of a
/// name replaces the earlier. Stored, referenced by nothing a reader may read, until the attempt's
/// outputs are published together (FS-671).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Held {
    pub attempt: String,
    pub name: String,
    pub artifact: String,
    pub bytes: u64,
}
kind!(Held, "held");

/// What a fuse decided, before anything is published (ARCHITECTURE.md, "The judge"): the
/// candidates of its round, with the results of their checks and whether they survived, the rule
/// it decided by, the ranking as applied, and the candidate emitted, if one was. `rule` is `one
/// survivor`, `judge` or `first pass`; or `rejected`, when the checks left no survivor and nothing
/// is emitted (FS-370, FS-371).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Fused {
    pub attempt: String,
    pub of: String,
    pub round: u64,
    pub mode: String,
    pub candidates: Vec<FusedCandidate>,
    pub rule: String,
    pub ranking: Option<Vec<Vec<String>>>,
    pub chosen: Option<String>,
    /// For a promotion (`rule` `promoted`, FS-202): the `seq` of the `fused` record whose ranking
    /// it follows, and the complaint's call that asked for it.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub from: Option<i64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub after: Option<String>,
}
kind!(Fused, "fused");

/// A losing candidate whose retention window has closed: its bytes are gone from the store, and
/// this record is what it resolves to (ARCHITECTURE.md, "Retention"; FS-200).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Retention {
    pub artifact: String,
    /// The attempt that published it.
    pub attempt: String,
    pub window_seconds: u64,
    /// When its window started, and when it was dropped, on the durable clock.
    pub from: String,
    pub dropped_at: String,
}
kind!(Retention, "retention");

/// One candidate as a fuse decided on it.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct FusedCandidate {
    pub artifact: String,
    pub branch: Option<u64>,
    pub attempt: Option<String>,
    pub checks: Vec<FusedCheck>,
    pub survived: bool,
    /// For a candidate whose digest an earlier round rejected: that round. Its checks are not
    /// run again, and are that round's (FS-371).
    #[serde(rename = "rejectedIn", skip_serializing_if = "Option::is_none", default)]
    pub rejected_in: Option<u64>,
}

/// One check's result on a candidate: its name, its version, its result and the digest of what
/// it reported.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct FusedCheck {
    pub check: String,
    pub version: Value,
    pub result: String,
    pub detail: String,
}

/// A model request, a tool call or a read a label check stopped (FS-160 to FS-164): the fence,
/// what it would have reached or read, and the labels the attempt had read.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Refused {
    pub attempt: String,
    /// `model`, `tool` or `read`.
    pub fence: String,
    pub what: String,
    pub labels: Value,
    /// Why a read was refused when no label refused it: `erased`, for an artifact an erasure
    /// removed while the attempt ran (6.5).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub reason: Option<String>,
}
kind!(Refused, "refused");

/// What an erasure reached of one job (6.5, FS-315): appended to the job's log, naming the
/// erasure, the artifacts of the job it removed and the detail of the job's calls it deleted, each
/// `{"call", "host"}`. No other record changes.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Erased {
    pub erasure: i64,
    pub principal: String,
    pub artifacts: Vec<String>,
    pub detail: Vec<Value>,
}
kind!(Erased, "erased");

/// A node's output replaced by a different one (FS-137, FS-138): appended with the publication
/// of `by`.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Supersession {
    pub node: String,
    /// The earlier output.
    pub artifact: String,
    /// The one that supersedes it.
    pub by: String,
    /// For a named output, its name: each is superseded on its own (2.6, FS-674).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub output: Option<String>,
}
kind!(Supersession, "supersession");

/// A node that read a superseded output, directly or through a chain of inputs (FS-139).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Stale {
    pub node: String,
    /// The `seq` of the `supersession` record that made it stale.
    pub supersession: i64,
}
kind!(Stale, "stale");

/// How a stale node was handled (FS-140, FS-141): its `policy` — `continue`, `discard` or
/// `re-derive` — and the `outcome`: `kept`, `withdrawn`, `rederived`, `unchanged`, `asked`, or
/// `no-input` for a node to re-derive one of whose inputs was withdrawn.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Staleness {
    pub node: String,
    pub policy: String,
    pub outcome: String,
}
kind!(Staleness, "staleness");

/// A node's output withdrawn under its `discard` policy: it has no current output, though the
/// artifact still resolves (FS-126, FS-140).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Withdrawn {
    pub node: String,
    pub artifact: String,
}
kind!(Withdrawn, "withdrawn");

/// The intent of an act of drome's own: the compensation of a stale effect's act, accepted by a
/// person (FS-145). An intent like any other, `by` drome, naming the node and the call it
/// compensates.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct DromeIntent {
    #[serde(flatten)]
    pub intent: Intent,
    pub by: String,
    pub node: String,
    pub compensates: String,
}
kind!(DromeIntent, "intent");

/// What became of an attempt's unit, where that is the fact a failure rests on (FS-91): it
/// `failed-to-start`, or its process `exited` of itself before the attempt ended.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct UnitEvent {
    pub attempt: String,
    pub unit: String,
    pub event: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub status: Option<u32>,
    pub reason: String,
}
kind!(UnitEvent, "unit");

/// A program's checkpoint, written to the store: what the node's next attempt starts with
/// (FS-113, FS-114).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Checkpoint {
    pub attempt: String,
    pub node: String,
    pub artifact: String,
}
kind!(Checkpoint, "checkpoint");

/// One input of a consumer made ready: the producer, and the digest of its published output,
/// which is its reference (FS-124). Nothing of its content (FS-127).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ReadyInput {
    pub from: String,
    pub artifact: String,
    /// The attempt that produced it; it is reused, never recomputed (FS-146, FS-147).
    #[serde(rename = "producedBy", skip_serializing_if = "Option::is_none", default)]
    pub produced_by: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub reused: Option<bool>,
    /// For an item of a Dataset the node reads, the Dataset, which `from` names too (2.5).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub dataset: Option<String>,
    /// For a fuse's candidate: the branch of the node it fuses, and the attempt that published
    /// it (3.1).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub branch: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub attempt: Option<String>,
    /// For the output of a node consulted before: marked as from an earlier round, and which
    /// (FS-240). Such inputs are pruned first (FS-241).
    #[serde(rename = "earlierRound", skip_serializing_if = "Option::is_none", default)]
    pub earlier_round: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub round: Option<u64>,
    /// For an import of the node's project: its name and the version read, `name@version`, which
    /// `from` names too (6.2).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub import: Option<String>,
    /// For an item of a Dataset, the version of it the job reads, pinned at its admission (7.1).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub version: Option<u64>,
    /// For a Model's weights, the version read, `name@version`, which `from` names too (7.4).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub model: Option<String>,
    /// For an item of a Dataset: its number, its path and the item it supersedes (5.21, FS-629),
    /// and the generation of the Dataset it is an item of (5.22, FS-637).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub item: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub path: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub supersedes: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub generation: Option<u64>,
    /// For a named output of `from`, its name (2.6, FS-672); none for its final answer.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub output: Option<String>,
}

impl ReadyInput {
    /// How a request names an item of a Dataset (5.21, FS-629): `<dataset> item <n> <path>`, with
    /// `supersedes <m>` after the path; the path left out when it has none. A named output is
    /// `<node>/<output>` (2.6, FS-672). Any other input is named by `from`.
    pub fn source(&self) -> String {
        if let Some(o) = &self.output {
            return format!("{}/{o}", self.from);
        }
        let (Some(ds), Some(n)) = (&self.dataset, self.item) else { return self.from.clone() };
        let mut out = format!("{ds} item {n}");
        if let Some(p) = &self.path {
            out.push(' ');
            out.push_str(p);
        }
        if let Some(s) = self.supersedes {
            out.push_str(&format!(" supersedes {s}"));
        }
        out
    }
}

/// One proposal a node carrying out another's proposals is given: the `proposed` record's call
/// id, its tool, and the digest of its arguments (ARCHITECTURE.md, "Carrying out a proposal").
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ReadyProposal {
    pub proposal: String,
    pub tool: String,
    pub arguments: String,
}

/// The record that makes a consumer ready: every input it declares, published (FS-134, FS-127);
/// for a node that carries out another's proposals, that node's output among them, and the
/// proposals of the attempt that published it (2.4).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Ready {
    pub node: String,
    pub inputs: Vec<ReadyInput>,
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub proposals: Vec<ReadyProposal>,
    /// The inputs that will never exist: an absent output, or the output of a skipped node, each
    /// as its producer, or `<producer>/<output>` for a named output (2.8, FS-699).
    #[serde(skip_serializing_if = "Vec::is_empty", default)]
    pub absent: Vec<String>,
}
kind!(Ready, "ready");

/// A change to an attempt's claim (ARCHITECTURE.md, "Runners, claims and leases"): a runner
/// claims it, renews its lease, or releases it as the attempt ends; or drome finds the lease
/// lapsed. `until` is the lease's end on the durable clock, for a claim or a renewal.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Lease {
    pub attempt: String,
    pub runner: String,
    pub generation: u64,
    /// `claim`, `renew`, `release` or `lapse`; or `give-back`, which leaves the claim held and
    /// holding nothing once its attempt's unit has ended (7.16).
    pub op: String,
    pub until: Option<String>,
    /// For a claim, the GPUs the attempt holds while its claim is live (FS-337, FS-352).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub gpus: Option<u64>,
    /// For a claim, everything the attempt holds while its claim is live: what it was given
    /// (7.3).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub resources: Option<Value>,
}
kind!(Lease, "lease");

impl Lease {
    /// What the log's `claim` column holds for a record appended under this claim: empty for a
    /// lapse, which drome appends itself.
    pub fn claim(&self) -> String {
        if self.op == "lapse" { String::new() } else { format!("{}/{}", self.attempt, self.generation) }
    }
}

/// One check of an acceptance contract on a result: its name, its exact version, what it found
/// (`pass`, `fail`, `undecided` or `error`) and the digest of what it reported (5.3).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct AcceptedCheck {
    pub check: String,
    pub version: u64,
    pub outcome: String,
    pub detail: String,
}

/// What a job's acceptance contract decided of its result (ARCHITECTURE.md, "When the contract
/// runs"): `accepted`, `rejected` or `left-to-person`. A person's answer appends a second one with
/// the same `result` (FS-259, FS-261). `attempt` is the attempt that published the result.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Acceptance {
    pub attempt: String,
    pub result: String,
    pub decision: String,
    pub checks: Vec<AcceptedCheck>,
    /// The judge's `{"outcome", "reason"}`, or null if none was asked.
    pub judge: Option<Value>,
    /// The question a result left to a person raised, or null.
    pub question: Option<String>,
    /// For a person's answer: who gave it, and what it said, as written.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub by: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub answer: Option<Value>,
    /// The digest of its written text, in the store (OQ-22, texts.rs).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub text: Option<String>,
}
kind!(Acceptance, "acceptance");

/// The job's result passed its acceptance contract: the job is discharged (FS-262).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Discharged {
    pub result: String,
}
kind!(Discharged, "discharged");

/// The job ended without its result passing its contract, for `reason`: `budget` (with what was
/// spent), `deadline`, or `acceptance-unanswered`, which names the question left unanswered
/// (FS-266, FS-357).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Abandoned {
    pub reason: String,
    pub question: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub spent: Option<f64>,
}
kind!(Abandoned, "abandoned");

/// The job can no longer produce its result: every path to it passes through `node`, which failed
/// with `class` (FS-268).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Failed {
    pub node: String,
    pub class: Option<String>,
    #[serde(default)]
    pub reason: String,
    /// The digest of its written text, in the store (OQ-22, texts.rs).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub text: Option<String>,
}
kind!(Failed, "failed");

/// What drome chose where a declaration left a value open, with the inputs and the rule that made
/// the choice (FS-271).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Choice {
    pub node: String,
    pub field: String,
    pub value: u64,
    pub rule: String,
    pub inputs: Value,
}
kind!(Choice, "choice");

/// A person accepted an amendment to the job's contract: from the digest of the contract it was to
/// the digest of the one it is, on whose question, by whom (FS-261). `resolved` is what the new
/// contract's checks and judge resolved to.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ContractAmended {
    pub from: String,
    pub to: String,
    pub question: String,
    pub by: String,
    pub resolved: Value,
}
kind!(ContractAmended, "contract-amended");

/// An attempt that could not be claimed because its resources are not free, appended once, when it
/// first could not be (FS-337): what it wants, as its node declares it, and what was free then
/// (7.3, replacing 4.1's `on`).
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Waiting {
    pub attempt: String,
    pub resources: Value,
    pub free: Value,
}
kind!(Waiting, "waiting");

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn bodies_carry_the_names_the_tests_read() {
        let r = Catalogue {
            call: "c".into(),
            reference: "detail/j/c.jsonl".into(),
            digest: "d".into(),
            host: "h".into(),
            labels: json!({}),
        }
        .record();
        assert_eq!(r.kind, "catalogue");
        assert_eq!(r.body["ref"], "detail/j/c.jsonl");
        let q = Question {
            question: "q".into(),
            node: "n".into(),
            addressed_to: "person".into(),
            raised_by: "unknown".into(),
            needed: String::new(),
            why: String::new(),
            options: vec![],
            waiting: vec![],
            route: vec![],
            deadline: None,
            on_expiry: None,
            default: None,
            names: Some(Names::of("c", Some("t".into()), None)),
            attempt: None,
            from: None,
            labels: None,
            text: None,
        }
        .record();
        assert_eq!(q.body["addressedTo"], "person");
        assert_eq!(q.body["names"], json!({"call": "c", "tool": "t"}));
        let a = AttemptEnded {
            attempt: "a".into(),
            outcome: "success".into(),
            class: None,
            class_source: None,
            evidence: vec![],
            ..Default::default()
        }
        .record();
        assert!(a.body.get("class").is_none());
        assert!(a.body.get("evidenceRecords").is_none());
    }

    #[test]
    fn a_ready_record_lists_proposals_only_when_it_has_some() {
        let plain = Ready { node: "n1".into(), inputs: vec![], proposals: vec![], absent: vec![] }.record();
        assert!(plain.body.get("proposals").is_none());
        let p = ReadyProposal { proposal: "a1-c1".into(), tool: "probe-acts".into(), arguments: "d".into() };
        let r = Ready { node: "n1".into(), inputs: vec![], proposals: vec![p], absent: vec![] }.record();
        assert_eq!(r.body["proposals"], json!([{"proposal": "a1-c1", "tool": "probe-acts", "arguments": "d"}]));
        let back: Ready = read(&crate::canon::to_string(&r.body)).unwrap();
        assert_eq!(back.proposals[0].proposal, "a1-c1");
        // Records of earlier areas read back with none.
        let old: Ready = read(r#"{"node": "n1", "inputs": []}"#).unwrap();
        assert!(old.proposals.is_empty());
    }

    #[test]
    fn a_body_reads_back_as_its_kind() {
        let r = Read::of("a", "d", "call-output").record();
        assert!(r.body.get("producedBy").is_none());
        assert_eq!(r.body["as"], "call-output");
        let back: Read = read(&crate::canon::to_string(&r.body)).unwrap();
        assert_eq!(back.read_as, "call-output");
    }

    #[test]
    fn an_identity_names_the_version_of_each_layer_and_null_for_no_project_layer() {
        let id = Identity { policy_version: "p@2".into(), ..Default::default() };
        let body = serde_json::to_value(&id).unwrap();
        assert_eq!(body["policyVersion"], "p@2");
        assert_eq!(body["projectPolicyVersion"], Value::Null);
        let old: Identity = serde_json::from_value(json!({"job": "j", "jobVersion": 1, "node": "n", "attempt": "a", "policyVersion": "base@1"})).unwrap();
        assert_eq!(old.project_policy_version, None);
        assert_eq!(old.owner_policy_version, None);
        assert_eq!(body["ownerPolicyVersion"], Value::Null);
    }

    #[test]
    fn an_admitted_record_holds_the_versions_in_force_and_one_from_before_reads_as_the_base() {
        let old: Admitted = serde_json::from_value(json!({"declaration": "d", "name": "j", "version": 1, "nodes": [], "policy": "base@1"})).unwrap();
        assert_eq!(old.policies, Policies { owner: None, project: None, job: "base@1".into() });
        let rec = Admitted { policies: Policies { owner: Some("owner@2".into()), project: Some("proj@3".into()), job: "p@1".into() }, ..old }.record();
        assert_eq!(rec.body["policies"], json!({"owner": "owner@2", "project": "proj@3", "job": "p@1"}));
        // A record from before batch fixes-20 held the job's policy under `owner` (FS-964).
        let before: Policies = serde_json::from_value(json!({"owner": "p@1", "project": "proj@3"})).unwrap();
        assert_eq!(before, Policies { owner: None, project: Some("proj@3".into()), job: "p@1".into() });
        let after: Policies = serde_json::from_value(rec.body["policies"].clone()).unwrap();
        assert_eq!(after.owner.as_deref(), Some("owner@2"));
    }

    #[test]
    fn a_reapplied_record_names_both_declarations_and_who_and_what_changed() {
        let changes = json!({"added": ["n4"], "cancelled": [], "rederived": ["n1"], "stale": ["n2"], "next": []});
        let rec = Reapplied { from: "a".repeat(64), to: "b".repeat(64), by: "person-1".into(), changes: changes.clone(), resolved: json!({}) }.record();
        assert_eq!(rec.kind, "reapplied");
        assert_eq!(rec.body["from"], "a".repeat(64));
        assert_eq!(rec.body["by"], "person-1");
        assert_eq!(rec.body["changes"], changes);
        let back: Reapplied = read(&crate::canon::to_string(&rec.body)).unwrap();
        assert_eq!(back.to, "b".repeat(64));
    }

    #[test]
    fn an_admitted_record_names_its_project_and_one_from_before_names_none() {
        let old: Admitted = serde_json::from_value(json!({"declaration": "d", "name": "j", "version": 1, "nodes": []})).unwrap();
        assert_eq!(old.project, None);
        assert!(old.clone().record().body.get("project").is_none());
        assert_eq!(Admitted { project: Some("other".into()), ..old }.record().body["project"], "other");
    }

    #[test]
    fn an_acceptance_record_names_what_the_tests_read() {
        let detail = "d".repeat(64);
        let a = Acceptance {
            attempt: "j-a1".into(),
            result: "r".repeat(64),
            decision: "left-to-person".into(),
            checks: vec![AcceptedCheck { check: "chk-accept".into(), version: 2, outcome: "undecided".into(), detail: detail.clone() }],
            judge: Some(json!({"outcome": "abstain", "reason": "unsure"})),
            question: Some("j-a1-accept".into()),
            by: None,
            answer: None,
            text: None,
        }
        .record();
        assert_eq!(a.kind, "acceptance");
        assert_eq!(a.body["checks"], json!([{"check": "chk-accept", "version": 2, "outcome": "undecided", "detail": detail}]));
        assert_eq!(a.body["judge"], json!({"outcome": "abstain", "reason": "unsure"}));
        assert!(a.body.get("by").is_none() && a.body.get("answer").is_none());
        // No judge asked and no question raised are null, never absent.
        let none = Acceptance { judge: None, question: None, decision: "accepted".into(), ..serde_json::from_value(a.body.clone()).unwrap() }.record();
        assert_eq!((&none.body["judge"], &none.body["question"]), (&Value::Null, &Value::Null));
        assert_eq!(Discharged { result: "r".into() }.record().body, json!({"result": "r"}));
        assert_eq!(
            Abandoned { reason: "acceptance-unanswered".into(), question: Some("q".into()), spent: None }.record().body,
            json!({"reason": "acceptance-unanswered", "question": "q"})
        );
        let amended = ContractAmended { from: "f".into(), to: "t".into(), question: "q".into(), by: "person-1".into(), resolved: json!({"checks": [], "judge": null}) };
        assert_eq!(amended.record().body["by"], "person-1");
    }

    #[test]
    fn an_admitted_record_names_the_digest_of_the_contract_when_it_has_one() {
        let old: Admitted = serde_json::from_value(json!({"declaration": "d", "name": "j", "version": 1, "nodes": []})).unwrap();
        assert!(old.accepts.is_none() && old.record().body.get("accepts").is_none());
        let rec = Admitted { accepts: Some("a".repeat(64)), acceptance: Some(json!({"checks": ["c@1"], "judge": null})), ..old }.record();
        assert_eq!(rec.body["accepts"], "a".repeat(64));
        assert_eq!(rec.body["acceptance"]["checks"], json!(["c@1"]));
    }

    #[test]
    fn an_image_fetch_names_what_the_log_compares_a_connection_with() {
        let r = ImageFetch { attempt: "a".into(), image: "h:1/r:t".into(), host: "h:1".into(), digest: "sha256:x".into() }.record();
        assert_eq!(r.kind, "image-fetch");
        assert_eq!(r.body, json!({"attempt": "a", "image": "h:1/r:t", "host": "h:1", "digest": "sha256:x"}));
    }

    #[test]
    fn a_settlement_of_an_earlier_run_has_no_tokens() {
        let old: Settlement = serde_json::from_value(json!({"call": "c1", "output": "o", "costUsd": 0.01})).unwrap();
        assert_eq!((old.tokens_in, old.tokens_out), (None, None));
        let new = Settlement { tokens_in: Some(7), tokens_out: Some(2), ..Settlement::of("c1", "o".into()) };
        let body = serde_json::to_value(&new).unwrap();
        assert_eq!((body["tokensIn"].clone(), body["tokensOut"].clone()), (json!(7), json!(2)));
    }
}
