// SPDX-License-Identifier: Apache-2.0

//! Admission, as far as areas 1.1 to 4.1 need it (ARCHITECTURE.md, "drome's API, from area 1.1"):
//! every manifest is validated against SCHEMA.yaml itself, compiled into drome so the service and
//! the specs cannot disagree; what the schema cannot check — references, the result node — is
//! checked here; and an option whose area is not built is refused, naming it, never ignored
//! ("What a manifest may carry early").
use std::collections::BTreeSet;

use serde_json::{Value, json};

use crate::stopper::deadline_at;
use crate::canon;
use crate::context;
use crate::db::Db;
use crate::records::{Admitted, AdmittedNode, Kind, ModelInput, NodeState, Policies, Record, base_policy};

/// The areas this build enforces. `GET /v0/build` names them.
pub const AREAS_BUILT: &[&str] = &["1.1", "1.2", "1.3", "1.4", "1.5", "1.6", "1.7", "1.8", "1.9", "1.10", "1.11", "1.12", "1.13", "1.14", "1.15", "1.16", "1.17", "1.18", "2.1", "2.2", "2.3", "2.4", "2.5", "2.6", "2.7", "2.8", "3.1", "3.2", "3.3", "3.4", "3.5", "4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "4.7", "4.8", "4.9", "4.10", "4.11", "5.1", "5.2", "5.3", "5.4", "5.5", "5.6", "5.7", "5.8", "5.9", "5.10", "5.11", "5.12", "5.13", "5.14", "5.15", "5.16", "5.17", "5.18", "5.19", "5.20", "5.21", "5.22", "5.23", "5.24", "5.25", "5.26", "5.27", "6.1", "6.2", "6.3", "6.4", "6.5", "7.1", "7.2", "7.3", "7.4", "7.5", "7.6", "7.7", "7.8", "7.9", "7.10", "7.11", "7.12", "7.13", "7.14", "7.15", "7.16", "8.1", "8.2", "8.3", "8.4", "9.1", "9.2", "9.3", "9.4", "10.1", "10.2", "10.3", "10.4", "10.5", "10.6", "10.7", "10.8", "10.9", "10.10", "10.11", "5.28", "5.29", "5.30", "5.31", "5.32", "10.12", "11.1", "11.2", "11.3", "11.4", "11.5", "11.6", "12.1", "12.2"];

const SCHEMA: &str = include_str!("../../../../specs/SCHEMA.yaml");

/// Optional fields a manifest may carry in the areas built, by where they sit. Required fields
/// are accepted in every area; anything optional that is not listed is refused.
const ALLOWED: &[(&str, &[&str])] = &[
    ("metadata", &["name", "version", "project"]),
    // A Project, as area 6.1 builds one: its members, its policy, its budget and where its detail
    // logs live; and from area 6.2 the projects whose exports it accepts (FS-361).
    ("Project", &["members", "policy", "budget", "storage", "acceptsExportsFrom"]),
    // A tool's `source`: the labels of its results (FS-157).
    // And from area 6.2, a tool or a model marked as from outside the trust boundary (FS-307).
    ("Tool", &["calls", "endpoint", "sandbox", "class",
 "idempotencyKey", "compensation", "riskClass", "targetArg", "credential", "timeoutSeconds", "source", "outside", "description", "parameters", "ssh", "vm",
        // From area 10.3, a server drome starts, what its unit gets, and how long its run may last (FS-773, FS-779).
        "server", "resources", "maxRunSeconds"]),
    // From area 6.3, a Model's credential and what its server supports for keeping caches apart (FS-309).
    // From area 7.2, the weights a registered Model was made from, which the owner names again in
    // the version that serves them (FS-334). From area 1.6, what its endpoint is asked for (FS-414).
    // From fixes-7, whether its server serves tool calls (FS-510).
    // From area 3.5, how many requests its server takes at once (FS-701).
    // From fixes-18, the field its endpoint takes a response limit under (FS-945).
    ("Model", &["model", "endpoint", "contextWindow", "price", "timeoutSeconds", "outside", "credential", "cache", "weights", "toolCalls", "claudeCode", "concurrency", "responseLimit"]),
    // A policy, as far as areas 1.2 and 1.3 enforce one: the isolation it requires (FS-53), who
    // answers its approvals (ARCHITECTURE.md, "Answering an approval"), the lease within which
    // a dead unit is found (FS-119), what enters a node's context (FS-67, FS-72, FS-78), from
    // area 1.5, how its nodes recover (FS-110, FS-117, FS-118), from area 2.5, where content of
    // each confidentiality may go and the use restrictions it names (FS-155, FS-160, FS-162), and
    // from area 3.1, the greatest width its nodes may declare (FS-174), from area 3.2 how long
    // a fuse's losing candidates stay readable, recorded and enforced from area 3.4 (FS-199), and
    // from area 4.1 how long an attempt waits for its resources, for nodes that declare no wait
    // (FS-338), and from area 4.2 who may read its questions (FS-221), the risk classes it
    // reserves for a person (FS-215), where a person is notified (FS-354), and its questions'
    // deadline, expiry action and time with the scheduling agent (FS-209, FS-213), and from area
    // 5.2 how its changes reach running jobs and the base policy's rules it keeps (FS-253, FS-256),
    // and from area 9.2 how long a member's `drome_wait` may wait (FS-460).
    (
        "Policy",
        &[
            "description", "isolation", "approvers", "leaseSeconds", "context", "blockLimit", "loopThreshold", "recovery", "placement",
            "useRestrictions", "maxWidth", "candidateRetentionSeconds", "resourceWaitSeconds", "readers", "reservedForPerson", "notify",
            "questions", "mode", "baseRules", "adoption", "maxResources", "agora", "sessionResponses",
        ],
    ),
    // A Dataset, as area 2.5 builds one: its labels. Its versions are a series, which imports and
    // appends add to (7.1), never its declaration.
    ("Dataset", &["labels"]),
    ("Secret", &["value"]),
    ("Skill", &["text"]),
    // A Check, as far as areas 1.4 to 3.3 run one: how it is run, what it measures of itself
    // (FS-189, FS-194 to FS-196), and whether it is flagged as having passed wrong work (FS-197).
    // From area 7.3, the resources its unit is given, as a program node's are.
    // From area 7.9, the cases it judges and who judges them (FS-710, FS-713).
    // From area 12.1, the call of a Tool that judges in place of a program (FS-947).
    ("Check", &["runs", "call", "falsePositiveRate", "validatedCandidates", "flagged", "resources", "cases", "judge"]),
    // A Schedule, as area 5.8 builds one: when it fires, the job each firing admits, and what it does
    // about overlap, missed firings and a period's spend.
    ("Schedule", &["trigger", "job", "overlap", "missed", "budget"]),
    // A job may name a Template and its parameters (8.2), and is made from it before it is read.
    ("Job", &["nodes", "accepts", "budget", "result", "policy", "objective", "template", "params"]),
    // A Template, as area 8.2 builds one: what it is for, its parameters, and the job it makes.
    ("Template", &["description", "params", "job"]),
    // A Conversation, as area 9.1 builds one: what it is for, and the labels every message carries.
    // From area 10.10, the agora that holds it and drome's credential there (FS-824); from area
    // 10.11, whether that agora is outside the owner's custody (FS-834).
    ("Conversation", &["description", "labels", "endpoint", "credential", "outside"]),
    // A Role, as area 8.1 builds one: what it is for, and what a node naming it takes from it.
    ("Role", &["description", "instructions", "skills", "model", "tools", "proposes", "approval", "output", "context", "recovery", "budget"]),
    (
        "node",
        &[
            "name", "executes", "model", "tools", "output", "instructions", "task", "touches", "program", "proposes", "approval",
            "skills", "context", "graphRole", "recovery", "budget", "checkpoint", "inputs",
            "staleness", "carriesOut", "declassifyTo", "width", "attemptModels", "fuse", "resources", "questions", "resolver", "grows",
            "exportsTo", "appendsTo", "registers", "role", "agora", "outputs", "requests",
            // From area 10.3, what the unit of each call it makes of a started Tool gets (FS-836).
            "toolResources",
        ],
    ),
    // A program node's resources: its GPUs and how long it waits for them (4.1), and from area 7.3
    // its processors, memory, run time and kind of GPU.
    ("resources", &["cpus", "memoryMiB", "diskMiB", "gpus", "gpuKind", "maxRunSeconds", "maxWaitSeconds"]),
    // A fuse, as area 3.2 builds one: what it fuses, how, its checks and its judge.
    ("fuse", &["of", "mode", "judge", "checks"]),
    // An input, as areas 2.1, 2.2 and 2.5 build one: another node's output, and the type it
    // expects of it (FS-132); or a Dataset's items; and from area 6.2 an import (FS-306).
    // From area 7.4, a Model version's weights (FS-546). From area 2.6, a named output of the node
    // it reads (FS-672).
    // From fixes-13, which of a Dataset's items it is given (FS-691).
    ("input", &["from", "type", "dataset", "import", "model", "output", "items"]),
];

/// Where an option not yet built is built, for the reason given when it is refused.
const BUILT_IN: &[(&str, &str)] = &[
    ("acceptsExportsFrom", "6.2"),
    ("outside", "6.2"),
    ("source", "2.5"),
    ("weights", "7.2"),
    ("declassify-role", "2.5"),
    ("grows", "4.4"),
    ("width", "3.1"),
    ("attemptModels", "3.1"),
    ("dataset", "2.5"),
    ("import", "6.2"),
    ("staleness", "2.3"),
    ("appendsTo", "7.1"),
    ("registers", "7.2"),
    ("resources", "7.3"),
    ("exportsTo", "6.2"),
    ("declassifyTo", "2.5"),
    ("budget", "5.4"),
    ("resourceWaitSeconds", "7.3"),
    ("adoption", "7.2"),
    ("maxResources", "7.3"),
    ("cpus", "7.3"),
    ("memoryMiB", "7.3"),
    ("diskMiB", "7.3"),
    ("gpuKind", "7.3"),
    ("maxRunSeconds", "7.3"),
    ("maxWidth", "3.1"),
    ("candidateRetentionSeconds", "3.4"),
    ("useRestrictions", "2.5"),
];

pub struct Admission {
    schema: jsonschema::Validator,
    /// The schema's `toolTemplate`: what a tool brings as its manifest (11.2, T-15).
    template: jsonschema::Validator,
}

/// What admission answers for one object, as `POST /v0/apply` lists it.
#[derive(Debug)]
pub struct Answer {
    pub kind: String,
    pub name: String,
    pub version: Option<u64>,
    pub outcome: &'static str,
    pub job: Option<String>,
    pub reasons: Vec<String>,
    /// What a re-application changed, or a dry run of one would (5.5).
    pub changes: Option<Value>,
    /// Fields of its own a kind's answer adds: a Model's `window`, `warnings` and `windowRead`
    /// (1.12), or a refusal's details.
    pub extra: Option<Value>,
}

impl Answer {
    pub fn to_json(&self) -> Value {
        let mut v = json!({
            "kind": self.kind, "name": self.name, "version": self.version,
            "outcome": self.outcome, "reasons": reasons_json(&self.reasons),
        });
        if let Some(job) = &self.job {
            v["job"] = json!(job);
        }
        if let Some(changes) = &self.changes {
            v["changes"] = changes.clone();
        }
        if let Some(Value::Object(extra)) = &self.extra {
            for (k, x) in extra {
                v[k] = x.clone();
            }
        }
        v
    }
}

/// Reasons as an answer lists them: each a string, but one written as a JSON object, which names
/// what it is about as values — such as `output-declaration`'s `{"code", "node", "output",
/// "reason"}` (2.6) — as that object.
pub fn reasons_json(reasons: &[String]) -> Value {
    Value::Array(
        reasons
            .iter()
            .map(|r| match r.starts_with('{').then(|| serde_json::from_str::<Value>(r).ok()).flatten() {
                Some(o @ Value::Object(_)) => o,
                _ => Value::String(r.clone()),
            })
            .collect(),
    )
}

/// An admitted job: its id, the records that admit it, and each node as resolved from its Role,
/// which the caller stores before the records name it (8.1).
pub struct AdmittedJob {
    pub id: String,
    pub records: Vec<Record>,
    pub resolved: Vec<crate::roles::Resolution>,
}

impl Admission {
    pub fn new() -> Admission {
        let schema: Value = serde_yaml::from_str(SCHEMA).expect("SCHEMA.yaml is YAML");
        let template = json!({"$schema": schema["$schema"], "$defs": schema["$defs"], "$ref": "#/$defs/toolTemplate"});
        let template = jsonschema::validator_for(&template).expect("SCHEMA.yaml's toolTemplate is a JSON Schema");
        let schema = jsonschema::validator_for(&schema).expect("SCHEMA.yaml is a JSON Schema");
        Admission { schema, template }
    }

    /// Every reason a tool's template does not validate against the schema's `toolTemplate`.
    pub fn template_reasons(&self, doc: &Value) -> Vec<String> {
        self.template
            .iter_errors(doc)
            .map(|e| {
                let at = e.instance_path.to_string();
                format!("{}: {e}", if at.is_empty() { "/".to_string() } else { at })
            })
            .collect()
    }

    /// Every reason the manifest does not validate against SCHEMA.yaml.
    pub fn schema_reasons(&self, manifest: &Value) -> Vec<String> {
        self.schema
            .iter_errors(manifest)
            .map(|e| {
                let at = e.instance_path.to_string();
                format!("{}: {e}", if at.is_empty() { "/".to_string() } else { at })
            })
            .collect()
    }

    /// `schema_reasons`, a required field missing under `under` named in its path, as
    /// `/spec/job/budget` for a Schedule's job with no budget (5.13, FS-489).
    pub fn schema_reasons_naming(&self, manifest: &Value, under: &str) -> Vec<String> {
        self.schema
            .iter_errors(manifest)
            .map(|e| {
                let mut at = e.instance_path.to_string();
                if let (true, jsonschema::error::ValidationErrorKind::Required { property }) = (at.starts_with(under), &e.kind) {
                    at = format!("{at}/{}", property.as_str().map(str::to_string).unwrap_or_else(|| property.to_string()));
                }
                format!("{}: {e}", if at.is_empty() { "/".to_string() } else { at })
            })
            .collect()
    }
}

impl Default for Admission {
    fn default() -> Self {
        Admission::new()
    }
}

/// The manifests in a request body: a YAML stream of documents, each an object or a list of
/// them. JSON is YAML, so a JSON object or array is read the same way.
pub fn parse_manifests(body: &[u8]) -> Result<Vec<Value>, String> {
    let text = std::str::from_utf8(body).map_err(|_| "the body is not UTF-8".to_string())?;
    let mut out = Vec::new();
    for doc in serde_yaml::Deserializer::from_str(text) {
        let v: Value = serde::Deserialize::deserialize(doc).map_err(|e| format!("the body is neither YAML nor JSON: {e}"))?;
        match v {
            Value::Null => {}
            Value::Array(items) => out.extend(items),
            other => out.push(other),
        }
    }
    if out.is_empty() {
        return Err("the body holds no manifest".into());
    }
    Ok(out)
}

fn allowed(place: &str) -> &'static [&'static str] {
    ALLOWED.iter().find(|(p, _)| *p == place).map(|(_, f)| *f).unwrap_or(&[])
}

fn not_built(path: &str, field: &str) -> String {
    let area = BUILT_IN.iter().find(|(f, _)| *f == field).map(|(_, a)| *a);
    match area {
        Some(a) => format!("{path}: not built yet: area {a} enforces it, and this drome builds areas {}", AREAS_BUILT.join(", ")),
        None => format!("{path}: not built yet: this drome builds areas {}", AREAS_BUILT.join(", ")),
    }
}

/// SCHEMA.yaml's manifest kinds, every one of which this drome admits.
pub const MANIFEST_KINDS: &[&str] = &["Job", "Tool", "Model", "Policy", "Secret", "Skill", "Check", "Dataset", "Schedule", "Project", "Role", "Template", "Conversation"];

/// Every option the manifest carries whose area is not built.
pub fn early_reasons(m: &Value) -> Vec<String> {
    let mut out = Vec::new();
    let kind = m["kind"].as_str().unwrap_or_default();
    if !MANIFEST_KINDS.contains(&kind) {
        return vec![format!("/kind: {kind} is not built yet: this drome admits Job, Tool, Model, Policy, Secret, Skill, Check, Dataset, Schedule, Project, Role, Template and Conversation")];
    }
    let unlisted = |obj: &Value, place: &str, path: &str| -> Vec<String> {
        let keys = obj.as_object().into_iter().flat_map(|m| m.keys());
        keys.filter(|k| !allowed(place).contains(&k.as_str())).map(|k| not_built(&format!("{path}/{k}"), k)).collect()
    };
    out.extend(unlisted(&m["metadata"], "metadata", "/metadata"));
    out.extend(unlisted(&m["spec"], kind, "/spec"));
    if kind == "Job" {
        for (i, node) in m["spec"]["nodes"].as_array().into_iter().flatten().enumerate() {
            out.extend(unlisted(node, "node", &format!("/spec/nodes/{i}")));
            for (j, input) in node["inputs"].as_array().into_iter().flatten().enumerate() {
                out.extend(unlisted(input, "input", &format!("/spec/nodes/{i}/inputs/{j}")));
            }
            out.extend(unlisted(&node["fuse"], "fuse", &format!("/spec/nodes/{i}/fuse")));
            out.extend(unlisted(&node["resources"], "resources", &format!("/spec/nodes/{i}/resources")));
        }
    }
    out
}

/// A reference's name and version, `name` or `name@version`, whatever project it is qualified by:
/// what is resolved reads the project with `parse_qref`.
pub fn parse_ref(r: &str) -> Result<(String, Option<u64>), String> {
    let r = match r.split_once('/') {
        Some((p, rest)) if !p.is_empty() && !rest.is_empty() && !rest.contains('/') => rest,
        Some(_) => return Err(format!("{r}: not a reference")),
        None => r,
    };
    match r.split_once('@') {
        Some((name, v)) => Ok((name.to_string(), Some(v.parse().map_err(|_| format!("{r}: bad version"))?))),
        None => Ok((r.to_string(), None)),
    }
}

/// A reference, `name`, `name@version` or `project/name[@version]`: the project it names, if it
/// names one, its name and its version.
pub fn parse_qref(r: &str) -> Result<(Option<String>, String, Option<u64>), String> {
    let project = r.split_once('/').map(|(p, _)| p.to_string());
    let (name, version) = parse_ref(r)?;
    Ok((project, name, version))
}

/// A Tool's class, as its manifest declares it; none is `acts` (FS-26).
pub fn tool_class(spec: &Value) -> String {
    spec["class"].as_str().unwrap_or("acts").to_string()
}

