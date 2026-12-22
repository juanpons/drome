// SPDX-License-Identifier: Apache-2.0

//! A Check that calls a Tool (FUNCTIONAL-SPECS.md, 12.1, FS-947 to FS-952; TOOLS.md, T-17): a
//! Check may name a call of an installed Tool in place of a program, its **judging call**.
//!
//! - **The Check** declares `runs` or `call`, one of the two; a judge program is a call's, and a
//!   call's `resources` are its judge program's unit's (`shape_reasons`). Its `call.tool` names a
//!   call a Tool of its project lists, and its `arguments` hold neither the argument that takes
//!   the output nor the one that takes the cases (`registration_reasons`).
//! - **The gates** are those of what it judges: a job whose contract or adoption names such a
//!   Check is refused when its declarer may not use the call, `tool-not-granted`
//!   (`grant_reasons`), or when the Tool is outside and not approved for the project,
//!   `tool-not-approved` (`approval_reasons`). At the call, placement: the policy must place the
//!   labels of the output and the cases on the Tool, or the result is `error`, `no-placement`.
//! - **The call** is drome's own, made as a direct call is made (direct.rs), with no unit of the
//!   Check's: the output as an artifact under the `output` argument, the cases as one artifact of
//!   JSON lines under the `cases` argument, a task followed to its end, within the Check's limit.
//!   It is written in the project's log, the table of direct calls, as the Check's.
//! - **Its result** is the Check's: a verdict, a result per case, or answers its judge judges, a
//!   Model, a person or a program in a unit of its own. Anything else is `error`.
use std::collections::BTreeMap;
use std::sync::Arc;
use std::time::Duration;

use serde_json::{Value, json};

use crate::Drome;
use crate::cases::{CaseResult, Outcome};
use crate::checker::Found;
use crate::db::Db;
use crate::labels::Labels;
use crate::plugins_db::DirectCall;
use crate::records::ReadyInput;
use crate::runner::{Attempt, Resolved};

pub const RUNS_OR_CALL: &str = "check-runs-or-call";
pub const ARGUMENT_IS_DROMES: &str = "argument-is-drome's";
pub const RESOURCES_ARE_THE_JUDGES: &str = "resources-are-the-judge's";
pub const NOT_GRANTED: &str = "tool-not-granted";
pub const NOT_APPROVED: &str = "tool-not-approved";
pub const NOT_A_VERDICT: &str = "not-a-verdict";
/// A judging call's limit when its Check declares none: FS-737's (FS-952).
pub const DEFAULT_LIMIT: u64 = 600;
/// Who makes a judging call, as the project's log names its caller.
pub const CALLER: &str = "drome";

/// Whether a Check's spec names a call in place of a program.
pub fn declares(spec: &Value) -> bool {
    spec["call"].is_object()
}

/// Whether a Check's answers are judged by a program of its own (FS-950).
pub fn judge_program(spec: &Value) -> bool {
    spec["judge"]["program"].is_object()
}

// --- registration

/// What refuses a Check for how it is run, which the schema refuses too without naming the rule
/// (FS-947, FS-950): `runs` and `call` both or neither, and a judge program beside `runs`,
/// `check-runs-or-call`; `call`, `resources` and no judge program, `resources-are-the-judge's`.
pub fn shape_reasons(m: &Value) -> Vec<String> {
    let spec = &m["spec"];
    if !spec.is_object() {
        return vec![];
    }
    let name = m["metadata"]["name"].as_str().unwrap_or_default();
    let has = |field: &str| spec.get(field).is_some_and(|v| !v.is_null());
    let mut out = Vec::new();
    match (has("runs"), has("call")) {
        (true, true) => out.push(format!("/spec: {RUNS_OR_CALL}: the Check {name} declares runs and call: a Check is run as a program or as a call of a Tool, one of the two")),
        (false, false) => out.push(format!("/spec: {RUNS_OR_CALL}: the Check {name} declares neither runs nor call: a Check is run as a program or as a call of a Tool")),
        _ => {}
    }
    if has("runs") && !spec["judge"]["program"].is_null() {
        out.push(format!(
            "/spec/judge/program: {RUNS_OR_CALL}: the Check {name} declares runs and a judge program: a judge program judges the answers of a call, and a Check that runs a program is judged by that program"
        ));
    }
    if has("call") && !has("runs") && has("resources") && spec["judge"]["program"].is_null() {
        out.push(format!(
            "/spec/resources: {RESOURCES_ARE_THE_JUDGES}: the Check {name} declares call and resources, and no judge program: a call's resources are its Tool's, and a Check's are its judge program's unit's"
        ));
    }
    out
}