/// The argument a Tool's call names its target in (FS-39): `host` for drome's ssh Tool, whatever
/// its manifest says (1.14, FS-654); else its `targetArg`.
pub fn target_arg(spec: &Value) -> Option<&str> {
    if crate::definitions::is_ssh(spec) { Some("host") } else { spec["targetArg"].as_str() }
}

/// What admission knows of the host drome runs units on (4.1): drome runs them on one host until
/// section 6.
#[derive(Clone, Debug, Default)]
pub struct Host {
    /// What it offers (4.1, 7.3).
    pub inventory: crate::resources::Inventory,
    /// The base policy's notification channel, which drome is started with (FS-354).
    pub notify: Option<String>,
    /// The base policy's question deadline and expiry action, which drome is started with (FS-225).
    pub questions: Option<Value>,
}

/// What admission refuses of a node's questions (FS-225): a node that declares no deadline and
/// expiry action, under a policy that declares none, on a drome started with none for the base
/// policy, so that no question would be created with a deadline (FS-224). Each reason names the
/// node and `questions`.
pub fn question_reasons(nodes: &[Value], policy: &Value, host: &Host) -> Vec<String> {
    let declares = |q: &Value| q["deadlineSeconds"].as_u64().is_some() && q["onExpiry"].is_string();
    // An expiry that answers `retry` could ask again for ever: a `no-placement` question's default
    // is never `retry` (ARCHITECTURE.md, "Before every attempt").
    let retries = |q: &Value| q["onExpiry"] == "default" && q["default"] == "retry";
    let mut out = Vec::new();
    if retries(&policy["questions"]) {
        out.push("/spec/policy: the policy's questions default to retry on expiry, which could ask again for ever".to_string());
    }
    for (i, node) in nodes.iter().enumerate().filter(|(_, n)| retries(&n["questions"])) {
        let name = node["name"].as_str().unwrap_or_default();
        out.push(format!("/spec/nodes/{i}/questions/default: {name}'s questions default to retry on expiry, which could ask again for ever"));
    }
    if declares(&policy["questions"]) || host.questions.as_ref().is_some_and(declares) {
        return out;
    }
    for (i, node) in nodes.iter().enumerate() {
        if !declares(&node["questions"]) {
            let name = node["name"].as_str().unwrap_or_default();
            out.push(format!(
                "/spec/nodes/{i}/questions: {name} declares no question deadline and expiry action, its policy declares none,                  and drome is started with none for the base policy: its questions would never expire"
            ));
        }
    }
    out
}

/// What admission refuses of a node's resolver (FS-214): one whose inputs, instructions and
/// granted tools all equal the node's, once those it omits are taken from the node, whatever its
/// model. Each reason names the node and `resolver`.
pub fn resolver_reasons(nodes: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        let r = &node["resolver"];
        if !r.is_object() {
            continue;
        }
        let name = node["name"].as_str().unwrap_or_default();
        let or_none = |v: &Value| if v.is_null() { json!([]) } else { v.clone() };
        let same_inputs = r.get("inputs").is_none_or(|x| or_none(x) == or_none(&node["inputs"]));
        let same_instructions = r.get("instructions").is_none_or(|x| *x == node["instructions"]);
        let names = |v: &Value| -> BTreeSet<String> {
            v.as_array().into_iter().flatten().filter_map(Value::as_str).map(|t| t.split('@').next().unwrap_or(t).to_string()).collect()
        };
        let same_tools = r.get("tools").is_none_or(|x| names(x) == names(&node["tools"]));
        if same_inputs && same_instructions && same_tools {
            out.push(format!(
                "/spec/nodes/{i}/resolver: the resolver of {name} has the inputs, the instructions and the granted tools of {name}: \
                 a resolver differs from what it resolves in context or authority, and a model alone is not enough"
            ));
        }
    }
    out
}

/// What a policy sets of the base policy's rules, each looser than the base policy's, as a reason
/// naming the field and the rule it breaks (ARCHITECTURE.md, "The base policy's rules in a policy";
/// FS-253). A policy may tighten any of them and relax none.
pub fn base_rule_reasons(spec: &Value) -> Vec<String> {
    let rules = &spec["baseRules"];
    let mut out = Vec::new();
    if let Some(v) = rules["unlabelledArtifacts"].as_str().filter(|v| *v != "strictest") {
        out.push(format!(
            "baseRules.unlabelledArtifacts: {v} relaxes the base policy's rule \"an artifact nothing has labelled has the strictest labels\" (FS-155)"
        ));
    }
    if let Some(list) = rules["reservedClasses"].as_array() {
        let left_out: Vec<&str> = crate::questions::RESERVED.iter().copied().filter(|c| !list.iter().any(|l| l.as_str() == Some(c))).collect();
        if !left_out.is_empty() {
            out.push(format!(
                "baseRules.reservedClasses: leaving out {} relaxes the base policy's rule \"delete, spend and send-outside are reserved for a person\" (FS-216)",
                left_out.join(", ")
            ));
        }
    }
    if let Some(v) = rules["egress"].as_str().filter(|v| *v != "task-only") {
        out.push(format!(
            "baseRules.egress: {v} relaxes the base policy's rule \"nothing leaves drome but a job's recorded calls\" (FS-252)"
        ));
    }
    out
}

/// A node's resources against the host and its policy (ARCHITECTURE.md, "drome's API, from area
/// 7.3", "Admission"): a program node alone declares any; each above the policy's `maxResources`
/// is refused, `resources-over-policy`, and each beyond what the host offers, `no-host-offers`
/// (FS-336); resources with no wait from the node or its policy, `no-resource-wait` (FS-338).
fn resource_reasons(i: usize, node: &Value, policy: &Value, host: &Host) -> Vec<String> {
    let resources = &node["resources"];
    if resources.is_null() {
        return vec![];
    }
    let name = node["name"].as_str().unwrap_or_default();
    if node["executes"] != "program" {
        return vec![format!("/spec/nodes/{i}/resources: {name} is not a program node, and only a program node declares resources")];
    }
    crate::resources::admission_reasons(&format!("/spec/nodes/{i}/resources"), name, resources, policy, &host.inventory)
}

/// The resources of every Check the job names — a contract's, a fuse's, its acceptance contract's,
/// an adoption case's — against the same rules as a node's, each Check's wait coming from the job's
/// policy (7.3). A reference that does not resolve is refused where it is named.
fn check_resource_reasons(db: &Db, project: &str, spec: &Value, policy: &Value, host: &Host) -> Vec<String> {
    let mut named: Vec<(String, String)> = Vec::new();
    for (i, node) in spec["nodes"].as_array().into_iter().flatten().enumerate() {
        for field in ["invariants", "checks"] {
            for (j, c) in node["output"][field].as_array().into_iter().flatten().enumerate() {
                named.push((format!("/spec/nodes/{i}/output/{field}/{j}"), c.as_str().unwrap_or_default().into()));
            }
        }
        for (j, c) in fuse_checks_of(node).iter().enumerate() {
            named.push((format!("/spec/nodes/{i}/fuse/checks/{j}"), c.to_string()));
        }
    }
    for (j, c) in spec["accepts"]["checks"].as_array().into_iter().flatten().enumerate() {
        named.push((format!("/spec/accepts/checks/{j}"), c.as_str().unwrap_or_default().into()));
    }
    for (e, entry) in policy["adoption"].as_array().into_iter().flatten().enumerate() {
        for (k, case) in entry["cases"].as_array().into_iter().flatten().enumerate() {
            named.push((format!("/spec/policy: adoption/{e}/cases/{k}"), case["check"].as_str().unwrap_or_default().into()));
        }
    }
    let mut out = Vec::new();
    for (path, r) in named {
        let Ok((resolved, manifest)) = resolve(db, project, "Check", &r) else { continue };
        let resources = &manifest["spec"]["resources"];
        if !resources.is_null() {
            out.extend(crate::resources::admission_reasons(&format!("{path}/resources"), &format!("the Check {resolved}"), resources, policy, &host.inventory));
        }
    }
    out
}

/// Checks what the schema cannot, resolves every reference to an exact version (FS-248), and
/// returns the records that admit the job, on a host with no GPUs. Every reason is given, not the
/// first (FS-245).
pub fn admit_job(db: &Db, declaration_digest: &str, m: &Value) -> Result<AdmittedJob, Vec<String>> {
    admit_job_on(db, crate::db::DEFAULT, declaration_digest, m, &Host::default())
}

/// `admit_job` as the component tests call it: with a channel for a person, `notify-test`,
/// registered as a reads tool if it is not, so that the job is not refused for want of one
/// (FS-354).
#[cfg(test)]
pub(crate) fn admit_with_channel(db: &Db, declaration_digest: &str, m: &Value) -> Result<AdmittedJob, Vec<String>> {
    if db.resolve("Tool", "notify-test", None).ok().flatten().is_none() {
        let tool = json!({"kind": "Tool", "metadata": {"name": "notify-test", "version": 1}, "spec": {"class": "reads", "endpoint": "mcp://127.0.0.1:1/mcp"}});
        db.register("Tool", "notify-test", 1, &tool).unwrap();
    }
    admit_job_on(db, crate::db::DEFAULT, declaration_digest, m, &Host { inventory: Default::default(), notify: Some("notify-test".into()), questions: Some(json!({"deadlineSeconds": 86400, "onExpiry": "fail"})) })
}