/// The pair a Check's `call.tool` names in `project`, with its Tool's manifest: the one call
/// `<tool>.<call>` names, or the only call of a server Tool named alone. Its refusal is
/// `unknown-call`, naming the reference.
pub fn pair(db: &Db, project: &str, reference: &str) -> Result<(Resolved, Value), String> {
    let unknown = crate::server_tools::UNKNOWN_CALL;
    let (tool, call) = crate::server_tools::split_ref(reference);
    let (resolved, manifest) =
        crate::admission::resolve(db, project, "Tool", tool).map_err(|e| format!("{unknown}: {reference} names no call a Tool of {project} lists: {e}"))?;
    let (name, version) = crate::admission::parse_ref(&resolved)?;
    let version = version.unwrap_or_default();
    let spec = &manifest["spec"];
    if !crate::server_tools::is_server(spec) {
        return Err(format!("{unknown}: {reference} names {name}, one of drome's own Tools, which lists no calls"));
    }
    let names = crate::server_tools::call_names(&name, spec);
    let call = match call {
        Some(c) if names.iter().any(|n| n == c) => c.to_string(),
        Some(c) => return Err(format!("{unknown}: {reference}: the Tool {name} version {version} lists no call {c}, only {}", names.join(", "))),
        None if names.len() == 1 => names[0].clone(),
        None => return Err(format!("{unknown}: {reference} names the Tool {name}, which lists the calls {}: a call is named as {name}.<call>", names.join(", "))),
    };
    let spec = crate::server_tools::pair_spec(&name, spec, &call).unwrap_or_default();
    Ok((Resolved { name, version, spec, call: Some(call) }, manifest))
}

/// What refuses a Check's `call` beside the schema (FS-947): a `tool` no Tool of the project
/// lists, `unknown-call`; `arguments` holding the argument that takes the output or the cases,
/// `argument-is-drome's`. Each names what it refuses.
pub fn registration_reasons(db: &Db, project: &str, m: &Value) -> Vec<String> {
    let call = &m["spec"]["call"];
    if !call.is_object() {
        return vec![];
    }
    let mut out = Vec::new();
    if let Err(e) = pair(db, project, call["tool"].as_str().unwrap_or_default()) {
        out.push(format!("/spec/call/tool: {e}"));
    }
    for (field, takes) in [("output", "the judged output"), ("cases", "the cases")] {
        let Some(arg) = call[field].as_str() else { continue };
        if call["arguments"].get(arg).is_some() {
            out.push(format!(
                "/spec/call/arguments/{arg}: {ARGUMENT_IS_DROMES}: the argument {arg} takes {takes}, which drome gives the call: the Check's arguments may not hold it"
            ));
        }
    }
    if let (Some(o), Some(c)) = (call["output"].as_str(), call["cases"].as_str()) {
        if o == c {
            out.push(format!("/spec/call/cases: {ARGUMENT_IS_DROMES}: the argument {c} takes the judged output, and cannot take the cases too"));
        }
    }
    out
}

// --- the gates of a job

/// Every Check a job names, with where: its nodes' contracts and named outputs, their fuses, the
/// job's acceptance contract, and the adoption cases of what a node registers.
fn named_checks(spec: &Value, policy: &Value) -> Vec<(String, String)> {
    let mut named: Vec<(String, String)> = Vec::new();
    let mut push = |at: String, c: &Value| {
        if let Some(c) = c.as_str() {
            named.push((at, c.to_string()));
        }
    };
    for (i, node) in spec["nodes"].as_array().into_iter().flatten().enumerate() {
        for field in ["invariants", "checks"] {
            for (j, c) in node["output"][field].as_array().into_iter().flatten().enumerate() {
                push(format!("/spec/nodes/{i}/output/{field}/{j}"), c);
            }
        }
        for (o, output) in node["outputs"].as_array().into_iter().flatten().enumerate() {
            for (j, c) in output["checks"].as_array().into_iter().flatten().enumerate() {
                push(format!("/spec/nodes/{i}/outputs/{o}/checks/{j}"), c);
            }
        }
        for (j, c) in node["fuse"]["checks"].as_array().into_iter().flatten().enumerate() {
            push(format!("/spec/nodes/{i}/fuse/checks/{j}"), c);
        }
        let reg = &node["registers"];
        for entry in policy["adoption"].as_array().into_iter().flatten().filter(|e| !reg.is_null() && e["kind"] == reg["kind"] && e["name"] == reg["name"]) {
            for (k, case) in entry["cases"].as_array().into_iter().flatten().enumerate() {
                push(format!("/spec/nodes/{i}/registers: case {} of the adoption cases of {} {}", k + 1, reg["kind"].as_str().unwrap_or_default(), reg["name"].as_str().unwrap_or_default()), &case["check"]);
            }
        }
    }
    for (j, c) in spec["accepts"]["checks"].as_array().into_iter().flatten().enumerate() {
        push(format!("/spec/accepts/checks/{j}"), c);
    }
    named
}

/// The Checks of a job that name a call, each once: where it is named, the Check as resolved, and
/// its call's reference.
fn calling_checks(db: &Db, project: &str, spec: &Value, policy: &Value) -> Vec<(String, String, String)> {
    let mut seen = std::collections::BTreeSet::new();
    let mut out = Vec::new();
    for (at, r) in named_checks(spec, policy) {
        let Ok((resolved, manifest)) = crate::admission::resolve(db, project, "Check", &r) else { continue };
        let Some(reference) = manifest["spec"]["call"]["tool"].as_str() else { continue };
        if seen.insert(resolved.clone()) {
            out.push((at, resolved, reference.to_string()));
        }
    }
    out
}

/// The policy a job's manifest names, as far as its adoption cases go.
fn policy_of(db: &Db, project: &str, spec: &Value) -> Value {
    spec["policy"].as_str().and_then(|r| crate::admission::resolve(db, project, "Policy", r).ok()).map(|(_, m)| m["spec"].clone()).unwrap_or(Value::Null)
}