/// `admit_job`, for units run on `host`.
pub fn admit_job_on(db: &Db, project: &str, declaration_digest: &str, m: &Value, host: &Host) -> Result<AdmittedJob, Vec<String>> {
    // Each node naming a Role is admitted as it resolves, by every rule there is (FS-392): what
    // follows reads the job with its nodes as resolved. `declaration_digest` stays the manifest's
    // as submitted.
    let (resolved_manifest, roles, mut reasons) = crate::roles::resolve_job(db, project, m);
    let m = &resolved_manifest;
    let spec = &m["spec"];
    // A job that declares no policy runs under the base policy.
    let (policy, policy_spec) = match spec["policy"].as_str() {
        None => (base_policy(), json!({})),
        Some(r) => resolve(db, project, "Policy", r).map(|(p, m)| (p, m["spec"].clone())).unwrap_or_else(|e| {
            reasons.push(format!("/spec/policy: {e}"));
            (String::new(), json!({}))
        }),
    };
    // The three layers a job is held to, at the versions in force now, in the order owner,
    // project, job (FS-963, FS-964): the Policy `owner` of `shared`, the policy its Project names,
    // and its own.
    let owner_layer = crate::projects::owner_layer(db).unwrap_or_else(|e| {
        reasons.push(format!("/spec/policy: the owner's policy: {e}"));
        None
    });
    let project_layer = match crate::projects::policy_of(db, project) {
        Ok(Some(r)) => match resolve(db, project, "Policy", &r) {
            Ok((resolved, manifest)) => Some((resolved, manifest["spec"].clone())),
            Err(e) => {
                reasons.push(format!("/metadata/project: the policy of {project}: {e}"));
                None
            }
        },
        Ok(None) => None,
        Err(e) => {
            reasons.push(format!("/metadata/project: {e}"));
            None
        }
    };
    let layers: Vec<(String, Value)> =
        owner_layer.iter().chain(project_layer.iter()).cloned().chain(std::iter::once((policy.clone(), policy_spec.clone()))).collect();
    // Every route ends at a person, so a job whose channel resolves to nothing is refused (FS-354).
    // The base policy's channel is the one drome is started with, else drome's own, the inbox
    // (FS-419), which is never a Tool.
    let notify = match policy_spec["notify"].as_str().map(str::to_string).or_else(|| host.notify.clone()) {
        None => Some(crate::questions::INBOX.to_string()),
        Some(r) if r == crate::questions::INBOX => Some(r),
        Some(r) => match resolve(db, project, "Tool", &r) {
            Ok((resolved, _)) => Some(resolved),
            Err(e) => {
                reasons.push(format!("/spec/policy: its notify channel {r}: {e}"));
                None
            }
        },
    };
    let nodes = spec["nodes"].as_array().cloned().unwrap_or_default();
    reasons.extend(input_reasons(&nodes));
    reasons.extend(crate::outputs::input_reasons(&nodes));
    reasons.extend(resolver_reasons(&nodes));
    reasons.extend(question_reasons(&nodes, &policy_spec, host));
    reasons.extend(width_reasons(db, project, m));
    reasons.extend(fuse_reasons(db, project, &nodes));
    reasons.extend(check_reasons(db, project, &nodes));
    reasons.extend(check_resource_reasons(db, project, spec, &policy_spec, host));
    // A Check judged by a call of a Tool outside the trust boundary needs the owner's approval of
    // it for the project (12.1, FS-951).
    reasons.extend(crate::judging::approval_reasons(db, project, spec, &policy_spec));
    // A node that executes append declares its Dataset and nothing that runs (12.2, FS-953).
    reasons.extend(crate::appends::shape_reasons(&nodes));
    let mut names = BTreeSet::new();
    let mut admitted = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        let name = node["name"].as_str().unwrap_or_default().to_string();
        if !names.insert(name.clone()) {
            reasons.push(format!("/spec/nodes/{i}/name: {name} names two nodes"));
        }
        let mut model = None;
        let mut model_spec = None;
        match node["model"].as_str() {
            // A node whose Role did not resolve still names it, and is refused for that alone.
            None if node["executes"] == "agent" && node.get("role").is_none() => reasons.push(format!("/spec/nodes/{i}: an agent node needs a model")),
            None => {}
            Some(r) => match resolve(db, project, "Model", r) {
                Ok((resolved, manifest)) => {
                    reasons.extend(outside_reasons(db, project, &format!("/spec/nodes/{i}/model"), &name, &resolved, &manifest));
                    reasons.extend(crate::registrations::endpoint_reason(&format!("/spec/nodes/{i}/model"), &name, &resolved, &manifest));
                    model = Some(resolved);
                    model_spec = Some(manifest["spec"].clone());
                }
                Err(e) => reasons.push(format!("/spec/nodes/{i}/model: {e}")),
            },
        }
        let mut skills = Vec::new();
        let mut skill_texts = Vec::new();
        for (j, s) in node["skills"].as_array().into_iter().flatten().enumerate() {
            match resolve(db, project, "Skill", s.as_str().unwrap_or_default()) {
                Ok((resolved, manifest)) => {
                    skills.push(resolved);
                    skill_texts.push(manifest["spec"]["text"].as_str().unwrap_or_default().to_string());
                }
                Err(e) => reasons.push(format!("/spec/nodes/{i}/skills/{j}: {e}")),
            }
        }
        // A node runs with the budget it declares, never another: one larger than its model's
        // window is refused, naming the node (FS-381).
        if let (Some(declared), Some(window)) =
            (node["context"]["budget"].as_u64(), model_spec.as_ref().and_then(crate::windows::tokens))
        {
            if declared > window {
                reasons.push(format!(
                    "/spec/nodes/{i}/context/budget: {name} declares a context budget of {declared} tokens, more than the \
                     context window of {window} tokens of its model {}",
                    model.as_deref().unwrap_or_default()
                ));
            }
        }
        // Its output contract: a schema drome can check, and Checks that are registered (FS-82 to
        // FS-88). That the declared strength is held is the schema's to refuse (FS-345).
        let contract = &node["output"];
        if let Some(schema) = contract.get("schema") {
            if let Err(e) = jsonschema::validator_for(schema) {
                reasons.push(format!("/spec/nodes/{i}/output/schema: not a JSON Schema drome can check: {e}"));
            }
        }
        let mut contract_checks = |field: &str| -> Vec<String> {
            let mut out = Vec::new();
            for (j, c) in contract[field].as_array().into_iter().flatten().enumerate() {
                match resolve(db, project, "Check", c.as_str().unwrap_or_default()) {
                    Ok((resolved, _)) => out.push(resolved),
                    Err(e) => reasons.push(format!("/spec/nodes/{i}/output/{field}/{j}: {e}")),
                }
            }
            out
        };
        let invariants = contract_checks("invariants");
        let checks = contract_checks("checks");
        // Its instructions, task and skills are in every step request, and every request is within
        // its budget: a node whose fixed parts do not fit could meet neither (FS-344).
        if let Some(model_spec) = &model_spec {
            let budget = context::budget(node, &policy_spec, model_spec);
            let fixed = context::fixed_messages(
                node["instructions"].as_str().unwrap_or_default(),
                &skill_texts,
                node["task"].as_str().unwrap_or_default(),
            );
            let size = context::fixed_tokens(&fixed);
            if size > budget {
                reasons.push(format!(
                    "/spec/nodes/{i}: the instructions, task and skills of {name} come to {size} tokens, more than its context budget of {budget}"
                ));
            }
        }
        // Its recovery, within its policy's (FS-118): no more retries or escalations than the
        // policy allows, and no escalation model it does not; each pool model resolved to an exact
        // version (FS-100, FS-248).
        let limits = crate::recovery::Limits::of(&json!({}), &policy_spec, vec![]);
        let recovery = &node["recovery"];
        if let Some(n) = recovery["transient"]["retries"].as_u64() {
            if n > limits.retries {
                reasons.push(format!(
                    "/spec/nodes/{i}/recovery/transient/retries: {name} declares {n} transient retries, more than its policy's {}",
                    limits.retries
                ));
            }
        }
        if let Some(n) = recovery["capability"]["maxEscalations"].as_u64() {
            if n > limits.max_escalations {
                reasons.push(format!(
                    "/spec/nodes/{i}/recovery/capability/maxEscalations: {name} declares {n} escalations, more than its policy's {}",
                    limits.max_escalations
                ));
            }
        }
        // Capability retries, within the policy's `maxCapabilityRetries`, the base's 2 (FS-697).
        if let Some(n) = recovery["capability"]["retries"].as_u64() {
            let most = policy_spec["recovery"]["maxCapabilityRetries"].as_u64().unwrap_or(crate::recovery::BASE_CAPABILITY_RETRIES);
            if n > most {
                reasons.push(format!(
                    "/spec/nodes/{i}/recovery/capability/retries: {name} declares {n} capability retries, more than its policy's maxCapabilityRetries, {most}"
                ));
            }
        }
        let mut pool = Vec::new();
        for (j, m) in recovery["capability"]["pool"].as_array().into_iter().flatten().enumerate() {
            match resolve(db, project, "Model", m.as_str().unwrap_or_default()) {
                Ok((resolved, _)) if !limits.allows(&resolved) => reasons.push(format!(
                    "/spec/nodes/{i}/recovery/capability/pool/{j}: its policy does not allow escalation to {resolved}"
                )),
                Ok((resolved, _)) => pool.push(resolved),
                Err(e) => reasons.push(format!("/spec/nodes/{i}/recovery/capability/pool/{j}: {e}")),
            }
        }
        let mut tools = Vec::new();
        // The Tools it is granted, as resolved, by name: what its `toolResources` are checked against (10.3).
        let mut granted: std::collections::HashMap<String, Value> = std::collections::HashMap::new();
        // Whether it is granted a sandbox Tool, where its named outputs are files (2.6, FS-665).
        let mut sandbox = false;
        // Declared an effect, or granted an acts tool, a node is an effect node (FS-27).
        let mut effect = node["touches"] == "effect";
        for (j, t) in node["tools"].as_array().into_iter().flatten().enumerate() {
            let pairs = match resolve_tool(db, project, t.as_str().unwrap_or_default()) {
                Ok(pairs) => pairs,
                Err(e) => {
                    reasons.push(unknown_call_named(&format!("/spec/nodes/{i}/tools/{j}"), &name, t.as_str().unwrap_or_default(), e));
                    continue;
                }
            };
            // The Tool's checks are the server's, made once; each pair is granted (11.1).
            for (pair, manifest) in &pairs {
                effect |= tool_class(&manifest["spec"]) == "acts";
                tools.push(pair.clone());
            }
            // The Tool as registered: its custody, its unit and its resources are the server's.
            let Ok((resolved, manifest)) = resolve(db, project, "Tool", crate::server_tools::split_ref(t.as_str().unwrap_or_default()).0) else { continue };
            {
                {
                    sandbox |= crate::outputs::is_sandbox(&manifest["spec"]);

                    reasons.extend(outside_reasons(db, project, &format!("/spec/nodes/{i}/tools/{j}"), &name, &resolved, &manifest));
                    // A VM sandbox given KVM runs only where a host lists it (1.15, FS-661).
                    if manifest["spec"]["vm"]["kvm"] == true && !host.inventory.kvm {
                        reasons.push(format!(
                            "no-kvm: /spec/nodes/{i}/tools/{j}: {resolved} declares vm.kvm, and no host lists kvm among its resources"
                        ));
                    }
                    // A Tool drome starts: what its unit declares against the host and the job's
                    // policy, as a node's own, its wait among them (10.3, FS-780).
                    if crate::tool_units::is_started(&manifest["spec"]) && !manifest["spec"]["resources"].is_null() {
                        reasons.extend(crate::resources::admission_reasons(
                            &format!("/spec/nodes/{i}/tools/{j}/resources"),
                            &format!("the Tool {resolved}"),
                            &manifest["spec"]["resources"],
                            &policy_spec,
                            &host.inventory,
                        ));
                    }
                    if let Some(tool_name) = manifest["metadata"]["name"].as_str() {
                        granted.insert(tool_name.to_string(), manifest["spec"].clone());
                    }
                }
            }
        }
        // What it gives the calls it makes of a started Tool is no more than the Tool allows (10.3, FS-837).
        reasons.extend(crate::tool_units::admission_reasons(&format!("/spec/nodes/{i}"), &name, &node["toolResources"], &granted));
        // A tool under proposes is not granted, so it does not make the node an effect (FS-32).
        for (j, t) in node["proposes"].as_array().into_iter().flatten().enumerate() {
            let t = t.as_str().unwrap_or_default();
            if let Err(e) = resolve_tool(db, project, t) {
                reasons.push(unknown_call_named(&format!("/spec/nodes/{i}/proposes/{j}"), &name, t, e));
            }
        }
        let approval = &node["approval"];
        for (j, t) in approval["tools"].as_array().into_iter().flatten().enumerate() {
            let t = t.as_str().unwrap_or_default();
            match resolve_tool(db, project, t) {
                // Pre-approval by target needs a target argument to read the target from (FS-40),
                // of each call it pre-approves.
                // With no targets, a pre-approval is by count alone (FS-943), which a tool that
                // names a targetArg is not: its pre-approval is bounded by target (FS-944).
                Ok(pairs) => {
                    let by_target = !approval["targets"].is_null();
                    for (resolved, manifest) in pairs {
                        if approval["mode"] != "preApproved" {
                            continue;
                        }
                        match (by_target, target_arg(&manifest["spec"])) {
                            (true, None) => reasons.push(format!(
                                "/spec/nodes/{i}/approval/tools/{j}: {resolved} names no targetArg, so it cannot be pre-approved at a target"
                            )),
                            (false, Some(arg)) => reasons.push(format!(
                                "/spec/nodes/{i}/approval/tools/{j}: {resolved} names the targetArg {arg}, so it is pre-approved by target, and the node declares no targets"
                            )),
                            _ => {}
                        }
                    }
                }
                Err(e) => reasons.push(unknown_call_named(&format!("/spec/nodes/{i}/approval/tools/{j}"), &name, t, e)),
            }
        }
        // A declassify node is an effect, gated like any act (FS-167).
        effect |= node["graphRole"] == crate::labels::DECLASSIFY;
        // The labels of its Dataset inputs are known before it runs: a model or a tool they forbid
        // is refused now, not only at the call (FS-163).
        reasons.extend(crate::labels::admission_reasons(db, project, i, node, &layers));
        reasons.extend(resource_reasons(i, node, &policy_spec, host));
        let datasets: Vec<String> = node["inputs"].as_array().into_iter().flatten().filter_map(|i| i["dataset"].as_str().map(str::to_string)).collect();
        // Each Dataset it reads, pinned to its version now (7.1, FS-323).
        let mut dataset_versions = std::collections::BTreeMap::new();
        for ds in &datasets {
            // A deleted Dataset is no Dataset until it is applied again (5.22, FS-635).
            // The Dataset of that name in the job's project, else in `shared` (FS-965); a name
            // neither holds is refused with the labels' reason above.
            let Ok((key, _)) = crate::labels::job_dataset(db, project, ds) else { continue };
            if let Ok(Some(_)) = db.dataset_deleted(&key) {
                reasons.push(format!("/spec/nodes/{i}: unknown-dataset: {name} reads the Dataset {ds}, which was deleted"));
                continue;
            }
            match db.dataset_version(&key) {
                Ok(v) => {
                    dataset_versions.insert(ds.clone(), v);
                }
                Err(e) => reasons.push(format!("/spec/nodes/{i}: {e}")),
            }
        }
        // The Models whose weights it reads, each resolved to one version now (7.4, FS-546).
        let models = model_inputs(db, project, i, &name, node, &mut reasons);
        // What it appends to, if it appends: an effect's own project's Dataset (7.1).
        reasons.extend(crate::appends::admission_reasons(db, project, i, node, effect));
        // What it registers, if it registers: an effect's own project's object, with the owner's
        // adoption cases once it has a version (7.2).
        reasons.extend(crate::registrations::admission_reasons(db, project, i, node, effect, &policy_spec));
        // What crosses from another project: an export it declares, checked before anything runs,
        // and the imports it reads, each pinned to the version latest now; nothing else (6.2).
        reasons.extend(crate::exports::admission_reasons(db, project, i, node));
        // Its named outputs and its amend (2.6, 2.7).
        reasons.extend(crate::outputs::admission_reasons(db, project, i, node, sandbox));
        // The Conversations it joins: its own project's, joined by a work agent that is not fanned
        // out, whose declared inputs fit their labels (9.1).
        reasons.extend(crate::conversations::admission_reasons(db, project, i, node));
        let mut imports = Vec::new();
        for (j, input) in node["inputs"].as_array().into_iter().flatten().enumerate() {
            if let Some(from) = input["from"].as_str().and_then(|f| f.split_once('/')).map(|(p, _)| p).filter(|p| *p != project) {
                reasons.push(format!(
                    "/spec/nodes/{i}/inputs/{j}/from: other-project: {name} declares an input from {}, a node of the project {from}, and the job is of the project {project}: nothing of another project is read but an import",
                    input["from"].as_str().unwrap_or_default()
                ));
            }
            if let Some(import) = input["import"].as_str() {
                match crate::exports::pin_import(db, project, import) {
                    Ok(pinned) => imports.push(pinned),
                    Err(e) => reasons.push(format!("/spec/nodes/{i}/inputs/{j}/import: {e}")),
                }
            }
        }
        // The models its branches are spread across, each at an exact version (FS-170, FS-248).
        let mut attempt_models = Vec::new();
        for (j, m) in node["attemptModels"].as_array().into_iter().flatten().enumerate() {
            match resolve(db, project, "Model", m.as_str().unwrap_or_default()) {
                Ok((resolved, manifest)) => {
                    reasons.extend(outside_reasons(db, project, &format!("/spec/nodes/{i}/attemptModels/{j}"), &name, &resolved, &manifest));
                    reasons.extend(crate::registrations::endpoint_reason(&format!("/spec/nodes/{i}/attemptModels/{j}"), &name, &resolved, &manifest));
                    attempt_models.push(resolved)
                }
                Err(e) => reasons.push(format!("/spec/nodes/{i}/attemptModels/{j}: {e}")),
            }
        }
        // No response is longer than the window it is generated in: a `maxTokens` greater than the
        // context window of a Model the node may run on — its own, an escalation's or a branch's
        // — is refused, naming the node (FS-455).
        if let Some(limit) = node["budget"]["maxTokens"].as_u64() {
            let mut on: Vec<String> = model.iter().cloned().collect();
            on.extend(pool.iter().cloned());
            on.extend(attempt_models.iter().cloned());
            let mut seen = BTreeSet::new();
            for m in on.into_iter().filter(|m| seen.insert(m.clone())) {
                let window = match resolve(db, project, "Model", &m) {
                    Ok((_, manifest)) => crate::windows::tokens(&manifest["spec"]),
                    Err(_) => None,
                };
                if let Some(window) = window.filter(|w| limit > *w) {
                    reasons.push(format!(
                        "/spec/nodes/{i}/budget/maxTokens: {name} declares a maximum of {limit} tokens per response, more than \
                         the context window of {window} tokens of its model {m}"
                    ));
                }
            }
        }
        // A node that needs a tool call is served by no Model without tool calls, as its model or in
        // its escalation pool (FS-510): the refusal names the node, the Model and the field.
        if let Some(field) = needs_tool_call(node) {
            let mut on: Vec<String> = model.iter().cloned().collect();
            on.extend(pool.iter().cloned());
            let mut seen = BTreeSet::new();
            for m in on.into_iter().filter(|m| seen.insert(m.clone())) {
                if let Ok((_, manifest)) = resolve(db, project, "Model", &m) {
                    if !crate::gateway::serves_tool_calls(&manifest["spec"]) {
                        reasons.push(format!(
                            "/spec/nodes/{i}/{field}: {NO_TOOL_CALLS}: {name} needs a tool call, declaring {field}, and the Model {m} \
                             declares toolCalls false: its server serves no tool calls"
                        ));
                    }
                }
            }
        }
        // A fuse's judge and its checks, each at an exact version (FS-248). A check that names no
        // registered Check is fuse_reasons'.
        let judge = match node["fuse"]["judge"].as_str() {
            None => None,
            Some(r) => match resolve(db, project, "Model", r) {
                Ok((resolved, _)) => Some(resolved),
                Err(e) => {
                    reasons.push(format!("/spec/nodes/{i}/fuse/judge: the judge of {name}: {e}"));
                    None
                }
            },
        };
        let fuse_checks = fuse_checks_of(node).iter().filter_map(|c| resolve(db, project, "Check", c).ok().map(|(r, _)| r)).collect();
        // Its resolver's model and tools, each at an exact version (FS-248); the rest of it is
        // read from the declaration (4.2).
        let resolver = node["resolver"].as_object().map(|r| {
            let mut out = json!({});
            if let Some(m) = r.get("model").and_then(Value::as_str) {
                match resolve(db, project, "Model", m) {
                    Ok((resolved, manifest)) => {
                        reasons.extend(crate::registrations::endpoint_reason(&format!("/spec/nodes/{i}/resolver/model"), &name, &resolved, &manifest));
                        out["model"] = json!(resolved)
                    }
                    Err(e) => reasons.push(format!("/spec/nodes/{i}/resolver/model: the resolver of {name}: {e}")),
                }
            }
            if let Some(ts) = r.get("tools").and_then(Value::as_array) {
                let mut tools = Vec::new();
                for (j, t) in ts.iter().enumerate() {
                    let t = t.as_str().unwrap_or_default();
                    match resolve_tool(db, project, t) {
                        Ok(pairs) => tools.extend(pairs.into_iter().map(|(resolved, _)| resolved)),
                        Err(e) => reasons.push(unknown_call_named(&format!("/spec/nodes/{i}/resolver/tools/{j}"), &name, t, format!("the resolver of {name}: {e}"))),
                    }
                }
                out["tools"] = json!(tools);
            }
            out
        });
        admitted.push(AdmittedNode {
            name,
            kind: if effect { "effect" } else { "derivation" }.into(),
            model,
            tools,
            skills,
            invariants,
            checks,
            pool,
            inputs: inputs_of(node),
            carries_out: node["carriesOut"].as_str().map(str::to_string),
            datasets,
            dataset_versions,
            imports,
            width: node["width"].as_u64(),
            attempt_models,
            fuse: node.get("fuse").cloned(),
            judge,
            fuse_checks,
            resolver,
            role: roles.get(i).and_then(Option::as_ref).map(|r| r.role.clone()),
            resolved: roles.get(i).and_then(Option::as_ref).map(crate::roles::Resolution::digest),
            agora: crate::conversations::declared(node),
            models,
        });
    }
    let result = spec["result"].as_str().unwrap_or_default();
    if !names.contains(result) {
        reasons.push(format!("/spec/result: {result} is not a node of this job"));
    }
    reasons.extend(result_reasons(&nodes, result));
    reasons.extend(objective_reasons(&nodes, &spec["objective"]));
    // The acceptance contract: what it names, resolved to exact versions (FS-248), and what it
    // needs to decide by something measured (FS-263, FS-373).
    let mut resolved_contract = None;
    if spec["accepts"].is_object() {
        match contract_reasons(db, project, &spec["accepts"], "/spec/accepts") {
            Ok(r) => resolved_contract = Some(r),
            Err(e) => reasons.extend(e),
        }
    }
    if !reasons.is_empty() {
        return Err(reasons);
    }
    let id = format!("j{:012x}", rand::random::<u64>() & 0xffff_ffff_ffff);
    let mut records = vec![
        Admitted {
            declaration: declaration_digest.to_string(),
            name: m["metadata"]["name"].as_str().unwrap_or_default().into(),
            version: m["metadata"]["version"].as_u64().unwrap_or(1),
            nodes: admitted.clone(),
            policies: Policies { owner: owner_layer.map(|(n, _)| n), project: project_layer.map(|(n, _)| n), job: policy.clone() },
            policy,
            notify,
            by: None,
            accepts: spec["accepts"].is_object().then(|| contract_digest(&spec["accepts"])),
            acceptance: resolved_contract.map(|r| r.to_json()),
            cost_cap_usd: spec["budget"]["costCapUsd"].as_f64(),
            deadline: spec["budget"]["deadlineSeconds"].as_u64().and_then(deadline_at),
            project: None,
            project_period: None,
            template: None,
            params: None,
            made: None,
        }
        .record(),
    ];
    for n in &admitted {
        records.push(NodeState::new(&n.name, "admitted", None).record());
    }
    Ok(AdmittedJob { id, records, resolved: roles.into_iter().flatten().collect() })
}

/// The nodes whose outputs a node declares as inputs, in its order.
pub fn inputs_of(node: &Value) -> Vec<String> {
    node["inputs"].as_array().into_iter().flatten().filter_map(|i| i["from"].as_str().map(str::to_string)).collect()
}

/// The refusal of a node that needs a tool call on a Model whose server serves none (FS-510).
pub const NO_TOOL_CALLS: &str = "no-tool-calls";

/// The first field of `node` that needs a tool call, in FS-510's order: `tools` when it is granted
/// any, then `appendsTo`, `exportsTo`, `registers`, `grows` and `agora`, each a call of one of
/// drome's own tools. None for a node that only answers in text.
pub fn needs_tool_call(node: &Value) -> Option<&'static str> {
    if node["tools"].as_array().is_some_and(|t| !t.is_empty()) {
        return Some("tools");
    }
    ["appendsTo", "exportsTo", "registers", "grows", "agora"].into_iter().find(|f| !node[*f].is_null())
}

/// The nodes whose outputs a node waits for: for a fuse, the node it fuses (3.1); its inputs; and
/// the node whose proposals it carries out (ARCHITECTURE.md, "Carrying out a proposal").
pub fn sources_of(node: &Value) -> Vec<String> {
    let mut out = inputs_of(node);
    if let Some(of) = crate::fanout::fuse_of(node).filter(|of| !out.contains(of)) {
        out.insert(0, of);
    }
    if let Some(p) = node["carriesOut"].as_str().filter(|p| !out.iter().any(|f| f == p)) {
        out.push(p.to_string());
    }
    out
}

/// What admission refuses of the edges a job's nodes declare (ARCHITECTURE.md, "Admission of
/// edges"): an input that names no node of the job, or the node itself (FS-131); an input whose
/// type its producer's contract does not match (FS-132); a `carriesOut` naming no other node of
/// the job that proposes anything (2.4); and every cycle, which no node on it could ever start
/// from (FS-133). Each reason names the nodes it is about.
fn input_reasons(nodes: &[Value]) -> Vec<String> {
    let names: Vec<&str> = nodes.iter().filter_map(|n| n["name"].as_str()).collect();
    let find = |n: &str| nodes.iter().find(|x| x["name"] == n);
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        let name = node["name"].as_str().unwrap_or_default();
        for (j, input) in node["inputs"].as_array().into_iter().flatten().enumerate() {
            let Some(from) = input["from"].as_str() else { continue };
            if from == name {
                out.push(format!("/spec/nodes/{i}/inputs/{j}/from: {name} declares an input from itself, and cannot read its own output"));
                continue;
            }
            let Some(producer) = find(from).filter(|_| names.contains(&from)) else {
                out.push(format!("/spec/nodes/{i}/inputs/{j}/from: {name} declares an input from {from}, which is not a node of this job"));
                continue;
            };
            if let Some(expected) = input.get("type") {
                if let Err(e) = jsonschema::validator_for(expected) {
                    out.push(format!("/spec/nodes/{i}/inputs/{j}/type: the type {name} expects of {from} is not a JSON Schema drome can check: {e}"));
                } else if let Some(differs) = type_mismatch(&producer["output"]["schema"], expected) {
                    out.push(format!("/spec/nodes/{i}/inputs/{j}/type: {name} expects of the output of {from} a type its contract does not match: {differs}"));
                }
            }
        }
        // A fuse's edge is `fuse.of`: it names another node of the job, and no input names it
        // again (ARCHITECTURE.md, "The fuse, until area 3.2").
        if let Some(of) = crate::fanout::fuse_of(node) {
            let at = format!("/spec/nodes/{i}/fuse/of");
            if of == name {
                out.push(format!("{at}: {name} cannot fuse itself"));
            } else if !names.contains(&of.as_str()) {
                out.push(format!("{at}: {name} fuses {of}, which is not a node of this job"));
            }
            for (j, input) in node["inputs"].as_array().into_iter().flatten().enumerate() {
                if input["from"] == of.as_str() {
                    out.push(format!(
                        "/spec/nodes/{i}/inputs/{j}/from: {name} fuses {of}, and declares it as an input too: a fuse reads the node it fuses through fuse.of alone"
                    ));
                }
            }
        }
        if let Some(src) = node["carriesOut"].as_str() {
            let at = format!("/spec/nodes/{i}/carriesOut");
            match find(src) {
                _ if src == name => out.push(format!("{at}: {name} cannot carry out its own proposals")),
                None => out.push(format!("{at}: {name} carries out the proposals of {src}, which is not a node of this job")),
                Some(p) if p["proposes"].as_array().is_none_or(|a| a.is_empty()) => {
                    out.push(format!("{at}: {name} carries out the proposals of {src}, which declares nothing under proposes"))
                }
                Some(_) => {}
            }
        }
    }
    for cycle in cycles(nodes) {
        let steps: Vec<String> = (0..cycle.len())
            .map(|k| format!("{} reads the output of {}", cycle[(k + 1) % cycle.len()], cycle[k]))
            .collect();
        out.push(format!("/spec/nodes: {} form a cycle: {}", cycle.join(", "), steps.join(", ")));
    }
    out
}

/// What admission refuses of a job's widths (ARCHITECTURE.md, "drome's API, from area 3.1",
/// "Admission"), each reason naming the node: a width above its policy's `maxWidth` (FS-174); more
/// attempt models than the width (FS-348); and above 1, an effect or a `declassify` node
/// (FS-173), a reader that is not the node's fuse (FS-176), or other than exactly one fuse
/// (FS-385). A width range is checked at its maximum (FS-349).
pub fn width_reasons(db: &Db, project: &str, m: &Value) -> Vec<String> {
    let spec = &m["spec"];
    // The base policy, and a policy that declares none, set no maximum.
    let max = spec["policy"].as_str().and_then(|r| resolve(db, project, "Policy", r).ok()).and_then(|(_, p)| p["spec"]["maxWidth"].as_u64());
    let nodes = spec["nodes"].as_array().cloned().unwrap_or_default();
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        let name = node["name"].as_str().unwrap_or_default();
        let at = format!("/spec/nodes/{i}/width");
        let (width, declared) = declared_width(node);
        if let Some(max) = max.filter(|max| width > *max) {
            out.push(format!("{at}: {name} declares {declared}, more than its policy's maximum width of {max}"));
        }
        let models: Vec<&str> = node["attemptModels"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
        if models.len() as u64 > width {
            out.push(format!(
                "/spec/nodes/{i}/attemptModels: {name} declares {} attempt models, {}, and {declared}: no more attempt models than branches to run them",
                models.len(),
                models.join(", ")
            ));
        }
        if width <= 1 {
            continue;
        }
        let acts = node["tools"].as_array().into_iter().flatten().filter_map(Value::as_str).find(|t| {
            resolve_tool(db, project, t).is_ok_and(|pairs| pairs.iter().any(|(_, manifest)| tool_class(&manifest["spec"]) == "acts"))
        });
        if let Some(tool) = acts {
            out.push(format!("{at}: {name} declares {declared}, and is an effect node, granted the acts tool {tool}: an effect is never fanned out"));
        } else if node["touches"] == "effect" {
            out.push(format!("{at}: {name} declares {declared}, and is declared an effect: an effect is never fanned out"));
        }
        if node["graphRole"] == crate::labels::DECLASSIFY {
            out.push(format!("{at}: {name} declares {declared}, and is a declassify node, an effect: an effect is never fanned out"));
        }
        let fuses: Vec<&str> = nodes
            .iter()
            .filter(|n| crate::fanout::fuse_of(n).as_deref() == Some(name))
            .filter_map(|n| n["name"].as_str())
            .collect();
        for reader in nodes.iter().filter(|n| n["name"] != name && sources_of(n).iter().any(|s| s == name)) {
            let r = reader["name"].as_str().unwrap_or_default();
            if !fuses.contains(&r) {
                out.push(format!("{at}: {name} declares {declared}, and {r} reads its output, which is not its fuse: its candidates go only to a fuse"));
            }
        }
        match fuses.as_slice() {
            [] => out.push(format!("{at}: {name} declares {declared}, and no node fuses it: a node of width above 1 has exactly one fuse")),
            [_] => {}
            many => out.push(format!(
                "{at}: {name} declares {declared}, and is fused by {}: a node of width above 1 has exactly one fuse",
                many.join(" and ")
            )),
        }
    }
    out
}

/// The Checks a fuse declares, as references, in its order.
fn fuse_checks_of(node: &Value) -> Vec<&str> {
    node["fuse"]["checks"].as_array().into_iter().flatten().filter_map(Value::as_str).collect()
}

/// What admission refuses of a fuse from its declaration alone (ARCHITECTURE.md, "drome's API,
/// from area 3.2", "Admission"), each reason naming the fuse: neither a check nor a judge
/// (FS-350), which SCHEMA.yaml refuses too; a `firstPass` fuse with a judge (FS-189); and a
/// `synthesise` fuse with none (FS-386).
pub fn fuse_decl_reasons(nodes: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        if node["graphRole"] != "fuse" {
            continue;
        }
        let name = node["name"].as_str().unwrap_or_default();
        let fuse = &node["fuse"];
        let at = format!("/spec/nodes/{i}/fuse");
        let judge = fuse["judge"].as_str();
        if fuse_checks_of(node).is_empty() && judge.is_none() {
            out.push(format!("{at}: the fuse {name} declares neither a check nor a judge: a fuse decides by something"));
        }
        match (fuse["mode"].as_str(), judge) {
            (Some("firstPass"), Some(j)) => out.push(format!(
                "{at}/judge: the firstPass fuse {name} declares the judge {j}: firstPass emits the first candidate its checks pass, and never rests on a judge"
            )),
            (Some("synthesise"), None) => {
                out.push(format!("{at}: the synthesise fuse {name} declares no judge: a synthesis is its judge's to write"))
            }
            _ => {}
        }
    }
    out
}

/// What admission refuses of a job's fuses (ARCHITECTURE.md, "drome's API, from area 3.2",
/// "Admission"), each reason naming the fuse: what `fuse_decl_reasons` refuses; a check naming no
/// registered Check; a `firstPass` fuse none of whose checks declares both `falsePositiveRate`
/// and `validatedCandidates` (FS-189); and a fuse granted an `acts` tool, or declared an effect,
/// since a fuse is a derivation (FS-190).
pub fn fuse_reasons(db: &Db, project: &str, nodes: &[Value]) -> Vec<String> {
    let mut out = fuse_decl_reasons(nodes);
    for (i, node) in nodes.iter().enumerate() {
        if node["graphRole"] != "fuse" {
            continue;
        }
        let name = node["name"].as_str().unwrap_or_default();
        let checks = fuse_checks_of(node);
        let mut measured = false;
        for (j, c) in checks.iter().enumerate() {
            match resolve(db, project, "Check", c) {
                Ok((_, manifest)) => {
                    let spec = &manifest["spec"];
                    measured |= validated(spec);
                }
                Err(e) => out.push(format!("/spec/nodes/{i}/fuse/checks/{j}: the fuse {name} declares the check {c}: {e}")),
            }
        }
        if node["fuse"]["mode"] == "firstPass" && !measured {
            let named = if checks.is_empty() { "no check".to_string() } else { format!("the checks {}", checks.join(", ")) };
            out.push(format!(
                "/spec/nodes/{i}/fuse/checks: the firstPass fuse {name} declares {named}, none declaring both falsePositiveRate and validatedCandidates: firstPass never rests on an unmeasured check"
            ));
        }
        for (j, t) in node["tools"].as_array().into_iter().flatten().filter_map(Value::as_str).enumerate() {
            if resolve_tool(db, project, t).is_ok_and(|pairs| pairs.iter().any(|(_, manifest)| tool_class(&manifest["spec"]) == "acts")) {
                out.push(format!("/spec/nodes/{i}/tools/{j}: the fuse {name} is granted the acts tool {t}: a fuse is a derivation"));
            }
        }
        if node["touches"] == "effect" {
            out.push(format!("/spec/nodes/{i}/touches: the fuse {name} is declared an effect: a fuse is a derivation"));
        }
    }
    out
}

/// The width a node declares, a range counting at its maximum (FS-349), and how to say it.
fn declared_width(node: &Value) -> (u64, String) {
    match &node["width"] {
        Value::Object(r) => {
            let w = r.get("max").and_then(Value::as_u64).unwrap_or(1);
            (w, format!("a width of at most {w}"))
        }
        w => {
            let w = w.as_u64().unwrap_or(1);
            (w, format!("a width of {w}"))
        }
    }
}

/// Whether a Check declares both its measurements, and so is validated (FS-194). Half a
/// measurement is refused at registration (FS-351).
pub fn validated(spec: &Value) -> bool {
    spec["falsePositiveRate"].is_number() && spec["validatedCandidates"].is_number()
}

/// The newest version of a Check, if that version is flagged (FS-197).
pub fn flagged(db: &Db, project: &str, name: &str) -> Option<u64> {
    let (v, manifest) = db.resolve_from(project, "Check", name, None).ok()?.map(|(_, v, m)| (v, m))?;
    (manifest["spec"]["flagged"] == true).then_some(v)
}

/// What a contract's checks and judge resolved to, each an exact `name@version` (FS-248).
#[derive(Clone, Debug, PartialEq)]
pub struct ResolvedContract {
    pub checks: Vec<String>,
    pub judge: Option<String>,
}

impl ResolvedContract {
    /// As the `admitted` and `contract-amended` records hold it.
    pub fn to_json(&self) -> Value {
        json!({"checks": self.checks, "judge": self.judge})
    }
}

/// The digest of an acceptance contract: the SHA-256 of its canonical JSON (ARCHITECTURE.md, "An
/// amendment, and a contract that cannot otherwise be reached").
pub fn contract_digest(accepts: &Value) -> String {
    canon::sha256(&canon::to_vec(accepts))
}

/// What admission refuses of an acceptance contract, at `at` in the manifest (ARCHITECTURE.md,
/// "What admission refuses"), every reason given: a check or judge that is not registered; a check
/// whose newest version is flagged (FS-197); half a measurement of the judge (FS-351); a contract
/// that declares no judge, no person and no check with a measured false-positive rate (FS-263);
/// and a judge with no measurement and no person after it (FS-373). Otherwise what it names, at
/// exact versions. An amendment is held to the same, whoever proposes it.
pub fn contract_reasons(db: &Db, project: &str, accepts: &Value, at: &str) -> Result<ResolvedContract, Vec<String>> {
    let Some(obj) = accepts.as_object() else { return Err(vec![format!("{at}: an acceptance contract is an object")]) };
    let mut out = Vec::new();
    for k in obj.keys().filter(|k| !["checks", "judge", "judgeMeasured", "person"].contains(&k.as_str())) {
        out.push(format!("{at}/{k}: {k} is no field of an acceptance contract"));
    }
    let mut checks = Vec::new();
    let mut any_validated = false;
    match obj.get("checks") {
        None | Some(Value::Null) => {}
        Some(Value::Array(items)) => {
            for (j, c) in items.iter().enumerate() {
                let Some(r) = c.as_str() else {
                    out.push(format!("{at}/checks/{j}: a check is named by a reference, a string"));
                    continue;
                };
                match resolve(db, project, "Check", r) {
                    Ok((resolved, manifest)) => {
                        any_validated |= validated(&manifest["spec"]);
                        if let Some(v) = parse_ref(r).ok().and_then(|(name, _)| flagged(db, project, &name)) {
                            let name = resolved.split('@').next().unwrap_or(&resolved);
                            out.push(format!(
                                "{at}/checks/{j}: the acceptance contract declares the check {r}, whose newest version, {name}@{v}, is flagged as \
                                 having passed wrong work: no version of it is used until a later one is registered without the flag"
                            ));
                        }
                        checks.push(resolved);
                    }
                    Err(e) => out.push(format!("{at}/checks/{j}: the acceptance contract declares the check {e}")),
                }
            }
        }
        Some(_) => out.push(format!("{at}/checks: the checks of an acceptance contract are a list of references")),
    }
    let mut judge = None;
    match obj.get("judge") {
        None | Some(Value::Null) => {}
        Some(Value::String(r)) => match resolve(db, project, "Model", r) {
            Ok((resolved, _)) => judge = Some(resolved),
            Err(e) => out.push(format!("{at}/judge: the judge of the acceptance contract: {e}")),
        },
        Some(_) => out.push(format!("{at}/judge: the judge of an acceptance contract is named by a reference, a string")),
    }
    let measured = match obj.get("judgeMeasured") {
        None | Some(Value::Null) => false,
        Some(m) => {
            let rate = m["falsePositiveRate"].as_f64().filter(|r| (0.0..=1.0).contains(r));
            let cases = m["measuredCases"].as_u64().filter(|c| *c >= 1);
            if rate.is_none() || cases.is_none() {
                out.push(format!(
                    "{at}/judgeMeasured: the judge's measurement declares {} and not {}: both falsePositiveRate and measuredCases, or neither (FS-351)",
                    if rate.is_some() { "falsePositiveRate" } else { "measuredCases" },
                    if rate.is_some() { "measuredCases" } else { "falsePositiveRate" },
                ));
            } else if judge.is_none() && obj.get("judge").is_none() {
                out.push(format!("{at}/judgeMeasured: a measurement of a judge, and the contract declares no judge"));
            }
            rate.is_some() && cases.is_some()
        }
    };
    let person = obj.get("person").and_then(Value::as_bool).unwrap_or(false);
    if obj.get("judge").is_none() && !person && !any_validated {
        out.push(format!(
            "{at}: the acceptance contract declares no judge, no person and no check with a measured false-positive rate (falsePositiveRate and \
             validatedCandidates): an unvalidated check cannot decide alone (FS-263)"
        ));
    }
    if let Some(j) = obj.get("judge").and_then(Value::as_str) {
        if !measured && !person {
            out.push(format!(
                "{at}/judge: the judge {j} declares no judgeMeasured, and no person decides after it: an unmeasured judge never has the last word (FS-373)"
            ));
        }
    }
    if out.is_empty() { Ok(ResolvedContract { checks, judge }) } else { Err(out) }
}

/// What admission refuses of a job's result node beyond its being one of the job's: a width above
/// 1, a range counting at its maximum (FS-368). Width at the end of a job is a fuse.
pub fn result_reasons(nodes: &[Value], result: &str) -> Vec<String> {
    let Some((i, node)) = nodes.iter().enumerate().find(|(_, n)| n["name"] == result) else { return vec![] };
    let (width, declared) = declared_width(node);
    if width <= 1 {
        return vec![];
    }
    vec![format!(
        "/spec/nodes/{i}/width: {result} is the result node of the job and declares {declared}: the acceptance contract would face several \
         results with nothing having chosen one, and width at the end of a job is a fuse (FS-368)"
    )]
}

/// What admission refuses of a job that leaves a range open and declares no objective: what it
/// maximises and holds as limits (FS-273). A job with no open range may declare one or not.
pub fn objective_reasons(nodes: &[Value], objective: &Value) -> Vec<String> {
    if objective.is_object() {
        return vec![];
    }
    let open: Vec<&str> = nodes.iter().filter(|n| n["width"].is_object()).filter_map(|n| n["name"].as_str()).collect();
    if open.is_empty() {
        return vec![];
    }
    vec![format!("/spec/objective: the job leaves the width of {} open and declares no objective: drome cannot choose within a range without knowing what the job maximises and what it holds as limits (FS-273)", open.join(", "))]
}

/// What admission refuses of a fuse's validated checks (ARCHITECTURE.md, "drome's API, from area
/// 3.3", "Admission"): one validated for fewer candidates than the width of the node the fuse
/// fuses, a range counting at its maximum (FS-195, FS-349). Each reason names the fuse, the check,
/// its number and the width.
pub fn fuse_width_reasons(db: &Db, project: &str, nodes: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        let Some(of) = crate::fanout::fuse_of(node) else { continue };
        let Some(fused) = nodes.iter().find(|n| n["name"] == of.as_str()) else { continue };
        let name = node["name"].as_str().unwrap_or_default();
        let (width, declared) = declared_width(fused);
        for (j, c) in fuse_checks_of(node).iter().enumerate() {
            let Ok((resolved, manifest)) = resolve(db, project, "Check", c) else { continue };
            let spec = &manifest["spec"];
            let Some(n) = spec["validatedCandidates"].as_u64().filter(|n| validated(spec) && *n < width) else { continue };
            out.push(format!(
                "/spec/nodes/{i}/fuse/checks/{j}: the fuse {name} declares the check {resolved}, validated for {n} candidates, \
                 and {of} declares {declared}: a check is not used beyond the candidates it was validated for"
            ));
        }
    }
    out
}

/// What admission refuses of the Checks a job names (ARCHITECTURE.md, "drome's API, from area
/// 3.3", "Admission"): any whose newest version is flagged, whichever version is named, in an
/// output contract or a fuse (FS-197); a fuse's check validated for fewer candidates than the
/// width it fuses (FS-195); and a fuse with no judge and no validated check (FS-196), unless it is
/// `firstPass`, which FS-189 refuses already, or declares no check, which FS-350 does.
pub fn check_reasons(db: &Db, project: &str, nodes: &[Value]) -> Vec<String> {
    let mut out = Vec::new();
    for (i, node) in nodes.iter().enumerate() {
        let name = node["name"].as_str().unwrap_or_default();
        let contract = ["invariants", "checks"].into_iter().flat_map(|f| {
            node["output"][f].as_array().into_iter().flatten().enumerate().map(move |(j, c)| (format!("output/{f}/{j}"), c))
        });
        let fuse = node["fuse"]["checks"].as_array().into_iter().flatten().enumerate().map(|(j, c)| (format!("fuse/checks/{j}"), c));
        for (at, c) in contract.chain(fuse) {
            let r = c.as_str().unwrap_or_default();
            let Ok((check, _)) = parse_ref(r) else { continue };
            if let Some(v) = flagged(db, project, &check) {
                out.push(format!(
                    "/spec/nodes/{i}/{at}: {name} declares the check {r}, whose newest version, {check}@{v}, is flagged as having \
                     passed wrong work: no version of it is used until a later one is registered without the flag"
                ));
            }
        }
        let checks = fuse_checks_of(node);
        if node["graphRole"] != "fuse" || node["fuse"]["judge"].is_string() || node["fuse"]["mode"] == "firstPass" || checks.is_empty() {
            continue;
        }
        if !checks.iter().any(|c| resolve(db, project, "Check", c).is_ok_and(|(_, m)| validated(&m["spec"]))) {
            out.push(format!(
                "/spec/nodes/{i}/fuse: the fuse {name} declares no judge, and its checks {} declare no measured false-positive \
                 rate: an unvalidated check cannot decide alone",
                checks.join(", ")
            ));
        }
    }
    out.extend(fuse_width_reasons(db, project, nodes));
    out
}