/// What refuses a job of `project` whose contract or adoption names a Check whose call `may`
/// does not allow its declarer (FS-951, FS-251, FS-299): `tool-not-granted`, naming the Check and
/// the call. `may` says whether the declarer's entry lists the call `call` of the Tool `tool`.
pub fn grant_reasons(db: &Db, project: &str, user: &str, m: &Value, may: &dyn Fn(&str, &str) -> bool) -> Vec<String> {
    let spec = &m["spec"];
    let mut out = Vec::new();
    for (at, check, reference) in calling_checks(db, project, spec, &policy_of(db, project, spec)) {
        let Ok((tool, _)) = pair(db, project, &reference) else { continue };
        let call = tool.served_name().to_string();
        if !may(&tool.name, &call) {
            out.push(format!(
                "{NOT_GRANTED}: {at}: the Check {check} is judged by the call {}.{call}, which {user} may not use in the project {project}",
                tool.name
            ));
        }
    }
    out
}

/// What refuses a job of `project` whose contract or adoption names a Check whose call's Tool is
/// outside and not approved for the project (FS-951, FS-308): `tool-not-approved`, naming the
/// Check and the call; and one whose call no Tool lists any more, `unknown-call`.
pub fn approval_reasons(db: &Db, project: &str, spec: &Value, policy: &Value) -> Vec<String> {
    let mut out = Vec::new();
    for (at, check, reference) in calling_checks(db, project, spec, policy) {
        let (tool, manifest) = match pair(db, project, &reference) {
            Ok(found) => found,
            Err(e) => {
                out.push(format!("{at}: the Check {check}: {e}"));
                continue;
            }
        };
        if manifest["spec"]["outside"] != true {
            continue;
        }
        let approved = db.outside_approval("Tool", &tool.name, tool.version, project).ok().flatten().is_some_and(|digest| digest == crate::admission::spec_digest(&manifest));
        if !approved {
            out.push(format!(
                "{NOT_APPROVED}: {at}: the Check {check} is judged by the call {}.{}, of the Tool {} version {}, marked as from outside the trust boundary, and the owner has not approved that version for the project {project}",
                tool.name,
                tool.served_name(),
                tool.name,
                tool.version
            ));
        }
    }
    out
}

// --- the call

/// What a judging call's result is read as.
enum Read {
    /// A Check with no cases: its one result, and why.
    Verdict(&'static str, String),
    /// A Check with cases: each case's result, or the answers its judge judges.
    Cases(Outcome),
}

/// An error of the Check: why, starting with its class or its code where it has one.
fn error(class: Option<&str>, why: impl std::fmt::Display) -> String {
    match class {
        Some(c) => format!("{c}: {why}"),
        None => why.to_string(),
    }
}

/// The result one of T-17's names: `pass`, `fail` or `undecided`.
fn allowed(result: &Value) -> Option<&'static str> {
    crate::cases::RESULTS_ALLOWED.iter().copied().find(|r| result.as_str() == Some(r))
}

/// The lines of an artifact of JSON lines, each an object; or why they are not.
fn lines_of(bytes: &[u8], what: &str) -> Result<Vec<Value>, String> {
    let text = std::str::from_utf8(bytes).map_err(|_| format!("{what} is not UTF-8"))?;
    let mut out = Vec::new();
    for (i, l) in text.lines().enumerate().filter(|(_, l)| !l.trim().is_empty()) {
        let v: Value = serde_json::from_str(l).map_err(|e| format!("line {} of {what} is not JSON: {e}", i + 1))?;
        if !v.is_object() {
            return Err(format!("line {} of {what} is not a JSON object", i + 1));
        }
        out.push(v);
    }
    Ok(out)
}

/// The cases as a judging call is sent them (FS-948): one JSON line per item, `{"case": <item
/// number>, "item": <the item>}`, in the items' order. An item that is JSON is given as that
/// value, any other as its text.
pub fn case_lines(d: &Drome, cases: &[ReadyInput]) -> Result<Vec<u8>, String> {
    let mut out = Vec::new();
    for c in cases {
        let number = c.item.ok_or_else(|| format!("the case {} has no item number", c.artifact))?;
        let bytes = d.store.get(&c.artifact).map_err(|e| e.to_string())?.ok_or_else(|| format!("case {number}, {}, is not in the store", c.artifact))?;
        out.extend(case_line(number, &bytes)?);
    }
    Ok(out)
}

fn case_line(number: u64, item: &[u8]) -> Result<Vec<u8>, String> {
    let text = std::str::from_utf8(item).map_err(|_| format!("case {number} is not text, and a case is sent as a JSON line"))?;
    let item = serde_json::from_str::<Value>(text).unwrap_or_else(|_| Value::String(text.to_string()));
    let mut line = crate::canon::to_vec(&json!({"case": number, "item": item}));
    line.push(b'\n');
    Ok(line)
}