/// The JSON types a schema allows: its `type`, or all seven when it names none (FS-132).
fn json_types(schema: &Value) -> BTreeSet<String> {
    const ALL: [&str; 7] = ["null", "boolean", "object", "array", "number", "integer", "string"];
    match &schema["type"] {
        Value::String(t) => BTreeSet::from([t.clone()]),
        Value::Array(ts) => ts.iter().filter_map(|t| t.as_str().map(str::to_string)).collect(),
        _ => ALL.iter().map(|t| t.to_string()).collect(),
    }
}

fn required(schema: &Value) -> BTreeSet<String> {
    schema["required"].as_array().into_iter().flatten().filter_map(|p| p.as_str().map(str::to_string)).collect()
}

/// What differs between a producer's contract schema and the type an input expects of it, by
/// FS-132's rule, or None if they match: every JSON type the producer allows is one the input
/// allows, `integer` wherever `number` is, and every property the input requires the producer
/// requires too. A producer with no schema allows every type and requires nothing.
pub fn type_mismatch(produced: &Value, expected: &Value) -> Option<String> {
    let mut accepted = json_types(expected);
    if accepted.contains("number") {
        accepted.insert("integer".into());
    }
    let produces = json_types(produced);
    let mut differs = Vec::new();
    let extra: BTreeSet<String> = produces.difference(&accepted).cloned().collect();
    if !extra.is_empty() {
        differs.push(format!(
            "the producer's schema allows {}, and the input allows only {}",
            list(&extra),
            list(&accepted)
        ));
    }
    let missing: Vec<String> = required(expected).difference(&required(produced)).cloned().collect();
    if !missing.is_empty() {
        differs.push(format!("the input requires the properties {}, which the producer's schema does not require", missing.join(", ")));
    }
    (!differs.is_empty()).then(|| differs.join("; "))
}

fn list(types: &BTreeSet<String>) -> String {
    types.iter().map(String::as_str).collect::<Vec<_>>().join(", ")
}

/// Every cycle of the job's edges, each as the nodes on it in the order data flows, from its
/// first node in declaration order; a node reading itself is refused on its own. Each cycle is
/// found once: from its earliest node, through later nodes only.
fn cycles(nodes: &[Value]) -> Vec<Vec<String>> {
    let names: Vec<&str> = nodes.iter().map(|n| n["name"].as_str().unwrap_or_default()).collect();
    // readers[k]: the nodes that read node k's output, in declaration order.
    let readers: Vec<Vec<usize>> = (0..nodes.len())
        .map(|k| {
            (0..nodes.len()).filter(|&r| r != k && sources_of(&nodes[r]).iter().any(|f| f == names[k])).collect()
        })
        .collect();
    let mut out = Vec::new();
    for start in 0..nodes.len() {
        let mut path = vec![start];
        let mut next = vec![0usize];
        while let Some(at) = next.last_mut() {
            let node = *path.last().unwrap();
            let Some(&r) = readers[node].get(*at) else {
                path.pop();
                next.pop();
                continue;
            };
            *at += 1;
            if r == start {
                out.push(path.iter().map(|&k| names[k].to_string()).collect());
                // A job's graph is small; a pathological one still ends, with the cycles found.
                if out.len() >= 64 {
                    return out;
                }
            } else if r > start && !path.contains(&r) {
                path.push(r);
                next.push(0);
            }
        }
    }
    out
}

/// A reference to an object of `kind`, resolved to an exact version (FS-248): `name@version`
/// and the manifest.
///
/// The reference is resolved as an object of `project` reads it: in `project`, then in `shared`;
/// a reference qualified by its project names it, and only `shared` or the object's own project
/// may be named: anything else is `other-project` (ARCHITECTURE.md, "drome's API, from area 6.2";
/// FS-304).
pub fn resolve(db: &Db, project: &str, kind: &str, r: &str) -> Result<(String, Value), String> {
    let (qualified, n, v) = parse_qref(r)?;
    // A built-in Check is the project `drome`'s, which every project reads, and keeps its project
    // in its name: `drome/nonempty@1` (8.3).
    if qualified.as_deref() == Some(crate::defaults::RESERVED) && kind == "Check" {
        return crate::defaults::built_in(&n, v)
            .map(|(v, manifest)| (format!("{}/{n}@{v}", crate::defaults::RESERVED), manifest))
            .ok_or_else(|| format!("{r}: drome has no such built-in Check"));
    }
    let found = match qualified.as_deref() {
        None => db.resolve_from(project, kind, &n, v),
        Some(q) if q == project || q == crate::db::SHARED => db.resolve_in(q, kind, &n, v).map(|f| f.map(|(v, m)| (q.to_string(), v, m))),
        Some(q) => {
            return Err(format!(
                "other-project: {r} is a reference into the project {q}, and what is declared in {project} references only {project} and shared: nothing crosses between projects but an export"
            ));
        }
    };
    let mut found = found.map_err(|e| e.to_string())?;
    // No job names a deleted object (5.29, FS-847): by its name alone, which reads the object's
    // newest version, or with a version a delete took. A name deleted in its project and still
    // held in `shared` reads the one of `shared`, as a name the project never held does.
    if let Some((held, v, _)) = &found {
        if let Some(at) = db.version_deleted(held, kind, &n, *v).map_err(|e| e.to_string())? {
            // One its project moved away is named there no more either (FS-985).
            let deleted = match db.version_moved(held, kind, &n, *v).map_err(|e| e.to_string())? {
                Some((to, at)) => format!("{r}: deleted: the {kind} {n} version {v} of {held} was moved to {to} at {at}, and no job names an object where it no longer is"),
                None => format!("{r}: deleted: the {kind} {n} version {v} of {held} was deleted at {at}, and no job names a deleted object"),
            };
            let other = match (qualified.is_none() && held != crate::db::SHARED).then(|| db.resolve_in(crate::db::SHARED, kind, &n, v_asked(r))) {
                Some(other) => other.map_err(|e| e.to_string())?,
                None => None,
            };
            found = match other {
                Some((v2, m2)) if db.version_deleted(crate::db::SHARED, kind, &n, v2).map_err(|e| e.to_string())?.is_none() => Some((crate::db::SHARED.to_string(), v2, m2)),
                _ => return Err(deleted),
            };
        }
    }
    found.map(|(_, v, manifest)| (format!("{n}@{v}"), manifest)).ok_or_else(|| format!("{r}: no such {kind} is registered in {project} or shared"))
}

/// The version a reference names, if it names one.
fn v_asked(r: &str) -> Option<u64> {
    parse_qref(r).ok().and_then(|(_, _, v)| v)
}

/// Refused: a Model input on an agent node, whose inputs enter its model's context (FS-556).
pub const MODEL_INPUT_ON_AGENT: &str = "model-input-on-agent";
/// Refused: a Model input whose version has no weights to read (FS-547).
pub const MODEL_HAS_NO_WEIGHTS: &str = "model-has-no-weights";
/// Refused: a Model input whose weights name nothing the store holds (FS-557).
pub const WEIGHTS_NOT_STORED: &str = "weights-not-stored";

/// The `{model: <ref>}` inputs of node `i`, `name`, each resolved to one version and its weights
/// (7.4): an agent node declaring one is refused, naming it (FS-556); a version with no `weights`
/// names the node and the Model (FS-547); weights the store does not hold name the node, the Model
/// and the digest (FS-557). An unknown Model is refused as any unknown reference is.
fn model_inputs(db: &Db, project: &str, i: usize, name: &str, node: &Value, reasons: &mut Vec<String>) -> Vec<ModelInput> {
    let mut out = Vec::new();
    for (j, input) in node["inputs"].as_array().into_iter().flatten().enumerate() {
        let Some(r) = input.get("model") else { continue };
        let at = format!("/spec/nodes/{i}/inputs/{j}/model");
        if node["executes"] != "program" {
            reasons.push(format!(
                "{at}: {MODEL_INPUT_ON_AGENT}: {name} is an agent node and declares the input {{model: {}}}: an agent's inputs enter its model's \
                 context, where a model's weights mean nothing; only a program node reads a Model's weights",
                r.as_str().unwrap_or_default()
            ));
            continue;
        }
        let (resolved, manifest) = match resolve(db, project, "Model", r.as_str().unwrap_or_default()) {
            Ok(found) => found,
            Err(e) => {
                reasons.push(format!("{at}: {e}"));
                continue;
            }
        };
        let (model, version) = resolved.rsplit_once('@').map(|(n, v)| (n.to_string(), v.parse::<u64>().unwrap_or(0))).unwrap_or((resolved.clone(), 0));
        let Some(weights) = manifest["spec"]["weights"].as_str().map(str::to_string) else {
            reasons.push(format!(
                "{at}: {MODEL_HAS_NO_WEIGHTS}: {name} reads the Model {model}, whose version {version} has no weights: an endpoint serves \
                 requests, it does not hand over weights"
            ));
            continue;
        };
        match db.servable(&weights) {
            Ok(true) => out.push(ModelInput { name: model, version, weights }),
            Ok(false) => reasons.push(format!(
                "{at}: {WEIGHTS_NOT_STORED}: {name} reads the Model {model}, whose version {version} gives the weights {weights}, and the \
                 store holds no artifact of that digest"
            )),
            Err(e) => reasons.push(format!("{at}: {e}")),
        }
    }
    out
}

/// What refuses a node's use of an outside tool or model (FS-308): the owner has approved no version
/// of it for the job's project, or not the one resolved, `outside-not-approved` naming the node, the
/// kind, the name, the version and the project. An object not marked outside needs nothing.
fn outside_reasons(db: &Db, project: &str, at: &str, node: &str, resolved: &str, manifest: &Value) -> Vec<String> {
    if manifest["spec"]["outside"] != true {
        return vec![];
    }
    let kind = manifest["kind"].as_str().unwrap_or_default();
    let (name, version) = parse_ref(resolved).unwrap_or_default();
    let version = version.unwrap_or_default();
    match db.outside_approval(kind, &name, version, project) {
        Ok(Some(d)) if d == spec_digest(manifest) => vec![],
        Ok(_) => vec![format!(
            "{at}: outside-not-approved: the node {node} uses the {kind} {name} version {version}, marked as from outside the trust boundary, and the owner has not approved that version for the project {project}"
        )],
        Err(e) => vec![format!("{at}: {e}")],
    }
}

/// The digest of an object's version, as its versions list it: of its spec.
pub fn spec_digest(manifest: &Value) -> String {
    format!("sha256:{}", canon::sha256(&canon::to_vec(&manifest["spec"])))
}

/// What a Tool's manifest references and the schema cannot check: its credential names a
/// registered Secret, and its compensating tool a registered Tool.
pub fn tool_reasons(db: &Db, project: &str, m: &Value) -> Vec<String> {
    let spec = &m["spec"];
    let mut out = Vec::new();
    // `inbox` is drome's own channel: a policy's `notify: inbox` never means a Tool (FS-425).
    if m["metadata"]["name"] == crate::questions::INBOX {
        out.push(format!("reserved-name: /metadata/name: {} is reserved: it is drome's own notification channel, never a Tool", crate::questions::INBOX));
    }
    // A credential is a secret name resolved in the project of the attempt that calls the tool
    // (FS-302): a tool of `shared` is called from every project, so its secret is not looked
    // for here.
    if let Some(r) = spec["credential"].as_str().filter(|_| project != crate::db::SHARED) {
        if let Err(e) = resolve(db, project, "Secret", r) {
            out.push(format!("/spec/credential: {e}"));
        }
    }
    // Each compensation, the Tool's or each call's, names a registered Tool, and of a server Tool
    // a call it lists (11.1, FS-887).
    let name = m["metadata"]["name"].as_str().unwrap_or_default();
    let mut compensations = vec![("/spec/compensation/tool".to_string(), spec["compensation"]["tool"].clone())];
    for (call, c) in spec["calls"].as_object().into_iter().flatten() {
        compensations.push((format!("/spec/calls/{call}/compensation/tool"), c["compensation"]["tool"].clone()));
    }
    for (at, r) in compensations {
        let Some(r) = r.as_str() else { continue };
        if let Err(e) = resolve_tool(db, project, r) {
            out.push(format!("{at}: {e}"));
        }
    }
    let calls_of = |r: &str| resolve(db, project, "Tool", r).ok().map(|(resolved, manifest)| {
        let n = parse_ref(&resolved).map(|(n, _)| n).unwrap_or_default();
        crate::server_tools::call_names(&n, &manifest["spec"])
    });
    out.extend(crate::server_tools::version_reasons(name, spec, &calls_of));
    // A VM sandbox's disk, and its key, are items a Dataset holds, pinned by digest (1.15, FS-657).
    for field in ["disk", "key"] {
        if let Some(digest) = spec["vm"][field].as_str() {
            if !matches!(db.dataset_holding(digest), Ok(Some(_))) {
                out.push(format!("unknown-item: /spec/vm/{field}: no Dataset holds an item {digest}"));
            }
        }
    }
    // A compensation command is for drome's ssh Tool alone (1.14, FS-653).
    if spec["compensation"]["command"].is_string() && !crate::definitions::is_ssh(spec) {
        out.push("/spec/compensation/command: a compensation command is for drome's ssh Tool alone, `endpoint: drome:ssh`".into());
    }
    out
}

/// A reference that names no pair, as admission refuses it: `unknown-call` first, naming the node
/// and the reference, for a call its Tool does not list (FS-885).
fn unknown_call_named(at: &str, node: &str, reference: &str, e: String) -> String {
    if e.contains(crate::server_tools::UNKNOWN_CALL) {
        format!("{}: {at}: the node {node} names {reference}: {e}", crate::server_tools::UNKNOWN_CALL)
    } else {
        format!("{at}: {e}")
    }
}

/// The pairs a Tool reference names (11.1): each `<tool>@<version>[.<call>]` with the Tool's
/// manifest, its spec that of the pair. A server Tool's reference with no call is each call it
/// lists (FS-877); `<tool>.<call>` for a call the version does not list is `unknown-call`.
pub fn resolve_tool(db: &Db, project: &str, r: &str) -> Result<Vec<(String, Value)>, String> {
    let (tool, call) = crate::server_tools::split_ref(r);
    let (resolved, manifest) = resolve(db, project, "Tool", tool)?;
    let (name, version) = parse_ref(&resolved)?;
    let version = version.unwrap_or_default();
    let spec = &manifest["spec"];
    if !crate::server_tools::is_server(spec) {
        return match call {
            None => Ok(vec![(resolved, manifest)]),
            Some(_) => Err(format!("{}: {r}: the Tool {name} is one of drome's own Tools, which lists no calls", crate::server_tools::UNKNOWN_CALL)),
        };
    }
    let names = crate::server_tools::call_names(&name, spec);
    let wanted = match call {
        Some(c) if names.iter().any(|n| n == c) => vec![c.to_string()],
        Some(c) => {
            return Err(format!("{}: {r}: the Tool {name} version {version} lists no call {c}, only {}", crate::server_tools::UNKNOWN_CALL, names.join(", ")));
        }
        None => names,
    };
    Ok(wanted
        .into_iter()
        .filter_map(|c| {
            let mut m = manifest.clone();
            m["spec"] = crate::server_tools::pair_spec(&name, spec, &c)?;
            Some((crate::server_tools::pair_ref(&name, version, Some(&c)), m))
        })
        .collect())
}