/// What a judging call's `structuredContent` is for a Check of `spec` judging the cases
/// `numbers`, None with no cases (FS-949): a verdict; a result for each case; or an answer for
/// each case, which `answers` reads from an artifact where the Tool gave one. Anything else is
/// `not-a-verdict`; a case with no line, a line for no case, or two for one is FS-710's error.
fn read_result(spec: &Value, numbers: Option<&[u64]>, content: &Value, answers: &dyn Fn(&str) -> Result<Vec<u8>, String>, by: &Value) -> Result<Read, String> {
    let not = |what: &str| format!("{NOT_A_VERDICT}: {what}; the call answered {}", content.to_string().chars().take(300).collect::<String>());
    let Some(numbers) = numbers else {
        let result = allowed(&content["result"]).ok_or_else(|| not("a Check with no cases is answered {\"result\": \"pass\" | \"fail\" | \"undecided\", \"why\"}"))?;
        return Ok(Read::Verdict(result, content["why"].as_str().unwrap_or_default().to_string()));
    };
    if spec["judge"].is_null() {
        let found = content["results"].as_array().ok_or_else(|| not("a Check with cases and no judge is answered {\"results\": [{\"case\", \"result\", \"why\"}]}"))?;
        if found.iter().any(|v| !v.is_object()) {
            return Err(not("each result is an object {\"case\", \"result\", \"why\"}"));
        }
        let by_case = crate::cases::per_case(found, numbers, "the call's results")?;
        return Ok(Read::Cases(Outcome::Cases(
            by_case
                .into_iter()
                .map(|(k, v)| CaseResult {
                    case: k,
                    result: allowed(&v["result"]).unwrap_or("undecided").into(),
                    why: v["why"].as_str().unwrap_or_default().into(),
                    judged_by: by.clone(),
                    version: None,
                })
                .collect(),
        )));
    }
    let found = match &content["answers"] {
        Value::Array(found) if found.iter().all(Value::is_object) => found.clone(),
        v => match crate::tools::named(v) {
            Some((hex, _)) => lines_of(&answers(&hex)?, "the artifact of the call's answers")?,
            None => return Err(not("a Check with a judge is answered {\"answers\": [{\"case\", \"answer\"}]}, or {\"answers\": <artifact>} holding those as lines")),
        },
    };
    let by_case = crate::cases::per_case(&found, numbers, "the call's answers")?;
    Ok(Read::Cases(Outcome::Answers(
        by_case.into_iter().map(|(k, v)| (k, v["answer"].as_str().map(str::to_string).unwrap_or_else(|| crate::canon::to_string(&v["answer"])))).collect(),
    )))
}

/// The answers as a judge program reads them, `/run/drome/answers.jsonl`: one line per case.
fn answer_lines(answers: &BTreeMap<u64, String>) -> Vec<u8> {
    let mut out = Vec::new();
    for (k, answer) in answers {
        out.extend(crate::canon::to_vec(&json!({"case": k, "answer": answer})));
        out.push(b'\n');
    }
    out
}

/// The Check's limit on its call, in seconds: `call.maxRunSeconds`, else FS-737's 600 (FS-952).
pub fn limit_of(spec: &Value) -> u64 {
    spec["call"]["maxRunSeconds"].as_u64().unwrap_or(DEFAULT_LIMIT)
}

/// Judges `output` by the call the Check names: what it found, and what its records name as
/// where it ran, the judging call's id, or the unit of its judge program. With `stop`, a call
/// still working when its attempt ends is cancelled.
pub(crate) async fn run(d: &Arc<Drome>, a: &Arc<Attempt>, check: &Resolved, output: &str, stop: bool) -> (Found, String) {
    let id = format!("jc-{}", hex::encode(rand::random::<[u8; 12]>()));
    let cases = match crate::cases::declares(&check.spec).then(|| crate::cases::items(d, &check.spec)).transpose() {
        Ok(cases) => cases,
        Err(e) => return failed(d, a, check, &id, false, format!("its cases could not be read: {e}")),
    };
    let (read, source) = match Box::pin(call(d, a, check, output, cases.as_deref(), stop, &id)).await {
        Ok(found) => found,
        Err(why) => return failed(d, a, check, &id, cases.is_some(), why),
    };
    match read {
        Read::Verdict(result, why) => {
            d.log(format!("{}: the Check {}@{} was judged by its call {id}: {result}", a.id, check.name, check.version));
            (Found { result, report: crate::canon::to_vec(&json!({"result": result, "why": why})) }, id)
        }
        // Its answers judged by a program, in a unit of its own that holds the Check's resources
        // (FS-950): its records name that unit.
        Read::Cases(Outcome::Answers(answers)) if judge_program(&check.spec) => {
            let lines = answer_lines(&answers);
            Box::pin(crate::checker::in_unit(d, a, check, crate::checker::Judged::Answers(&lines), stop)).await
        }
        Read::Cases(outcome) => {
            let cases = cases.unwrap_or_default();
            let outcome = Box::pin(crate::cases::judged(d, a, check, outcome, &cases, Some(&source))).await;
            d.log(format!("{}: the Check {}@{} was judged by its call {id} on {} cases: {}", a.id, check.name, check.version, cases.len(), outcome.result()));
            let found = Found { result: outcome.result(), report: outcome.report() };
            crate::cases::keep(&id, outcome);
            (found, id)
        }
    }
}

/// The Check's `error`, for `why`: one record, as a Check with cases that ended in error has.
fn failed(d: &Drome, a: &Attempt, check: &Resolved, id: &str, cases: bool, why: String) -> (Found, String) {
    d.log(format!("{}: the Check {}@{} is not judged by its call: {why}", a.id, check.name, check.version));
    let outcome = Outcome::Error(why);
    let found = Found { result: "error", report: outcome.report() };
    if cases {
        crate::cases::keep(id, outcome);
    }
    (found, id.to_string())
}