/// The canonical bytes of a manifest as admitted: what the `admitted` record's digest names.
pub fn declaration_bytes(m: &Value) -> Vec<u8> {
    canon::to_vec(m)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_reason_written_as_an_object_is_answered_as_one() {
        let r = crate::canon::to_string(&json!({"code": "output-declaration", "node": "n1", "output": "a", "reason": "x"}));
        let got = reasons_json(&[r, "/spec: plain".into(), "{not json".into()]);
        assert_eq!(got[0]["node"], "n1");
        assert_eq!(got[0]["output"], "a");
        assert_eq!(got[1], "/spec: plain");
        assert_eq!(got[2], "{not json");
    }

    /// Admission as drome runs it, with a channel for a person (FS-354).
    fn admit_job(db: &Db, declaration_digest: &str, m: &Value) -> Result<AdmittedJob, Vec<String>> {
        admit_with_channel(db, declaration_digest, m)
    }

    fn tool(spec: Value) -> Value {
        json!({"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": "probe-reads", "version": 1}, "spec": spec})
    }

    fn job() -> Value {
        json!({"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1},
               "spec": {"nodes": [{"name": "n1", "executes": "agent", "model": "tm", "tools": ["probe-reads"],
                                   "instructions": "i", "task": "t",
                                   "output": {"schema": {}, "strength": "schema"}}],
                        "result": "n1", "accepts": {"person": true},
                        "budget": {"costCapUsd": 1000, "deadlineSeconds": 86400}}})
    }

    #[test]
    fn the_least_a_job_carries_validates_and_is_built() {
        let a = Admission::new();
        assert_eq!(a.schema_reasons(&job()), Vec::<String>::new());
        assert_eq!(early_reasons(&job()), Vec::<String>::new());
    }

    #[test]
    fn an_agent_node_needs_its_instructions_and_task() {
        let mut m = job();
        m["spec"]["nodes"][0].as_object_mut().unwrap().remove("instructions");
        m["spec"]["nodes"][0].as_object_mut().unwrap().remove("task");
        let reasons = Admission::new().schema_reasons(&m);
        assert!(reasons.iter().any(|r| r.contains("instructions")), "{reasons:?}");
        assert!(reasons.iter().any(|r| r.contains("task")), "{reasons:?}");
    }

    #[test]
    fn schema_errors_are_all_given() {
        let a = Admission::new();
        let mut m = job();
        m["spec"]["surprise"] = json!(1);
        m["metadata"]["version"] = json!(0);
        let reasons = a.schema_reasons(&m);
        assert!(reasons.len() >= 2, "{reasons:?}");
    }

    #[test]
    fn an_option_not_yet_built_is_refused_by_name() {
        let mut m = job();
        // Every field of a node's resources is built from area 7.3; one no area builds is refused.
        m["spec"]["nodes"][0]["resources"] = json!({"cpus": 2, "memoryMiB": 64, "gpuKind": "k", "maxRunSeconds": 1, "disks": 1});
        let reasons = early_reasons(&m);
        assert_eq!(reasons.len(), 1, "{reasons:?}");
        assert!(reasons[0].starts_with("/spec/nodes/0/resources/disks"), "{reasons:?}");
        m["spec"]["nodes"][0].as_object_mut().unwrap().remove("resources");
        m["spec"]["nodes"][0]["registers"] = json!({"kind": "Skill", "name": "sk"});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
    }

    #[test]
    fn a_model_at_an_endpoint_needs_the_model_it_asks_for() {
        let a = Admission::new();
        let model = |spec: Value| json!({"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": "m1", "version": 1}, "spec": spec});
        let price = json!({"inputPerMTok": 0, "outputPerMTok": 0});
        let reasons = a.schema_reasons(&model(json!({"endpoint": "http://h/v1", "contextWindow": 1, "price": price})));
        assert!(reasons.iter().any(|r| r.starts_with("/spec: ") && r.contains("\"model\"")), "{reasons:?}");
        let m = model(json!({"model": "qwen/qwen3.8-27b:free", "endpoint": "http://h/v1", "contextWindow": 1, "price": price}));
        assert_eq!((a.schema_reasons(&m), early_reasons(&m)), (vec![], vec![]));
        // Weights and no endpoint, as registration makes a version (FS-331), ask for nothing.
        let m = model(json!({"weights": "a".repeat(64), "contextWindow": 1, "price": price}));
        assert_eq!(a.schema_reasons(&m), Vec::<String>::new());
    }

    #[test]
    fn an_acts_tool_needs_its_compensation_by_the_schema() {
        let a = Admission::new();
        // A server Tool's class is its call's (11.1, FS-872), and a server Tool lists its calls (FS-870).
        let m = tool(json!({"endpoint": "mcp://127.0.0.1:1/mcp", "calls": {"probe-reads": {"class": "acts"}}}));
        assert!(!a.schema_reasons(&m).is_empty());
        let m = tool(json!({"endpoint": "mcp://127.0.0.1:1/mcp", "calls": {"probe-reads": {"class": "reads"}}}));
        assert_eq!(a.schema_reasons(&m), Vec::<String>::new());
        let m = tool(json!({"class": "reads", "endpoint": "mcp://127.0.0.1:1/mcp"}));
        assert!(a.schema_reasons(&m).iter().any(|r| r.contains("calls")), "a server Tool with no calls");
    }

    #[test]
    fn a_kind_not_built_is_refused() {
        let m = json!({"apiVersion": "drome/v0", "kind": "Widget", "metadata": {"name": "p", "version": 1}, "spec": {}});
        assert!(early_reasons(&m)[0].contains("Widget"));
        let m = json!({"apiVersion": "drome/v0", "kind": "Template", "metadata": {"name": "p", "version": 1}, "spec": {"job": {}}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let m = json!({"apiVersion": "drome/v0", "kind": "Role", "metadata": {"name": "p", "version": 1}, "spec": {"instructions": "i"}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let m = json!({"apiVersion": "drome/v0", "kind": "Policy", "metadata": {"name": "p", "version": 1}, "spec": {"maxResources": {}}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let m = json!({"apiVersion": "drome/v0", "kind": "Check", "metadata": {"name": "p", "version": 1}, "spec": {"resources": {"gpus": 1}}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let m = json!({"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": "p", "version": 1}, "spec": {"model": "e", "endpoint": "e", "weights": "w"}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let m = json!({"apiVersion": "drome/v0", "kind": "Project", "metadata": {"name": "p", "version": 1}, "spec": {"members": [], "acceptsExportsFrom": ["q"]}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let m = json!({"apiVersion": "drome/v0", "kind": "Dataset", "metadata": {"name": "p", "version": 1}, "spec": {"labels": {}}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
    }

    #[test]
    fn a_node_reading_a_dataset_its_model_may_not_see_is_refused() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        for m in ["ml", "mr"] {
            db.register("Model", m, 1, &json!({"spec": {}})).unwrap();
        }
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        db.register("Policy", "p", 1, &json!({"spec": {"placement": [{"confidentiality": "private", "models": ["ml"], "tools": ["probe-reads"]}]}}))
            .unwrap();
        let private = json!({"labels": {"confidentiality": {"level": "private", "principal": "p-4711"}, "use": [], "integrity": "trusted"}});
        db.register("Dataset", "ds-private", 1, &json!({"spec": private})).unwrap();
        let mut m = job();
        m["spec"]["policy"] = json!("p");
        m["spec"]["nodes"][0]["model"] = json!("mr");
        m["spec"]["nodes"][0]["inputs"] = json!([{"dataset": "ds-private"}]);
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert_eq!(reasons.len(), 1, "{reasons:?}");
        assert!(reasons[0].starts_with("/spec/nodes/0/model: n1") && reasons[0].contains("mr") && reasons[0].contains("private"), "{reasons:?}");
        m["spec"]["nodes"][0]["model"] = json!("ml");
        let body = &admit_job(&db, "d", &m).unwrap().records[0].body;
        assert_eq!(body["nodes"][0]["datasets"], json!(["ds-private"]));
        m["spec"]["nodes"][0]["inputs"] = json!([{"dataset": "nothing"}]);
        assert!(admit_job(&db, "d", &m).err().unwrap()[0].contains("no Dataset nothing"));
    }

    #[test]
    fn a_model_input_is_resolved_to_its_weights_on_a_program_node_alone() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        db.register("Dataset", "base-weights", 1, &json!({"spec": {}})).unwrap();
        let stored = canon::sha256(b"the weights");
        db.import("base-weights", 1, &stored, "owner").unwrap();
        let never = canon::sha256(b"never imported");
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Model", "mw", 1, &json!({"spec": {"weights": stored}})).unwrap();
        db.register("Model", "mw", 2, &json!({"spec": {"weights": never}})).unwrap();
        db.register("Model", "remote", 1, &json!({"spec": {"endpoint": "http://127.0.0.1:1/v1"}})).unwrap();
        let program = |input: &str| {
            let mut m = job();
            m["spec"]["nodes"][0] = json!({"name": "t1", "executes": "program", "program": {"image": "i", "command": ["/bin/true"]},
                                           "tools": [], "inputs": [{"model": input}], "output": {"schema": {}, "strength": "schema"}});
            m["spec"]["result"] = json!("t1");
            m
        };
        // Resolved to one version and its weights, ready after the node's other inputs (FS-546).
        let body = &admit_job(&db, "d", &program("mw@1")).unwrap().records[0].body;
        assert_eq!(body["nodes"][0]["models"], json!([{"name": "mw", "version": 1, "weights": stored}]));
        // Weights the store does not hold are refused, naming the node, the Model and the digest (FS-557).
        let reasons = admit_job(&db, "d", &program("mw")).err().unwrap();
        assert!(reasons.len() == 1 && reasons[0].contains(WEIGHTS_NOT_STORED) && reasons[0].contains("t1") && reasons[0].contains("mw")
            && reasons[0].contains(&never), "{reasons:?}");
        // A version with no weights names the node and the Model (FS-547).
        let reasons = admit_job(&db, "d", &program("remote")).err().unwrap();
        assert!(reasons.len() == 1 && reasons[0].contains(MODEL_HAS_NO_WEIGHTS) && reasons[0].contains("t1") && reasons[0].contains("remote"), "{reasons:?}");
        // An unknown Model is refused as any unknown reference is.
        assert!(admit_job(&db, "d", &program("nothing")).err().unwrap()[0].contains("no such Model"));
        // An agent node declaring one is refused, naming it (FS-556).
        let mut m = job();
        m["spec"]["nodes"][0]["inputs"] = json!([{"model": "mw@1"}]);
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert!(reasons.len() == 1 && reasons[0].contains(MODEL_INPUT_ON_AGENT) && reasons[0].contains("n1"), "{reasons:?}");
    }

    #[test]
    fn a_declassify_node_is_an_effect() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        let mut m = job();
        m["spec"]["nodes"][0]["graphRole"] = json!("declassify");
        m["spec"]["nodes"][0]["declassifyTo"] = json!({"confidentiality": {"level": "internal"}});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        assert_eq!(admit_job(&db, "d", &m).unwrap().records[0].body["nodes"][0]["kind"], "effect");
    }

    fn contract_db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tj", 1, &json!({"spec": {}})).unwrap();
        db.register("Check", "measured", 1, &json!({"spec": {"falsePositiveRate": 0.01, "validatedCandidates": 10}})).unwrap();
        db.register("Check", "loose", 1, &json!({"spec": {}})).unwrap();
        db.register("Check", "wrong", 1, &json!({"spec": {"falsePositiveRate": 0.01, "validatedCandidates": 10, "flagged": true}})).unwrap();
        (dir, db)
    }

    #[test]
    fn a_contract_decides_by_something_measured() {
        let (_d, db) = contract_db();
        let reasons = |c: Value| contract_reasons(&db, crate::db::DEFAULT, &c, "/spec/accepts").err().unwrap_or_default();
        // One unvalidated check, or two, and nothing else: refused (FS-263).
        for c in [json!({"checks": ["loose"]}), json!({"checks": ["loose", "loose@1"]})] {
            let r = reasons(c);
            assert!(r.len() == 1 && r[0].contains("FS-263"), "{r:?}");
        }
        // A measured check, a judge or a person is something to decide by.
        assert!(contract_reasons(&db, crate::db::DEFAULT, &json!({"checks": ["loose", "measured"]}), "/a").is_ok());
        assert!(contract_reasons(&db, crate::db::DEFAULT, &json!({"person": true}), "/a").is_ok());
        let judged = json!({"checks": ["loose"], "judge": "tj", "judgeMeasured": {"falsePositiveRate": 0.05, "measuredCases": 200}});
        assert_eq!(contract_reasons(&db, crate::db::DEFAULT, &judged, "/a").unwrap(), ResolvedContract { checks: vec!["loose@1".into()], judge: Some("tj@1".into()) });
        // An unmeasured judge never has the last word, unless a person follows it (FS-373).
        let r = reasons(json!({"checks": ["loose"], "judge": "tj"}));
        assert!(r.len() == 1 && r[0].contains("FS-373"), "{r:?}");
        assert!(contract_reasons(&db, crate::db::DEFAULT, &json!({"checks": ["loose"], "judge": "tj", "person": true}), "/a").is_ok());
        // Half a measurement is refused (FS-351).
        let r = reasons(json!({"judge": "tj", "person": true, "judgeMeasured": {"falsePositiveRate": 0.05}}));
        assert!(r.len() == 1 && r[0].contains("measuredCases") && r[0].contains("FS-351"), "{r:?}");
    }

    #[test]
    fn a_contract_names_what_is_registered_and_not_flagged() {
        let (_d, db) = contract_db();
        let r = contract_reasons(&db, crate::db::DEFAULT, &json!({"checks": ["nothing"], "person": true}), "/spec/accepts").unwrap_err();
        assert!(r.len() == 1 && r[0].starts_with("/spec/accepts/checks/0") && r[0].contains("nothing"), "{r:?}");
        let r = contract_reasons(&db, crate::db::DEFAULT, &json!({"checks": ["wrong"]}), "/spec/accepts").unwrap_err();
        assert!(r.iter().any(|r| r.contains("flagged")), "{r:?}");
        let r = contract_reasons(&db, crate::db::DEFAULT, &json!({"judge": "absent", "person": true}), "/spec/accepts").unwrap_err();
        assert!(r.len() == 1 && r[0].starts_with("/spec/accepts/judge"), "{r:?}");
        let r = contract_reasons(&db, crate::db::DEFAULT, &json!({"person": true, "surprise": 1}), "/spec/accepts").unwrap_err();
        assert!(r.len() == 1 && r[0].contains("surprise"), "{r:?}");
    }

    #[test]
    fn a_contracts_digest_is_that_of_its_canonical_json() {
        let a = json!({"checks": ["c"], "person": true});
        let b = json!({"person": true, "checks": ["c"]});
        assert_eq!(contract_digest(&a), contract_digest(&b));
        assert_ne!(contract_digest(&a), contract_digest(&json!({"person": true})));
        assert!(canon::is_digest(&contract_digest(&a)));
    }

    #[test]
    fn the_result_node_is_not_fanned_out() {
        let nodes = json!([{"name": "n1", "width": 3}, {"name": "n2", "width": {"auto": true, "max": 4}}, {"name": "f1"}]);
        let nodes = nodes.as_array().unwrap();
        let r = result_reasons(nodes, "n1");
        assert!(r.len() == 1 && r[0].starts_with("/spec/nodes/0/width") && r[0].contains("width of 3"), "{r:?}");
        let r = result_reasons(nodes, "n2");
        assert!(r.len() == 1 && r[0].contains("at most 4"), "{r:?}");
        // A fuse is the end of fanned-out work, and a node the job does not have is another rule's.
        assert!(result_reasons(nodes, "f1").is_empty());
        assert!(result_reasons(nodes, "missing").is_empty());
    }

    #[test]
    fn manifests_arrive_as_yaml_streams_or_json() {
        assert_eq!(parse_manifests(b"[{\"a\": 1}, {\"b\": 2}]").unwrap().len(), 2);
        assert_eq!(parse_manifests(b"a: 1\n---\nb: 2\n").unwrap().len(), 2);
        assert!(parse_manifests(b"").is_err());
    }

    #[test]
    fn references_resolve_to_exact_versions_and_nodes_get_their_kind() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        db.register("Tool", "probe-acts", 1, &json!({"spec": {"class": "acts"}})).unwrap();
        let a = admit_job(&db, "d", &job()).unwrap();
        let body = &a.records[0].body;
        assert_eq!(body["nodes"][0]["kind"], "derivation");
        assert_eq!(body["nodes"][0]["model"], "tm@1");
        assert_eq!(body["nodes"][0]["tools"], json!(["probe-reads@1"]));
        let mut m = job();
        m["spec"]["nodes"][0]["tools"] = json!(["probe-acts"]);
        assert_eq!(admit_job(&db, "d", &m).unwrap().records[0].body["nodes"][0]["kind"], "effect");
        m["spec"]["nodes"][0]["tools"] = json!(["nothing"]);
        m["spec"]["result"] = json!("n2");
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert_eq!(reasons.len(), 2, "{reasons:?}");
    }

    #[test]
    fn a_node_declared_an_effect_is_one_and_a_proposed_act_makes_none() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        db.register("Tool", "probe-acts", 1, &json!({"spec": {"class": "acts"}})).unwrap();
        let mut m = job();
        m["spec"]["nodes"][0]["touches"] = json!("effect");
        assert_eq!(admit_job(&db, "d", &m).unwrap().records[0].body["nodes"][0]["kind"], "effect");
        let mut m = job();
        m["spec"]["nodes"][0]["proposes"] = json!(["probe-acts"]);
        let body = &admit_job(&db, "d", &m).unwrap().records[0].body;
        assert_eq!(body["nodes"][0]["kind"], "derivation");
        assert_eq!(body["policy"], "base@1");
    }

    /// j1 with a proposer p1 and a program effect node c1 carrying out its proposals.
    fn carrying_job() -> Value {
        let mut m = job();
        m["spec"]["nodes"][0]["proposes"] = json!(["probe-acts"]);
        m["spec"]["nodes"][0]["name"] = json!("p1");
        m["spec"]["result"] = json!("p1");
        m["spec"]["nodes"].as_array_mut().unwrap().push(json!({
            "name": "c1", "executes": "program", "program": {"image": "i", "command": ["/bin/true"]},
            "tools": ["probe-acts"], "touches": "effect", "carriesOut": "p1",
            "output": {"schema": {}, "strength": "schema"}}));
        m
    }

    #[test]
    fn a_program_effect_node_carries_out_a_proposers_proposals() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        db.register("Tool", "probe-acts", 1, &json!({"spec": {"class": "acts"}})).unwrap();
        let m = carrying_job();
        assert_eq!(Admission::new().schema_reasons(&m), Vec::<String>::new());
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let body = &admit_job(&db, "d", &m).unwrap().records[0].body;
        assert_eq!(body["nodes"][1]["carriesOut"], "p1");
        assert_eq!(body["nodes"][1]["kind"], "effect");
        assert!(body["nodes"][0].get("carriesOut").is_none());

        // Only a program effect node may, by the schema.
        let mut m = carrying_job();
        m["spec"]["nodes"][1].as_object_mut().unwrap().remove("touches");
        assert!(!Admission::new().schema_reasons(&m).is_empty());

        // It names another node of the job, one that proposes something.
        for (target, says) in [("c1", "its own"), ("p9", "not a node"), ("p1", "declares nothing under proposes")] {
            let mut m = carrying_job();
            m["spec"]["nodes"][1]["carriesOut"] = json!(target);
            if target == "p1" {
                m["spec"]["nodes"][0].as_object_mut().unwrap().remove("proposes");
            }
            let reasons = admit_job(&db, "d", &m).err().unwrap_or_default();
            assert!(reasons.iter().any(|r| r.starts_with("/spec/nodes/1/carriesOut") && r.contains(says)), "{target}: {reasons:?}");
        }

        // It is an edge: a proposer reading its carrier's output makes a cycle.
        let mut m = carrying_job();
        m["spec"]["nodes"][0]["inputs"] = json!([{"from": "c1"}]);
        let reasons = admit_job(&db, "d", &m).err().unwrap_or_default();
        assert!(reasons.iter().any(|r| r.contains("p1, c1 form a cycle")), "{reasons:?}");
    }

    #[test]
    fn pre_approval_by_target_needs_a_target_argument() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "acts"}})).unwrap();
        let mut m = job();
        m["spec"]["nodes"][0]["approval"] =
            json!({"mode": "preApproved", "tools": ["probe-reads"], "targets": ["rig-01"], "count": 2});
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert!(reasons[0].contains("targetArg"), "{reasons:?}");
        db.register("Tool", "probe-reads", 2, &json!({"spec": {"class": "acts", "targetArg": "device"}})).unwrap();
        assert!(admit_job(&db, "d", &m).is_ok());
        // With no targets, by count alone: refused for a tool that names a targetArg, naming it
        // (FS-944), admitted for one that names none (FS-943).
        m["spec"]["nodes"][0]["approval"] = json!({"mode": "preApproved", "tools": ["probe-reads"], "count": 2});
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert!(reasons.iter().any(|r| r.contains("probe-reads") && r.contains("no targets")), "{reasons:?}");
        db.register("Tool", "probe-reads", 3, &json!({"spec": {"class": "acts"}})).unwrap();
        assert!(admit_job(&db, "d", &m).is_ok());
    }

    #[test]
    fn a_budget_larger_than_the_window_is_refused_naming_the_node() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {"contextWindow": 32768}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        let mut m = job();
        m["spec"]["nodes"][0]["context"] = json!({"budget": 40000});
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert!(reasons.iter().any(|r| r.contains("n1") && r.contains("40000") && r.contains("32768")), "{reasons:?}");
        m["spec"]["nodes"][0]["context"] = json!({"budget": 32768});
        assert!(admit_job(&db, "d", &m).is_ok());
    }

    /// FS-455: a node's `maxTokens` is at most the window of each Model it may run on, its own and
    /// an escalation's; a `budget` of `maxTokens` alone is valid (SCHEMA.yaml, area 1.8).
    #[test]
    fn a_max_tokens_beyond_a_window_is_refused_naming_the_node() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {"contextWindow": 32768}})).unwrap();
        db.register("Model", "small", 1, &json!({"spec": {"contextWindow": 4096}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        let mut m = job();
        m["spec"]["nodes"][0]["budget"] = json!({"maxTokens": 32768});
        assert!(admit_job(&db, "d", &m).is_ok());
        m["spec"]["nodes"][0]["budget"] = json!({"maxTokens": 32769});
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert!(reasons.iter().any(|r| r.starts_with("/spec/nodes/0/budget/maxTokens: n1 ") && r.contains("32769") && r.contains("32768")), "{reasons:?}");
        // On an escalation's Model too.
        m["spec"]["nodes"][0]["budget"] = json!({"maxTokens": 8000});
        m["spec"]["nodes"][0]["recovery"] = json!({"capability": {"pool": ["small"]}});
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert!(reasons.iter().any(|r| r.contains("n1") && r.contains("4096") && r.contains("small@1")), "{reasons:?}");
        // A budget declares at least one of its fields.
        m["spec"]["nodes"][0].as_object_mut().unwrap().remove("recovery");
        let a = Admission::new();
        m["spec"]["nodes"][0]["budget"] = json!({"maxTokens": 50});
        assert_eq!(a.schema_reasons(&m), Vec::<String>::new());
        m["spec"]["nodes"][0]["budget"] = json!({});
        assert!(!a.schema_reasons(&m).is_empty());
    }

    #[test]
    fn a_contract_names_registered_checks_at_exact_versions() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        let mut m = job();
        m["spec"]["nodes"][0]["output"] =
            json!({"schema": {}, "invariants": ["inv-nonempty"], "checks": ["chk-runs"], "strength": "executable"});
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert_eq!(reasons.len(), 2, "{reasons:?}");
        db.register("Check", "inv-nonempty", 1, &json!({"spec": {}})).unwrap();
        db.register("Check", "chk-runs", 3, &json!({"spec": {}})).unwrap();
        let body = &admit_job(&db, "d", &m).unwrap().records[0].body;
        assert_eq!(body["nodes"][0]["invariants"], json!(["inv-nonempty@1"]));
        assert_eq!(body["nodes"][0]["checks"], json!(["chk-runs@3"]));
        m["spec"]["nodes"][0]["output"] = json!({"schema": {"type": 12}, "strength": "schema"});
        assert!(admit_job(&db, "d", &m).err().unwrap()[0].starts_with("/spec/nodes/0/output/schema"));
    }

    #[test]
    fn a_contract_must_hold_the_strength_it_declares() {
        let a = Admission::new();
        for (output, ok) in [
            (json!({"schema": {}, "strength": "schema"}), true),
            (json!({"invariants": ["c"], "strength": "schema"}), false),
            (json!({"schema": {}, "strength": "invariants"}), false),
            (json!({"schema": {}, "strength": "executable"}), false),
            (json!({"checks": ["c"], "strength": "executable"}), true),
        ] {
            let mut m = job();
            m["spec"]["nodes"][0]["output"] = output.clone();
            assert_eq!(a.schema_reasons(&m).is_empty(), ok, "{output}");
        }
        let mut m = job();
        m["spec"]["nodes"][0].as_object_mut().unwrap().remove("output");
        assert!(!a.schema_reasons(&m).is_empty());
    }

    #[test]
    fn a_check_node_a_fuse_with_its_checks_and_a_flag_are_built() {
        let mut m = job();
        m["spec"]["nodes"][0]["graphRole"] = json!("check");
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        m["spec"]["nodes"][0]["graphRole"] = json!("fuse");
        m["spec"]["nodes"][0]["fuse"] = json!({"of": "w1", "mode": "select", "judge": "tj", "checks": ["c"]});
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let check = json!({"apiVersion": "drome/v0", "kind": "Check", "metadata": {"name": "c", "version": 1},
                           "spec": {"runs": {"image": "i", "command": ["true"]}, "falsePositiveRate": 0.01, "validatedCandidates": 4}});
        assert_eq!(early_reasons(&check), Vec::<String>::new());
        let mut flagged = check.clone();
        flagged["spec"]["flagged"] = json!(false);
        assert_eq!(early_reasons(&flagged), Vec::<String>::new());
    }

    #[test]
    fn each_refusal_of_a_fuse_names_it_and_what_it_is_about() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Model", "tj", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-acts", 1, &json!({"spec": {"class": "acts"}})).unwrap();
        db.register("Check", "chk-schema", 1, &json!({"spec": {"falsePositiveRate": 0.01, "validatedCandidates": 4}})).unwrap();
        db.register("Check", "chk-bare", 1, &json!({"spec": {}})).unwrap();
        let fuse = |fuse: Value, tools: Value| {
            json!([{"name": "w1", "width": 3}, {"name": "f1", "graphRole": "fuse", "fuse": fuse, "tools": tools}])
        };
        let refused = |nodes: Value| fuse_reasons(&db, crate::db::DEFAULT, nodes.as_array().unwrap());
        assert!(refused(fuse(json!({"of": "w1", "mode": "select", "checks": ["chk-schema"], "judge": "tj"}), json!([]))).is_empty());
        let r = refused(fuse(json!({"of": "w1", "mode": "select"}), json!([])));
        assert!(r.len() == 1 && r[0].contains("f1") && r[0].contains("neither"), "{r:?}");
        let r = refused(fuse(json!({"of": "w1", "mode": "firstPass", "checks": ["chk-schema"], "judge": "tj"}), json!([])));
        assert!(r.len() == 1 && r[0].contains("f1") && r[0].contains("tj"), "{r:?}");
        let r = refused(fuse(json!({"of": "w1", "mode": "firstPass", "checks": ["chk-bare"]}), json!([])));
        assert!(r.len() == 1 && r[0].contains("f1") && r[0].contains("chk-bare"), "{r:?}");
        assert!(refused(fuse(json!({"of": "w1", "mode": "firstPass", "checks": ["chk-schema"]}), json!([]))).is_empty());
        let r = refused(fuse(json!({"of": "w1", "mode": "synthesise", "checks": ["chk-schema"]}), json!([])));
        assert!(r.len() == 1 && r[0].contains("f1") && r[0].contains("judge"), "{r:?}");
        let r = refused(fuse(json!({"of": "w1", "mode": "select", "judge": "tj"}), json!(["probe-acts"])));
        assert!(r.len() == 1 && r[0].contains("f1") && r[0].contains("probe-acts"), "{r:?}");
        let r = refused(fuse(json!({"of": "w1", "mode": "select", "checks": ["nothing"]}), json!([])));
        assert!(r.len() == 1 && r[0].contains("f1") && r[0].contains("nothing"), "{r:?}");
    }

    #[test]
    fn checks_are_used_only_as_far_as_they_were_validated_and_never_flagged() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Check", "chk-schema", 1, &json!({"spec": {"falsePositiveRate": 0.01, "validatedCandidates": 3}})).unwrap();
        db.register("Check", "chk-bare", 1, &json!({"spec": {}})).unwrap();
        db.register("Check", "chk-bare2", 1, &json!({"spec": {}})).unwrap();
        let nodes = |width: Value, fuse: Value| json!([{"name": "w1", "width": width}, {"name": "f1", "graphRole": "fuse", "fuse": fuse}]);
        let refused = |nodes: Value| check_reasons(&db, crate::db::DEFAULT, nodes.as_array().unwrap());
        // FS-195: validated for 3, at a width of 3 and not of 5, nor of a range up to 5.
        assert!(refused(nodes(json!(3), json!({"of": "w1", "checks": ["chk-schema"], "judge": "tj"}))).is_empty());
        for width in [json!(5), json!({"auto": true, "max": 5})] {
            let r = refused(nodes(width, json!({"of": "w1", "checks": ["chk-schema"], "judge": "tj"})));
            assert!(r.len() == 1 && ["f1", "chk-schema@1", "3 candidates", "5"].iter().all(|n| r[0].contains(n)), "{r:?}");
        }
        // FS-196: unvalidated checks alone, one or two, and not with a judge; an unvalidated check
        // has no number for FS-195 to bound.
        let r = refused(nodes(json!(5), json!({"of": "w1", "checks": ["chk-bare"]})));
        assert!(r.len() == 1 && r[0].contains("f1") && r[0].contains("cannot decide alone"), "{r:?}");
        let r = refused(nodes(json!(3), json!({"of": "w1", "checks": ["chk-bare", "chk-bare2"]})));
        assert!(r.len() == 1 && r[0].contains("chk-bare, chk-bare2"), "{r:?}");
        assert!(refused(nodes(json!(5), json!({"of": "w1", "checks": ["chk-bare"], "judge": "tj"}))).is_empty());
        assert!(refused(nodes(json!(3), json!({"of": "w1", "checks": ["chk-bare", "chk-schema"]}))).is_empty());
        // FS-197: a flag on the newest version refuses every version, in a fuse and in a contract,
        // until a later version comes without it.
        db.register("Check", "chk-schema", 2, &json!({"spec": {"falsePositiveRate": 0.01, "validatedCandidates": 3, "flagged": true}})).unwrap();
        assert_eq!(flagged(&db, crate::db::DEFAULT, "chk-schema"), Some(2));
        for c in ["chk-schema", "chk-schema@1"] {
            let r = refused(nodes(json!(3), json!({"of": "w1", "checks": [c], "judge": "tj"})));
            assert!(r.len() == 1 && ["f1", c, "chk-schema@2", "flagged"].iter().all(|n| r[0].contains(n)), "{r:?}");
        }
        let contract = json!([{"name": "n1", "output": {"schema": {}, "invariants": ["chk-bare"], "checks": ["chk-schema"]}}]);
        let r = refused(contract.clone());
        assert!(r.len() == 1 && r[0].starts_with("/spec/nodes/0/output/checks/0: n1"), "{r:?}");
        db.register("Check", "chk-schema", 3, &json!({"spec": {"falsePositiveRate": 0.01, "validatedCandidates": 3}})).unwrap();
        assert_eq!(flagged(&db, crate::db::DEFAULT, "chk-schema"), None);
        assert!(refused(contract).is_empty());
        assert!(refused(nodes(json!(3), json!({"of": "w1", "checks": ["chk-schema@1"], "judge": "tj"}))).is_empty());
    }

    #[test]
    fn inputs_name_earlier_nodes_of_the_job() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        let mut m = job();
        let mut p1 = m["spec"]["nodes"][0].clone();
        p1["name"] = json!("p1");
        let mut q1 = p1.clone();
        q1["name"] = json!("q1");
        q1["inputs"] = json!([{"from": "n1"}, {"from": "p1"}]);
        m["spec"]["nodes"][0]["inputs"] = json!([{"from": "p1"}]);
        m["spec"]["nodes"].as_array_mut().unwrap().extend([p1, q1]);
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let body = &admit_job(&db, "d", &m).unwrap().records[0].body;
        assert_eq!(body["nodes"][0]["inputs"], json!(["p1"]));
        assert_eq!(body["nodes"][2]["inputs"], json!(["n1", "p1"]));
        assert!(body["nodes"][1].get("inputs").is_none());
        let mut cycle = m.clone();
        cycle["spec"]["nodes"][1]["inputs"] = json!([{"from": "q1"}]);
        let reasons = admit_job(&db, "d", &cycle).err().unwrap();
        // n1 -> q1 -> p1 -> n1, and p1 -> q1 -> p1.
        assert_eq!(reasons.len(), 2, "{reasons:?}");
        assert!(reasons[0].contains(": n1, q1, p1 form a cycle"), "{reasons:?}");
        assert!(reasons[1].contains(": p1, q1 form a cycle"), "{reasons:?}");
        let mut missing = m.clone();
        missing["spec"]["nodes"][0]["inputs"] = json!([{"from": "zz"}]);
        let reasons = admit_job(&db, "d", &missing).err().unwrap();
        assert!(reasons[0].contains("n1 declares an input from zz, which is not a node"), "{reasons:?}");
        let mut other = m.clone();
        other["spec"]["nodes"][0]["inputs"] = json!([{"import": "d1"}, {"from": "p1", "type": {}}]);
        assert_eq!(early_reasons(&other), Vec::<String>::new());
        // An import the project does not hold is refused, naming it (6.2).
        let reasons = admit_job(&db, "d", &other).err().unwrap();
        assert!(reasons.iter().any(|r| r.starts_with("/spec/nodes/0/inputs/0/import") && r.contains("no import d1")), "{reasons:?}");
        assert!(!reasons.iter().any(|r| r.contains("/type")), "{reasons:?}");
        // An input from a node of another project is refused, other-project (FS-304).
        let mut across = m.clone();
        across["spec"]["nodes"][0]["inputs"] = json!([{"from": "pa/p1"}]);
        let reasons = admit_job(&db, "d", &across).err().unwrap();
        assert!(reasons.iter().any(|r| r.starts_with("/spec/nodes/0/inputs/0/from: other-project") && r.contains("pa")), "{reasons:?}");
    }

    #[test]
    fn every_cycle_is_found_once_with_its_nodes_in_order() {
        let node = |name: &str, from: &[&str]| json!({"name": name, "inputs": from.iter().map(|f| json!({"from": f})).collect::<Vec<_>>()});
        // Two cycles through a: a -> b -> a, and a -> c -> d -> a.
        let nodes = [node("a", &["b", "d"]), node("b", &["a"]), node("c", &["a"]), node("d", &["c"]), node("e", &["a"])];
        let found = cycles(&nodes);
        assert_eq!(found, vec![vec!["a", "b"], vec!["a", "c", "d"]]);
        assert!(cycles(&[node("a", &[]), node("b", &["a"])]).is_empty());
        let reasons = input_reasons(&[node("p1", &["n1"]), node("n1", &["p1"])]);
        assert_eq!(reasons, vec!["/spec/nodes: p1, n1 form a cycle: n1 reads the output of p1, p1 reads the output of n1"]);
    }

    #[test]
    fn an_input_type_matches_by_json_type_and_required_properties() {
        let ok = |p: Value, e: Value| type_mismatch(&p, &e).is_none();
        assert!(!ok(json!({"type": "object"}), json!({"type": "string"})));
        assert!(ok(json!({"type": "object"}), json!({"type": "object"})));
        assert!(ok(json!({"type": "object"}), json!({})));
        assert!(!ok(json!({}), json!({"type": "object"})));
        assert!(ok(json!({"type": "integer"}), json!({"type": "number"})));
        assert!(!ok(json!({"type": "number"}), json!({"type": "integer"})));
        assert!(ok(json!({"type": ["string", "null"]}), json!({"type": ["null", "string", "object"]})));
        assert!(!ok(Value::Null, json!({"type": "string"})));
        let p = json!({"type": "object", "required": ["a", "b"]});
        assert!(ok(p.clone(), json!({"type": "object", "required": ["a"]})));
        let differs = type_mismatch(&p, &json!({"type": "object", "required": ["a", "c"]})).unwrap();
        assert!(differs.contains("c") && !differs.contains("allows"), "{differs}");
        let differs = type_mismatch(&json!({"type": "object"}), &json!({"type": "string"})).unwrap();
        assert!(differs.contains("object") && differs.contains("string"), "{differs}");
    }

    #[test]
    fn a_mismatched_input_type_is_refused_naming_both_nodes() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        let mut m = job();
        let mut p1 = m["spec"]["nodes"][0].clone();
        p1["name"] = json!("p1");
        p1["output"] = json!({"schema": {"type": "object"}, "strength": "schema"});
        m["spec"]["nodes"][0]["inputs"] = json!([{"from": "p1", "type": {"type": "string"}}]);
        m["spec"]["nodes"].as_array_mut().unwrap().push(p1);
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let reasons = admit_job(&db, "d", &m).err().unwrap();
        assert_eq!(reasons.len(), 1, "{reasons:?}");
        assert!(reasons[0].starts_with("/spec/nodes/0/inputs/0/type: n1 expects of the output of p1"), "{reasons:?}");
        m["spec"]["nodes"][0]["inputs"] = json!([{"from": "p1", "type": {"type": "object"}}]);
        assert!(admit_job(&db, "d", &m).is_ok());
    }

    #[test]
    fn a_job_runs_under_its_policy_at_an_exact_version() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        let mut m = job();
        m["spec"]["policy"] = json!("strict");
        assert!(admit_job(&db, "d", &m).err().unwrap()[0].starts_with("/spec/policy"));
        db.register("Policy", "strict", 1, &json!({"spec": {"isolation": "full"}})).unwrap();
        db.register("Policy", "strict", 2, &json!({"spec": {"isolation": "full"}})).unwrap();
        assert_eq!(admit_job(&db, "d", &m).unwrap().records[0].body["policy"], "strict@2");
    }
}

#[cfg(test)]
mod width_tests {
    use super::*;

    /// Admission as drome runs it, with a channel for a person (FS-354).
    fn admit_job(db: &Db, declaration_digest: &str, m: &Value) -> Result<AdmittedJob, Vec<String>> {
        admit_with_channel(db, declaration_digest, m)
    }

    /// j1: w1 of `width`, an agent on tm, fused by f1 unless `fuses` says otherwise.
    fn job(width: Value, fuses: &[&str]) -> Value {
        let agent = |name: &str| json!({"name": name, "executes": "agent", "model": "tm", "tools": [], "instructions": "i", "task": "t",
                                        "output": {"schema": {}, "strength": "schema"}});
        let mut w1 = agent("w1");
        w1["width"] = width;
        let mut nodes = vec![w1];
        for f in fuses {
            let mut n = agent(f);
            n["graphRole"] = json!("fuse");
            n["fuse"] = json!({"of": "w1", "mode": "select", "judge": "tm"});
            nodes.push(n);
        }
        json!({"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1},
               "spec": {"nodes": nodes, "result": fuses.first().copied().unwrap_or("w1"), "accepts": {"person": true}, "policy": "p",
                        "budget": {"costCapUsd": 1000, "deadlineSeconds": 86400}}})
    }

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        for m in ["tm", "m1", "m2", "m3"] {
            db.register("Model", m, 1, &json!({"spec": {}})).unwrap();
        }
        db.register("Tool", "probe-acts", 1, &json!({"spec": {"class": "acts"}})).unwrap();
        db.register("Policy", "p", 1, &json!({"spec": {"maxWidth": 4}})).unwrap();
        (dir, db)
    }

    #[test]
    fn a_width_its_models_and_its_fuse_are_admitted_and_recorded() {
        let (_d, db) = db();
        let mut m = job(json!(4), &["f1"]);
        m["spec"]["nodes"][0]["attemptModels"] = json!(["m1", "m2"]);
        assert_eq!(Admission::new().schema_reasons(&m), Vec::<String>::new());
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let body = &admit_job(&db, "d", &m).unwrap().records[0].body;
        assert_eq!(body["nodes"][0]["width"], 4);
        assert_eq!(body["nodes"][0]["attemptModels"], json!(["m1@1", "m2@1"]));
        assert_eq!(body["nodes"][1]["fuse"]["of"], "w1");
    }

    #[test]
    fn each_refusal_names_its_node_and_what_it_is_about() {
        let (_d, db) = db();
        let refused = |m: &Value| admit_job(&db, "d", m).err().unwrap_or_default();
        let over = refused(&job(json!(5), &["f1"]));
        assert!(over.len() == 1 && over[0].contains("w1") && over[0].contains('5') && over[0].contains('4'), "{over:?}");
        let mut m = job(json!(2), &["f1"]);
        m["spec"]["nodes"][0]["attemptModels"] = json!(["m1", "m2", "m3"]);
        let r = refused(&m);
        assert!(r.len() == 1 && ["w1", "m1", "m2", "m3"].iter().all(|n| r[0].contains(n)), "{r:?}");
        let mut m = job(json!(3), &["f1"]);
        m["spec"]["nodes"][0]["tools"] = json!(["probe-acts"]);
        let r = refused(&m);
        assert!(r.len() == 1 && r[0].contains("probe-acts"), "{r:?}");
        // With no fuse the fanned-out node is the job's result node, which is refused too (FS-368).
        let r = refused(&job(json!(2), &[]));
        assert!(r.len() == 2 && r[0].contains("no node fuses it") && r[1].contains("the result node of the job"), "{r:?}");
        let r = refused(&job(json!(2), &["f1", "f2"]));
        assert!(r.len() == 1 && r[0].contains("f1 and f2"), "{r:?}");
        let mut m = job(json!(2), &["f1"]);
        let mut n1 = m["spec"]["nodes"][1].clone();
        n1["name"] = json!("n1");
        n1.as_object_mut().unwrap().remove("graphRole");
        n1.as_object_mut().unwrap().remove("fuse");
        n1["inputs"] = json!([{"from": "w1"}]);
        m["spec"]["nodes"].as_array_mut().unwrap().push(n1);
        let r = refused(&m);
        assert!(r.len() == 1 && r[0].contains("n1 reads its output"), "{r:?}");
        // A fuse of a node of width 1 is allowed.
        assert!(admit_job(&db, "d", &job(json!(1), &["f1"])).is_ok());
    }

    #[test]
    fn a_range_needs_an_objective_and_a_fixed_width_does_not() {
        let range = json!([{"name": "n1", "width": {"auto": true, "max": 5}}, {"name": "n2", "width": 3}]);
        let nodes = range.as_array().unwrap();
        let reasons = objective_reasons(nodes, &Value::Null);
        assert!(reasons.len() == 1 && reasons[0].starts_with("/spec/objective") && reasons[0].contains("n1") && !reasons[0].contains("n2"), "{reasons:?}");
        assert!(objective_reasons(nodes, &json!({"maximise": "speed", "within": []})).is_empty());
        assert!(objective_reasons(&nodes[1..], &Value::Null).is_empty());
    }

    #[test]
    fn a_width_range_is_built_and_checked_at_its_maximum() {
        let (_d, db) = db();
        let mut m = job(json!({"auto": true, "max": 3}), &["f1"]);
        m["spec"]["nodes"][0]["tools"] = json!(["probe-acts"]);
        assert_eq!(early_reasons(&m), Vec::<String>::new());
        let at_max = width_reasons(&db, crate::db::DEFAULT, &m);
        assert!(at_max.len() == 1 && at_max[0].contains("at most 3") && at_max[0].contains("probe-acts"), "{at_max:?}");
    }

    #[test]
    fn a_fuse_reads_what_it_fuses_through_fuse_of_alone() {
        let (_d, db) = db();
        let mut m = job(json!(2), &["f1"]);
        m["spec"]["nodes"][1]["inputs"] = json!([{"from": "w1"}]);
        let r = admit_job(&db, "d", &m).err().unwrap_or_default();
        assert!(r.iter().any(|r| r.starts_with("/spec/nodes/1/inputs/0/from") && r.contains("fuse.of")), "{r:?}");
        let mut m = job(json!(1), &["f1"]);
        m["spec"]["nodes"][1]["fuse"]["of"] = json!("zz");
        let r = admit_job(&db, "d", &m).err().unwrap_or_default();
        assert!(r.iter().any(|r| r.starts_with("/spec/nodes/1/fuse/of") && r.contains("zz")), "{r:?}");
    }
}