/// Makes the judging call and reads its result, with the labels of what its Tool answers; or why
/// the Check's result is `error`.
async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, check: &Resolved, output: &str, cases: Option<&[ReadyInput]>, stop: bool, id: &str) -> Result<(Read, Labels), String> {
    let spec = &check.spec["call"];
    let project = crate::runner::project_of(d, &a.job);
    let reference = spec["tool"].as_str().unwrap_or_default();
    let (tool, manifest) = pair(&d.db, &project, reference)?;
    let named = format!("{}.{}", tool.name, tool.served_name());
    // The gates of admission, as they stand now (FS-951): an outside Tool approved for the
    // project, an installed one that does not read changed.
    if manifest["spec"]["outside"] == true && !crate::direct::approved(d, &project, &tool.name, tool.version, &manifest) {
        return Err(format!("{NOT_APPROVED}: the Tool {} version {} is from outside the trust boundary, and the owner has not approved it for {project}: the call {named} is not made", tool.name, tool.version));
    }
    let held = crate::tools::tool_project(d, &project, &tool);
    if let Some(calls) = crate::install::changed_of(d, &held, &tool.name, tool.version) {
        return Err(format!("{}: the Tool {} version {} serves another definition of {} than its installation recorded: the call {named} is not made", crate::install::CHANGED, tool.name, tool.version, calls.join(", ")));
    }
    // What it is sent: the output, and the cases as one artifact of lines, labelled as the cases.
    let size = d.store.size(output).map_err(|e| e.to_string())?.ok_or("the output is not in the store")?;
    let mut labels = crate::labels::of_attempt(d, a, &[output.to_string()])?;
    let mut arguments = match &spec["arguments"] {
        Value::Object(m) => Value::Object(m.clone()),
        _ => json!({}),
    };
    let mut artifacts = vec![output.to_string()];
    arguments[spec["output"].as_str().unwrap_or("output")] = json!({"artifact": format!("sha256:{output}"), "bytes": size});
    if let Some(cases) = cases {
        let mut of_cases = Labels::public();
        for c in cases {
            if let Some(l) = crate::labels::of(&d.db, &c.artifact)? {
                of_cases = of_cases.join(&l);
            }
        }
        let lines = case_lines(d, cases)?;
        let digest = d.store.put(&lines).map_err(|e| e.to_string())?;
        crate::labels::record(&d.db, &digest, &of_cases)?;
        labels = labels.join(&of_cases);
        arguments[spec["cases"].as_str().unwrap_or("cases")] = json!({"artifact": format!("sha256:{digest}"), "bytes": lines.len()});
        if !artifacts.contains(&digest) {
            artifacts.push(digest);
        }
    }
    // No call reaches a Tool the policy does not place the output and the cases on (FS-162).
    if !crate::labels::placed(&a.policy.spec, &labels.level, "tools", &tool.name) {
        return Err(format!(
            "{}: the policy {} does not place {} content on the tool {}, and the output and the cases are labelled {}: the call {named} is not made",
            crate::placement::NO_PLACEMENT,
            a.policy.unplaced_by(&labels.level, "tools", &tool.name),
            labels.level,
            tool.name,
            crate::canon::to_string(&labels.to_json())
        ));
    }
    // What its Tool answers carries the Tool's labels (FS-157), which a judge's placement counts.
    let mut source = crate::labels::tool_result(&a.job, &a.policy.spec, &tool.spec);
    if tool.spec["outside"] == true {
        source.uses.insert(crate::exports::OUTSIDE.into());
    }
    // Written in the project's log as the Check's call (FS-951).
    let row = DirectCall {
        id: id.to_string(),
        project: project.clone(),
        caller: CALLER.into(),
        tool: tool.name.clone(),
        version: tool.version,
        call: tool.served_name().to_string(),
        at: crate::db::now(),
        ended: None,
        outcome: "working".into(),
        check: Some(format!("{}@{}", check.name, check.version)),
        job: Some(a.job.clone()),
    };
    d.db.insert_direct_call(&row).map_err(|e| e.to_string())?;
    d.log(format!("{}: the Check {}@{} judges {output} by the call {named}, as {id}", a.id, check.name, check.version));
    // Bounded by the Check's limit, on the durable clock, and by its Tool's own, whichever ends
    // first (FS-952): past the Check's, a task is cancelled (T-9).
    let limit = limit_of(&check.spec);
    let cancel = Arc::new(tokio::sync::Notify::new());
    let mut raw = crate::direct::Raw::default();
    let (answer, cut) = {
        let mut made = Box::pin(crate::direct::run(d, id, &project, &tool, arguments, artifacts, source.clone(), cancel.clone(), None, &mut raw));
        let mut cut = None;
        let answer = tokio::select! {
            answer = &mut made => answer,
            _ = crate::db::sleep_on_clock(Duration::from_secs(limit)) => {
                cut = Some(format!("run-time: the call {named} had not ended at the Check's limit of {limit} s: it was cancelled"));
                cancel.notify_one();
                made.await
            }
            _ = crate::checker::ended(stop, a) => {
                cut = Some(format!("its attempt ended while the call {named} was working: it was cancelled"));
                cancel.notify_one();
                made.await
            }
        };
        (answer, cut)
    };
    let outcome = match &cut {
        Some(_) => "cancelled",
        None => answer["outcome"].as_str().unwrap_or("error"),
    };
    let _ = d.db.end_direct_call(id, outcome);
    if let Some(why) = cut {
        return Err(why);
    }
    // A call that fails, whatever its class, is the Check's error, and is not made again (FS-952).
    let text = answer["result"]["text"].as_str().unwrap_or_default();
    let Some(result) = raw.result.filter(|_| outcome == "complete" || outcome == "error") else {
        return Err(error(raw.class, format!("the call {named} failed: {text}")));
    };
    if result["isError"] == true {
        let class = result["_meta"]["drome/class"].as_str();
        return Err(error(class, format!("the call {named} answered an error: {text}")));
    }
    let numbers: Option<Vec<u64>> = cases.map(|c| c.iter().filter_map(|i| i.item).collect());
    let fetched = |hex: &str| -> Result<Vec<u8>, String> {
        d.store.get(hex).map_err(|e| e.to_string())?.ok_or_else(|| format!("the artifact sha256:{hex} of the call's answers is not in the store"))
    };
    let by = json!({"tool": tool.reference()});
    let read = read_result(&check.spec, numbers.as_deref(), &result["structuredContent"], &fetched, &by)?;
    Ok((read, source))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(spec: Value) -> Value {
        json!({"apiVersion": "drome/v0", "kind": "Check", "metadata": {"name": "c", "version": 1}, "spec": spec})
    }

    fn call() -> Value {
        json!({"tool": "judge.verdict", "output": "weights"})
    }

    #[test]
    fn a_check_declares_runs_or_call_and_a_judge_program_is_a_calls() {
        let runs = json!({"image": "i", "command": ["c"]});
        assert!(shape_reasons(&check(json!({"call": call()}))).is_empty());
        assert!(shape_reasons(&check(json!({"runs": runs}))).is_empty());
        let both = shape_reasons(&check(json!({"runs": runs, "call": call()})));
        assert!(both.len() == 1 && both[0].contains(RUNS_OR_CALL), "{both:?}");
        let neither = shape_reasons(&check(json!({})));
        assert!(neither.len() == 1 && neither[0].contains(RUNS_OR_CALL), "{neither:?}");
        let judged = shape_reasons(&check(json!({"runs": runs, "judge": {"program": runs}})));
        assert!(judged.len() == 1 && judged[0].contains(RUNS_OR_CALL), "{judged:?}");
        let resources = shape_reasons(&check(json!({"call": call(), "resources": {"cpus": 1}})));
        assert!(resources.len() == 1 && resources[0].contains(RESOURCES_ARE_THE_JUDGES), "{resources:?}");
        assert!(shape_reasons(&check(json!({"call": call(), "cases": "ds", "resources": {"cpus": 1}, "judge": {"program": runs}}))).is_empty());
    }

    fn db() -> (tempfile::TempDir, Db) {
        let dir = tempfile::tempdir().unwrap();
        let db = Db::open(&dir.path().join("d.db")).unwrap();
        let tool = |outside: bool| {
            json!({"kind": "Tool", "metadata": {"name": "judge", "version": 1},
                   "spec": {"endpoint": "mcp://127.0.0.1:1/mcp", "outside": outside, "calls": {"verdict": {"class": "reads"}, "other": {"class": "reads"}}}})
        };
        db.register("Tool", "judge", 1, &tool(false)).unwrap();
        db.register("Tool", "own", 1, &json!({"kind": "Tool", "metadata": {"name": "own", "version": 1}, "spec": {"class": "sandbox", "sandbox": {"image": "i"}}})).unwrap();
        (dir, db)
    }

    #[test]
    fn a_call_names_a_call_its_tool_lists_and_its_arguments_are_not_dromes() {
        let (_dir, db) = db();
        let p = crate::db::DEFAULT;
        assert!(registration_reasons(&db, p, &check(json!({"call": call()}))).is_empty());
        let (tool, _) = pair(&db, p, "judge.verdict").unwrap();
        assert_eq!((tool.name.as_str(), tool.version, tool.call.as_deref(), tool.spec["class"].as_str()), ("judge", 1, Some("verdict"), Some("reads")));
        for reference in ["judge.missing", "judge", "nothing.verdict", "own.run"] {
            let r = registration_reasons(&db, p, &check(json!({"call": {"tool": reference, "output": "weights"}})));
            assert!(r.len() == 1 && r[0].contains(crate::server_tools::UNKNOWN_CALL) && r[0].contains(reference), "{reference}: {r:?}");
        }
        let r = registration_reasons(&db, p, &check(json!({"call": {"tool": "judge.verdict", "output": "weights", "arguments": {"weights": 1, "more": 2}}})));
        assert!(r.len() == 1 && r[0].contains(ARGUMENT_IS_DROMES) && r[0].contains("weights"), "{r:?}");
        let r = registration_reasons(&db, p, &check(json!({"cases": "ds", "call": {"tool": "judge.verdict", "output": "weights", "cases": "cases", "arguments": {"cases": []}}})));
        assert!(r.len() == 1 && r[0].contains(ARGUMENT_IS_DROMES) && r[0].contains("/cases"), "{r:?}");
        assert!(registration_reasons(&db, p, &check(json!({"runs": {"image": "i", "command": ["c"]}}))).is_empty());
    }

    #[test]
    fn a_job_is_gated_by_who_may_use_the_call_of_each_check_it_names() {
        let (_dir, db) = db();
        let p = crate::db::DEFAULT;
        db.register("Check", "c-call", 1, &check(json!({"call": call()}))).unwrap();
        db.register("Check", "c-runs", 1, &check(json!({"runs": {"image": "i", "command": ["c"]}}))).unwrap();
        db.register("Policy", "pol", 1, &json!({"spec": {"adoption": [{"kind": "Model", "name": "m", "cases": [{"check": "c-call"}]},
                                                                     {"kind": "Model", "name": "other", "cases": [{"check": "c-call"}]}]}}))
            .unwrap();
        let job = |nodes: Value, accepts: Value| json!({"spec": {"policy": "pol", "nodes": nodes, "accepts": accepts}});
        let may = |tool: &str, call: &str| tool == "judge" && call == "other";
        let all = |_: &str, _: &str| true;
        // Named by a contract, by a named output, by the acceptance contract, by an adoption case.
        for m in [
            job(json!([{"name": "n1", "output": {"checks": ["c-call", "c-runs"]}}]), Value::Null),
            job(json!([{"name": "n1", "outputs": [{"name": "o", "checks": ["c-call"]}]}]), Value::Null),
            job(json!([{"name": "n1"}]), json!({"checks": ["c-call"]})),
            job(json!([{"name": "g1", "registers": {"kind": "Model", "name": "m"}}]), Value::Null),
        ] {
            let r = grant_reasons(&db, p, "member-2", &m, &may);
            assert!(r.len() == 1 && r[0].starts_with(NOT_GRANTED) && r[0].contains("c-call@1") && r[0].contains("judge.verdict") && r[0].contains("member-2"), "{r:?}");
            assert!(grant_reasons(&db, p, "member-1", &m, &all).is_empty());
        }
        // A Check that runs a program, and an adoption case of what no node registers, gate nothing.
        let none = |_: &str, _: &str| false;
        assert!(grant_reasons(&db, p, "member-2", &job(json!([{"name": "n1", "output": {"checks": ["c-runs"]}}]), Value::Null), &none).is_empty());
        assert!(grant_reasons(&db, p, "member-2", &job(json!([{"name": "g1", "registers": {"kind": "Model", "name": "unlisted"}}]), Value::Null), &none).is_empty());
    }

    #[test]
    fn a_job_is_refused_a_check_whose_tool_is_outside_and_not_approved() {
        let (_dir, db) = db();
        let p = crate::db::DEFAULT;
        db.register("Check", "c-call", 1, &check(json!({"call": call()}))).unwrap();
        let spec = json!({"nodes": [{"name": "n1", "output": {"checks": ["c-call"]}}]});
        assert!(approval_reasons(&db, p, &spec, &Value::Null).is_empty());
        let outside = json!({"kind": "Tool", "metadata": {"name": "judge", "version": 2},
                             "spec": {"endpoint": "mcp://127.0.0.1:1/mcp", "outside": true, "calls": {"verdict": {"class": "reads"}}}});
        db.register("Tool", "judge", 2, &outside).unwrap();
        let r = approval_reasons(&db, p, &spec, &Value::Null);
        assert!(r.len() == 1 && r[0].starts_with(NOT_APPROVED) && r[0].contains("c-call@1") && r[0].contains("judge.verdict"), "{r:?}");
    }

    fn none(_: &str) -> Result<Vec<u8>, String> {
        Err("no artifact".into())
    }

    #[test]
    fn a_verdict_is_the_result_of_a_check_with_no_cases() {
        let spec = json!({"call": call()});
        let by = json!({"tool": "judge@1.verdict"});
        for result in ["pass", "fail", "undecided"] {
            let Ok(Read::Verdict(r, why)) = read_result(&spec, None, &json!({"result": result, "why": "w"}), &none, &by) else { panic!("{result}") };
            assert_eq!((r, why.as_str()), (result, "w"));
        }
        for content in [json!({"result": "maybe"}), json!({"results": []}), Value::Null, json!("ok")] {
            let Err(e) = read_result(&spec, None, &content, &none, &by) else { panic!("{content}") };
            assert!(e.starts_with(NOT_A_VERDICT), "{e}");
        }
    }

    #[test]
    fn results_are_one_for_each_case_under_the_rules_of_a_programs() {
        let spec = json!({"call": call(), "cases": "ds"});
        let by = json!({"tool": "judge@1.verdict"});
        let results = |pairs: &[(u64, &str)]| json!({"results": pairs.iter().map(|(k, r)| json!({"case": k, "result": r, "why": "w"})).collect::<Vec<_>>()});
        let Ok(Read::Cases(o)) = read_result(&spec, Some(&[1, 2, 3]), &results(&[(1, "pass"), (2, "fail"), (3, "undecided")]), &none, &by) else { panic!() };
        assert_eq!(o.result(), "fail");
        let Outcome::Cases(c) = o else { panic!() };
        assert_eq!(c.iter().map(|r| (r.case, r.result.as_str())).collect::<Vec<_>>(), [(1, "pass"), (2, "fail"), (3, "undecided")]);
        assert_eq!(c[0].judged_by, by);
        let Err(e) = read_result(&spec, Some(&[1, 2, 3]), &results(&[(1, "pass"), (2, "pass")]), &none, &by) else { panic!() };
        assert!(e.contains("case 3") && e.contains("missing"), "{e}");
        let Err(e) = read_result(&spec, Some(&[1, 2]), &results(&[(1, "pass"), (2, "pass"), (4, "pass")]), &none, &by) else { panic!() };
        assert!(e.contains("case 4") && e.contains("unknown"), "{e}");
        let Err(e) = read_result(&spec, Some(&[1, 2]), &results(&[(1, "pass"), (1, "pass"), (2, "pass")]), &none, &by) else { panic!() };
        assert!(e.contains("case 1") && e.contains("twice"), "{e}");
        // A verdict, or answers, where results are due is no verdict.
        for content in [json!({"result": "pass"}), json!({"answers": [{"case": 1, "answer": "a"}]}), json!({"results": ["pass"]})] {
            let Err(e) = read_result(&spec, Some(&[1]), &content, &none, &by) else { panic!("{content}") };
            assert!(e.starts_with(NOT_A_VERDICT), "{e}");
        }
    }

    #[test]
    fn answers_are_read_from_the_result_or_from_the_artifact_it_names() {
        let spec = json!({"call": call(), "cases": "ds", "judge": {"model": "tm"}});
        let by = Value::Null;
        let listed = json!({"answers": [{"case": 1, "answer": "one"}, {"case": 2, "answer": {"n": 2}}]});
        let Ok(Read::Cases(Outcome::Answers(a))) = read_result(&spec, Some(&[1, 2]), &listed, &none, &by) else { panic!() };
        assert_eq!(a, BTreeMap::from([(1, "one".to_string()), (2, "{\"n\":2}".to_string())]));
        let hex = "a".repeat(64);
        let named = json!({"answers": {"artifact": format!("sha256:{hex}"), "bytes": 3}});
        let held = |h: &str| if h == hex { Ok(b"{\"case\": 1, \"answer\": \"one\"}\n\n{\"case\": 2, \"answer\": \"two\"}\n".to_vec()) } else { Err("another".into()) };
        let Ok(Read::Cases(Outcome::Answers(a))) = read_result(&spec, Some(&[1, 2]), &named, &held, &by) else { panic!() };
        assert_eq!(a, BTreeMap::from([(1, "one".to_string()), (2, "two".to_string())]));
        let Err(e) = read_result(&spec, Some(&[1, 2, 3]), &named, &held, &by) else { panic!() };
        assert!(e.contains("case 3") && e.contains("missing"), "{e}");
        let Err(e) = read_result(&spec, Some(&[1]), &json!({"results": []}), &none, &by) else { panic!() };
        assert!(e.starts_with(NOT_A_VERDICT), "{e}");
        assert_eq!(answer_lines(&a), b"{\"answer\":\"one\",\"case\":1}\n{\"answer\":\"two\",\"case\":2}\n".to_vec());
    }

    #[test]
    fn a_case_is_sent_as_a_numbered_line_holding_its_item() {
        assert_eq!(case_line(2, b"{\"question\": \"q\"}").unwrap(), b"{\"case\":2,\"item\":{\"question\":\"q\"}}\n".to_vec());
        assert_eq!(case_line(1, b"plain text\nof two lines").unwrap(), b"{\"case\":1,\"item\":\"plain text\\nof two lines\"}\n".to_vec());
        assert!(case_line(3, &[0xff, 0xfe]).unwrap_err().contains("case 3"));
    }

    /// FS-951: a judging call is in its project's log as its Check's, with when and its outcome,
    /// across a restart; a direct call names no Check.
    #[test]
    fn a_judging_call_is_logged_as_its_checks_and_survives_a_reopen() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("d.db");
        let row = |id: &str, check: Option<&str>| DirectCall {
            id: id.into(),
            project: "default".into(),
            caller: if check.is_some() { CALLER.into() } else { "member-1".into() },
            tool: "judge".into(),
            version: 1,
            call: "verdict".into(),
            at: crate::db::now(),
            ended: None,
            outcome: "working".into(),
            check: check.map(str::to_string),
            job: check.map(|_| "j1".to_string()),
        };
        {
            let db = Db::open(&path).unwrap();
            db.insert_direct_call(&row("jc-1", Some("c-call@1"))).unwrap();
            db.insert_direct_call(&row("dc-1", None)).unwrap();
            db.end_direct_call("jc-1", "complete").unwrap();
        }
        let db = Db::open(&path).unwrap();
        let listed: Vec<Value> = db.direct_calls("default").unwrap().iter().map(DirectCall::to_json).collect();
        let judging = listed.iter().find(|c| c["id"] == "jc-1").unwrap();
        assert_eq!((judging["check"].as_str(), judging["job"].as_str(), judging["call"].as_str(), judging["outcome"].as_str()), (Some("c-call@1"), Some("j1"), Some("judge.verdict"), Some("complete")));
        assert!(judging["at"].is_string() && judging["ended"].is_string());
        let direct = listed.iter().find(|c| c["id"] == "dc-1").unwrap();
        assert!(direct.get("check").is_none() && direct.get("job").is_none());
        assert_eq!(db.direct_call("jc-1").unwrap().unwrap().check.as_deref(), Some("c-call@1"));
    }

    #[test]
    fn the_checks_limit_is_its_own_or_600_seconds() {
        assert_eq!(limit_of(&json!({"call": {"tool": "t.c", "output": "o"}})), 600);
        assert_eq!(limit_of(&json!({"call": {"tool": "t.c", "output": "o", "maxRunSeconds": 900}})), 900);
    }
}