#[cfg(test)]
mod recovery_tests {
    use super::*;

    /// Admission as drome runs it, with a channel for a person (FS-354).
    fn admit_job(db: &Db, declaration_digest: &str, m: &Value) -> Result<AdmittedJob, Vec<String>> {
        admit_with_channel(db, declaration_digest, m)
    }

    fn job(node: Value) -> Value {
        let mut n = json!({"name": "n1", "executes": "agent", "model": "tm", "tools": [], "instructions": "i", "task": "t",
                           "output": {"schema": {}, "strength": "schema"}});
        n.as_object_mut().unwrap().extend(node.as_object().unwrap().clone());
        json!({"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1},
               "spec": {"nodes": [n], "result": "n1", "accepts": {"person": true}, "policy": "p",
                        "budget": {"costCapUsd": 1000, "deadlineSeconds": 86400}}})
    }

    #[test]
    fn a_declaration_may_only_tighten_its_policy() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        for m in ["tm", "m1", "m2", "m3"] {
            db.register("Model", m, 1, &json!({"spec": {}})).unwrap();
        }
        db.register("Policy", "p", 1, &json!({"spec": {"recovery": {"maxTransientRetries": 2, "escalationModels": ["m1", "m2"]}}})).unwrap();
        let admit = |node: Value| admit_job(&db, "d", &job(node));
        assert!(admit(json!({"recovery": {"transient": {"retries": 3}}})).is_err());
        assert!(admit(json!({"recovery": {"capability": {"pool": ["m1", "m3"]}}})).is_err());
        assert!(admit(json!({"recovery": {"capability": {"maxEscalations": 3}}})).is_err());
        assert!(admit(json!({"recovery": {"capability": {"retries": 3}}})).err().unwrap_or_default().iter().any(|r| r.contains("maxCapabilityRetries")));
        assert!(admit(json!({"recovery": {"capability": {"retries": 2}}})).is_ok());
        let ok = admit(json!({"recovery": {"transient": {"retries": 2}, "capability": {"pool": ["m1"]}}})).unwrap();
        assert_eq!(ok.records[0].body["nodes"][0]["pool"], json!(["m1@1"]));
    }

    #[test]
    fn a_model_without_tool_calls_serves_no_node_that_needs_one() {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {"toolCalls": false}})).unwrap();
        db.register("Model", "m2", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads", "endpoint": "http://127.0.0.1:1/mcp"}})).unwrap();
        db.register("Policy", "p", 1, &json!({"spec": {"recovery": {"escalationModels": ["m2", "tm"]}}})).unwrap();
        let admit = |node: Value| admit_job(&db, "d", &job(node));
        let named = |r: Result<AdmittedJob, Vec<String>>, field: &str| {
            let reasons = r.err().expect("refused");
            assert!(reasons.iter().any(|r| r.contains(NO_TOOL_CALLS) && r.contains("n1") && r.contains("tm@1") && r.contains(field)), "{reasons:?}");
        };
        // A node that only answers in text runs on it.
        assert!(admit(json!({})).is_ok());
        named(admit(json!({"tools": ["probe-reads"]})), "tools");
        named(admit(json!({"model": "m2", "tools": ["probe-reads"], "recovery": {"capability": {"pool": ["m2", "tm"]}}})), "tools");
        assert!(admit(json!({"model": "m2", "tools": ["probe-reads"]})).is_ok());
        // The first field that needs a call, in FS-510's order.
        assert_eq!(needs_tool_call(&json!({"tools": [], "registers": {}, "appendsTo": "ds"})), Some("appendsTo"));
        assert_eq!(needs_tool_call(&json!({"tools": ["t"], "agora": {}})), Some("tools"));
        assert_eq!(needs_tool_call(&json!({"tools": []})), None);
    }

    #[test]
    fn the_fields_of_area_1_5_are_built() {
        let mut m = job(json!({"recovery": {"seeFailure": true}, "budget": {"costCapUsd": 0.3}}));
        m["spec"]["nodes"][0]["executes"] = json!("program");
        assert_eq!(early_reasons(&job(json!({"recovery": {"seeFailure": true}, "budget": {"costCapUsd": 0.3}}))), Vec::<String>::new());
        let policy = json!({"apiVersion": "drome/v0", "kind": "Policy", "metadata": {"name": "p", "version": 1},
                            "spec": {"blockLimit": 3, "loopThreshold": 3, "recovery": {"maxTransientRetries": 1}}});
        assert_eq!(early_reasons(&policy), Vec::<String>::new());
    }
}

#[cfg(test)]
mod question_tests {
    use super::*;

    fn job(node: Value, policy: Option<&str>) -> Value {
        let mut n = json!({"name": "n1", "executes": "agent", "model": "tm", "tools": [], "instructions": "i", "task": "t",
                           "output": {"schema": {}, "strength": "schema"}});
        n.as_object_mut().unwrap().extend(node.as_object().unwrap().clone());
        let mut m = json!({"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": "j1", "version": 1},
                           "spec": {"nodes": [n], "result": "n1", "accepts": {"person": true},
                                    "budget": {"costCapUsd": 1000, "deadlineSeconds": 86400}}});
        if let Some(p) = policy {
            m["spec"]["policy"] = json!(p);
        }
        m
    }

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        db.register("Model", "tm", 1, &json!({"spec": {}})).unwrap();
        db.register("Model", "tm2", 1, &json!({"spec": {}})).unwrap();
        db.register("Tool", "probe-reads", 1, &json!({"spec": {"class": "reads"}})).unwrap();
        (dir, db)
    }

    #[test]
    fn a_resolver_differing_only_in_its_model_is_refused() {
        let nodes = |r: Value| vec![job(json!({"resolver": r}), None)["spec"]["nodes"][0].clone()];
        let refused = resolver_reasons(&nodes(json!({"model": "tm2"})));
        assert_eq!(refused.len(), 1);
        assert!(refused[0].contains("n1") && refused[0].contains("resolver"), "{refused:?}");
        assert!(resolver_reasons(&nodes(json!({"instructions": "other"}))).is_empty());
        assert!(resolver_reasons(&nodes(json!({"tools": ["probe-reads"]}))).is_empty());
        assert!(resolver_reasons(&nodes(json!({"inputs": [{"dataset": "ds"}]}))).is_empty());
        // Declaring what the node has already is no difference.
        assert_eq!(resolver_reasons(&nodes(json!({"instructions": "i", "tools": []}))).len(), 1);
    }

    #[test]
    fn a_tool_cannot_take_the_inboxs_name() {
        let (_d, db) = db();
        let tool = |name: &str| json!({"kind": "Tool", "metadata": {"name": name, "version": 1}, "spec": {"class": "reads", "endpoint": "mcp://127.0.0.1:1/mcp"}});
        let reasons = tool_reasons(&db, crate::db::DEFAULT, &tool("inbox"));
        assert!(reasons.iter().any(|r| r.contains("inbox") && r.contains("reserved")), "{reasons:?}");
        assert!(tool_reasons(&db, crate::db::DEFAULT, &tool("inboxes")).is_empty());
    }

    #[test]
    fn a_job_whose_channel_resolves_to_nothing_is_refused_naming_it() {
        let (_d, db) = db();
        // With no channel anywhere, the base policy's is drome's own, the inbox (FS-419).
        let questions = Some(json!({"deadlineSeconds": 60, "onExpiry": "fail"}));
        let bare = Host { inventory: Default::default(), notify: None, questions: questions.clone() };
        let ok = admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), None), &bare).unwrap();
        assert_eq!(ok.records[0].body["notify"], "inbox");
        db.register("Policy", "i", 1, &json!({"spec": {"notify": "inbox"}})).unwrap();
        let ok = admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), Some("i")), &bare).unwrap();
        assert_eq!(ok.records[0].body["notify"], "inbox");
        db.register("Policy", "p", 1, &json!({"spec": {"notify": "nothing-registered"}})).unwrap();
        let reasons = admit_job(&db, "d", &job(json!({}), Some("p"))).err().unwrap();
        assert!(reasons.iter().any(|r| r.contains("nothing-registered")), "{reasons:?}");
        db.register("Policy", "q", 1, &json!({"spec": {"notify": "probe-reads", "questions": {"deadlineSeconds": 60, "onExpiry": "fail"}}}))
            .unwrap();
        let ok = admit_job(&db, "d", &job(json!({}), Some("q"))).unwrap();
        assert_eq!(ok.records[0].body["notify"], "probe-reads@1");
        // The base policy's channel serves a job whose policy names none.
        let ok = admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), None), &Host { inventory: Default::default(), notify: Some("probe-reads".into()), questions: Some(json!({"deadlineSeconds": 60, "onExpiry": "fail"})) }).unwrap();
        assert_eq!(ok.records[0].body["notify"], "probe-reads@1");
    }

    #[test]
    fn a_resolvers_model_and_tools_are_admitted_at_exact_versions() {
        let (_d, db) = db();
        let m = job(json!({"resolver": {"model": "tm2", "tools": ["probe-reads"]}}), None);
        let ok = admit_job_on(&db, crate::db::DEFAULT, "d", &m, &Host { inventory: Default::default(), notify: Some("probe-reads".into()), questions: Some(json!({"deadlineSeconds": 60, "onExpiry": "fail"})) }).unwrap();
        assert_eq!(ok.records[0].body["nodes"][0]["resolver"], json!({"model": "tm2@1", "tools": ["probe-reads@1"]}));
    }

    #[test]
    fn a_node_whose_questions_would_never_expire_is_refused_naming_questions() {
        let (_d, db) = db();
        let channel = |questions: Option<Value>| Host { inventory: Default::default(), notify: Some("probe-reads".into()), questions };
        let fail = json!({"deadlineSeconds": 3600, "onExpiry": "fail"});
        // Nothing declares a deadline: not the node, its policy, or the base policy (FS-225).
        let reasons = admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), None), &channel(None)).err().unwrap();
        assert!(reasons.iter().any(|r| r.starts_with("/spec/nodes/0/questions") && r.contains("n1")), "{reasons:?}");
        // The node's own, the policy's, or the base policy's is enough.
        assert!(admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({"questions": fail.clone()}), None), &channel(None)).is_ok());
        db.register("Policy", "p", 1, &json!({"spec": {"questions": fail.clone()}})).unwrap();
        assert!(admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), Some("p")), &channel(None)).is_ok());
        assert!(admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), None), &channel(Some(fail.clone()))).is_ok());
        // A policy that declares only how long the scheduling agent holds a question declares no deadline.
        db.register("Policy", "a", 1, &json!({"spec": {"questions": {"agentSeconds": 60}}})).unwrap();
        assert!(admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), Some("a")), &channel(None)).is_err());
    }

    #[test]
    fn questions_that_default_to_retry_on_expiry_are_refused() {
        let (_d, db) = db();
        let host = Host { inventory: Default::default(), notify: Some("probe-reads".into()), questions: Some(json!({"deadlineSeconds": 60, "onExpiry": "fail"})) };
        let retry = json!({"deadlineSeconds": 60, "onExpiry": "default", "default": "retry"});
        let reasons = admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({"questions": retry.clone()}), None), &host).err().unwrap();
        assert!(reasons.iter().any(|r| r.starts_with("/spec/nodes/0/questions/default")), "{reasons:?}");
        db.register("Policy", "r", 1, &json!({"spec": {"questions": retry}})).unwrap();
        let reasons = admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({}), Some("r")), &host).err().unwrap();
        assert!(reasons.iter().any(|r| r.starts_with("/spec/policy")), "{reasons:?}");
        let other = json!({"deadlineSeconds": 60, "onExpiry": "default", "default": "fail"});
        assert!(admit_job_on(&db, crate::db::DEFAULT, "d", &job(json!({"questions": other}), None), &host).is_ok());
    }

    #[test]
    fn an_approval_expires_denied_whatever_it_declares() {
        use crate::questions::{CANCEL_SUBGRAPH, DEFAULT, DENY, FAIL, expiry_action};
        assert_eq!(expiry_action("approval", Some(DEFAULT)), DENY);
        assert_eq!(expiry_action("approval", Some(FAIL)), DENY);
        assert_eq!(expiry_action(crate::labels::DECLASSIFY, Some(DEFAULT)), DENY);
        assert_eq!(expiry_action("underspecified", Some(DEFAULT)), DEFAULT);
        assert_eq!(expiry_action("underspecified", Some(CANCEL_SUBGRAPH)), CANCEL_SUBGRAPH);
        assert_eq!(expiry_action("underspecified", Some(FAIL)), FAIL);
    }
}

#[cfg(test)]
mod base_rule_tests {
    use super::*;

    #[test]
    fn a_policy_that_keeps_the_base_rules_has_no_reason() {
        assert!(base_rule_reasons(&json!({})).is_empty());
        let keeps = json!({"baseRules": {"unlabelledArtifacts": "strictest", "reservedClasses": ["delete", "spend", "send-outside", "deploy"], "egress": "task-only"}});
        assert!(base_rule_reasons(&keeps).is_empty());
    }

    #[test]
    fn each_looser_rule_is_one_reason_naming_its_field_and_rule() {
        for (spec, field, rule) in [
            (json!({"baseRules": {"unlabelledArtifacts": "public"}}), "baseRules.unlabelledArtifacts", "FS-155"),
            (json!({"baseRules": {"unlabelledArtifacts": "internal"}}), "baseRules.unlabelledArtifacts", "FS-155"),
            (json!({"baseRules": {"reservedClasses": ["spend", "send-outside"]}}), "baseRules.reservedClasses", "FS-216"),
            (json!({"baseRules": {"reservedClasses": []}}), "baseRules.reservedClasses", "FS-216"),
            (json!({"baseRules": {"egress": "any"}}), "baseRules.egress", "FS-252"),
        ] {
            let r = base_rule_reasons(&spec);
            assert_eq!(r.len(), 1, "{spec}: {r:?}");
            assert!(r[0].starts_with(field) && r[0].contains(rule) && r[0].contains("base policy"), "{r:?}");
        }
    }

    #[test]
    fn a_policy_with_several_looser_rules_lists_each() {
        let r = base_rule_reasons(&json!({"baseRules": {"unlabelledArtifacts": "public", "egress": "any"}}));
        assert_eq!(r.len(), 2);
    }
}