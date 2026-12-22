// SPDX-License-Identifier: Apache-2.0

//! The tool proxy (ARCHITECTURE.md, "Tool proxy"): makes every tool call an attempt asks for,
//! between two commits — its intent before it is made (FS-1, FS-13), its catalogue entry and
//! settlement after it returns (FS-2, FS-23) — and never an act after its job's cancellation
//! (FS-12).
//!
//! Before anything is made, the proxy decides what the call is (1.2):
//!
//! - a call drome's own `concern` names, anywhere in the same response, is not made: the node
//!   blocks on a question carrying the concern's reason (FS-43, FS-44);
//! - a tool the node is not granted is refused, closed `refused` and never invoked (FS-29,
//!   FS-30), unless the node declares it under `proposes`, when it is recorded as a proposed
//!   action instead (FS-32, FS-33);
//! - an `acts` call that its node's approval mode does not pre-approve waits for an approval:
//!   the attempt ends `blocked` on a question, and drome makes the call itself on an allow
//!   (FS-34, FS-35, FS-39, FS-374), or denies it at once when no one may answer (FS-36);
//! - anything else is made, with its compensation named in the intent (FS-42) and its
//!   credential attached at the call and nowhere else (FS-56 to FS-60).
//!
//! And, from area 1.5, before any of that:
//!
//! - no call is made once the node's spend has reached its cap: the attempt ends `budget`
//!   (FS-108, FS-109);
//! - a call identical in tool and arguments to the calls the attempt has just made, as many times
//!   in a row as the policy's loop threshold, is not made: the attempt ends `loop` (FS-110,
//!   FS-111);
//! - drome's own `end` (until area 4.8 `fail`) and `complain` end the attempt with the class the
//!   task gives, or `upstream`; a class the task may not claim is answered with an error, and the
//!   attempt goes on (FS-93, FS-106, FS-382). drome reads the whole response first, so an `end`
//!   beside a call the loop detector stops is recorded, and loses (FS-95). From area 4.8, `end`
//!   with the class `request` asks the session or the owner instead: the attempt ends `blocked`
//!   on the request, with no class (FS-518; requests.rs).
//!
//! And, from area 2.4, a program's call that carries out a proposal is made only if its tool is
//! the one proposed and the digest of its arguments the one recorded; otherwise no call is made,
//! and the attempt ends `policy` (FS-148, FS-149). Its intent names the proposal.
use std::sync::Arc;

use serde_json::{Value, json};

use crate::Drome;
use crate::admission::{parse_ref, tool_class};
use crate::canon;
use crate::db::CallRow;
use crate::gateway::{ended, is_cancelled, settled_message, tool_calls};
use crate::records::*;
use crate::recovery::TASK_CLASSES;

/// The class a program may end itself with before its memory limit, its reason beginning
/// `memory` (FS-382 as amended in specs-fixes-15-v5).
const MEMORY_BUDGET: &str = "budget";
use crate::runner::{self, Attempt, Ending, Ev, Resolved};
use crate::seams::Point;
use crate::unit_api::Fault;

/// drome's own `concern` tool, as a model sees it (ARCHITECTURE.md, "drome's own tools").
pub const CONCERN: &str = "drome_concern";
/// What a `drome_concern` call naming no call of its response is told (FS-505).
pub const CONCERN_NAMES_A_CALL: &str = "a concern names a call of yours in this response";
/// drome's own `remember`: a note kept for the rest of the attempt (FS-79, FS-80).
pub const REMEMBER: &str = "drome_remember";
/// drome's own read of the store: an artifact the attempt may read, by its digest (FS-63).
pub const READ: &str = "drome_read";
/// drome's own `end`, `fail` until area 4.8: the task ends its attempt with a class it may give and
/// a reason (FS-93, FS-382), or asks with the class `request` (FS-518).
pub const END: &str = "drome_end";
/// drome's own `complain`: the task ends its attempt on one of its inputs, `upstream` (FS-106).
pub const COMPLAIN: &str = "drome_complain";
/// The code a call that tries to set a label is refused with (FS-158).
pub const LABELS_NOT_SETTABLE: &str = "labels-not-settable";

/// What a unit asks the proxy for.
pub enum Ask {
    /// An agent names a tool call of a response drome settled; it never supplies arguments.
    Agent { response: String, index: u64 },
    /// A program names a tool and its arguments, and the proposal it carries out, if it does.
    Program { tool: String, arguments: Value, proposal: Option<String> },
}

/// `POST /v1/tool/call`.
pub async fn call(d: &Arc<Drome>, a: &Arc<Attempt>, ask: Ask) -> Result<Value, Fault> {
    match ask {
        Ask::Agent { response, index } => agent_call(d, a, &response, index).await,
        Ask::Program { tool, arguments, proposal } => {
            if is_cancelled(d, a)? {
                return Ok(ended(&runner::end(d, a, Ending::cancelled()).await));
            }
            if let Some(ending) = crate::gateway::over_budget(d, a)? {
                return Ok(ended(&runner::end(d, a, ending).await));
            }
            let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
            let call = next_call(a, &calls);
            // A program is offered end and complain, and from area 6.2 read and export; remember
            // is an agent's.
            if tool == END || tool == COMPLAIN {
                return ending_call(d, a, &call, &tool, &arguments, None, None).await;
            }
            if tool == READ {
                return own(d, a, &call, &tool, &arguments, None).await;
            }
            if tool == crate::exports::EXPORT {
                return crate::exports::call(d, a, &call, Ok(arguments), None).await;
            }
            if tool == crate::appends::APPEND {
                return crate::appends::call(d, a, &call, Ok(arguments), None).await;
            }
            if tool == crate::registrations::REGISTER {
                return crate::registrations::call(d, a, &call, Ok(arguments), None).await;
            }
            // drome's own publish of a named output, a read (2.6); a program's way is drome-output.
            if tool == crate::outputs::PUBLISH {
                return crate::outputs::call(d, a, &call, Ok(arguments), None).await;
            }
            // A pair is named from here on as a model is offered it, `<tool>_<call>`, so that
            // its calls are counted, and compared by the loop detector, as one tool's (11.1).
            let tool = a.tool(&tool).map(Resolved::offered).unwrap_or(tool);
            if let Some(p) = &proposal {
                if let Some(ending) = unmatched(d, a, &call, &tool, &arguments, p)? {

                    return Ok(ended(&runner::end(d, a, ending).await));
                }
            }
            if repeats(a, &calls, &tool, &canon::sha256(&canon::to_vec(&arguments))) {
                return loop_stop(d, a, &call, &tool, &arguments, None, vec![]).await;
            }
            decide(d, a, &call, &tool, Ok(arguments), None, proposal).await
        }
    }
}

/// The id of the attempt's next call.
pub fn next_call(a: &Attempt, calls: &[CallRow]) -> String {
    format!("{}-c{}", a.id, calls.len() + 1)
}

/// What the loop is told of a call already decided, when it asks for it again.
fn told(c: &CallRow) -> &'static str {
    match (c.state.as_str(), c.outcome.as_deref()) {
        ("settled", _) => "settled",
        // A post made is not an act, and has no settlement (9.1).
        (_, Some(crate::conversations::POSTED)) => "settled",
        // Nor is a wait (9.2).
        (_, Some(crate::conversations::WAITED)) => "settled",
        (_, Some("refused")) => "refused",
        (_, Some("proposed")) => "proposed",
        _ => "ended",
    }
}

async fn agent_call(d: &Arc<Drome>, a: &Arc<Attempt>, response: &str, index: u64) -> Result<Value, Fault> {
    let m = d
        .db
        .call(&a.job, response)
        .map_err(Fault::db)?
        .filter(|c| c.attempt == a.id && c.target_kind == "model" && c.state == "settled")
        .ok_or_else(|| Fault::bad("unknown-response", &format!("{response} is no settled response of this attempt")))?;
    let message = settled_message(d, &m)?;
    let tcs = tool_calls(&message);
    let tc = tcs
        .get(index as usize)
        .cloned()
        .ok_or_else(|| Fault::bad("unknown-index", &format!("{response} holds no tool call {index}")))?;
    // Decided already: a loop going on in a new unit asks again, and is told what happened.
    let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
    if let Some(c) = calls.iter().find(|c| c.from_response.as_deref() == Some(response) && c.from_index == Some(index)) {
        // A call its tool keeps running as a task, made before drome last stopped: drome asks
        // about the task again, and sends no second call (10.2, FS-772).
        if c.state == "pending" && c.target_kind == "tool" {
            if let (Some(task), Some(tool)) = (crate::tools::task_of(d, &a.job, &c.call).filter(|t| !t.started), a.tool(&c.target_name).cloned()) {
                return go_on(d, a, c, &tool, task).await;
            }
        }
        return Ok(json!({"outcome": told(c), "call": c.call}));
    }
    if is_cancelled(d, a)? {
        return Ok(ended(&runner::end(d, a, Ending::cancelled()).await));
    }
    let name = tc["function"]["name"].as_str().unwrap_or_default();
    let from = FromResponse { response: response.into(), index };
    // drome reads the whole response before it makes any call in it: a concern anywhere in it
    // stops the call it names (FS-43).
    if name == CONCERN {
        let args: Value = serde_json::from_str(tc["function"]["arguments"].as_str().unwrap_or("{}")).unwrap_or(Value::Null);
        let named = args["call"].as_str().and_then(|id| tcs.iter().position(|t| t["id"] == id && t["function"]["name"] != CONCERN));
        // A concern is the stop of a call (FS-43): one that names no tool call of its response is
        // answered `bad-arguments`, and the attempt goes on, with no question (FS-505).
        let Some(i) = named else {
            let call = next_call(a, &calls);
            let error = json!({"error": {"code": "bad-arguments", "message": CONCERN_NAMES_A_CALL}});
            own_record(d, a, &call, name, &args, Some(from), &canon::to_string(&error), true).await?;
            return Ok(own_told(a, &call, true, error));
        };
        let reason = args["reason"].as_str().unwrap_or("no reason given").to_string();
        return concern(d, a, response, (i as u64, tcs[i].clone()), reason).await;
    }
    if let Some(reason) = concern_on(&tcs, tc["id"].as_str().unwrap_or_default()) {
        return concern(d, a, response, (index, tc.clone()), reason).await;
    }
    if let Some(ending) = crate::gateway::over_budget(d, a)? {
        return Ok(ended(&runner::end(d, a, ending).await));
    }
    let arguments = serde_json::from_str::<Value>(tc["function"]["arguments"].as_str().unwrap_or("{}"))
        .map_err(|e| (format!("the call's arguments are not JSON: {e}"), tc["function"]["arguments"].as_str().unwrap_or("").to_string()));
    let call = next_call(a, &calls);
    // Nothing sets a label from inside a unit: a call carrying `labels` is refused, and nothing
    // is stored or called (FS-158).
    if let Ok(args) = &arguments {
        if args.get("labels").is_some() {
            let digest = d.store.put(&canon::to_vec(args)).map_err(Fault::io)?;
            let bare = name.split('@').next().unwrap_or(name);
            let reason = format!("{LABELS_NOT_SETTABLE}: labels are computed by drome from what the attempt read, never set by it");
            return refuse(d, a, &call, bare, &digest, Some(from), reason).await;
        }
    }
    if let (END | COMPLAIN, Ok(arguments)) = (name, &arguments) {
        let looping = loop_in_response(a, &calls, response, &tcs, index as usize);
        return ending_call(d, a, &call, name, arguments, Some(from), looping).await;
    }
    // drome's own wait, for a member's conversations (9.2): never counted by the loop detector,
    // nor breaking a run of other calls, since it is no call made (FS-461).
    if name == crate::conversations::WAIT && !crate::conversations::joined(d, a).map_err(|e| Fault::internal(&e))?.is_empty() {
        return crate::conversations::wait(d, a, &call, arguments.map_err(|(reason, _)| reason), Some(from)).await;
    }
    if let Ok(args) = &arguments {
        let bare = name.split('@').next().unwrap_or(name);
        if repeats(a, &calls, bare, &canon::sha256(&canon::to_vec(args))) {
            return loop_stop(d, a, &call, bare, args, Some(from), vec![]).await;
        }
    }
    // drome's own growth tool: a creation, admitted as a declaration is (4.4).
    if name == crate::growth::CREATE {
        return crate::growth::call(d, a, &call, arguments.map_err(|(reason, _)| reason), Some(from)).await;
    }
    // drome's own export: an act its node declares (6.2).
    if name == crate::exports::EXPORT {
        return crate::exports::call(d, a, &call, arguments.map_err(|(reason, _)| reason), Some(from)).await;
    }
    // drome's own append: an act its node declares (7.1).
    if name == crate::appends::APPEND {
        return crate::appends::call(d, a, &call, arguments.map_err(|(reason, _)| reason), Some(from)).await;
    }
    // drome's own registration: a proposal of a new version its node declares, for the owner (7.2).
    if name == crate::registrations::REGISTER {
        return crate::registrations::call(d, a, &call, arguments.map_err(|(reason, _)| reason), Some(from)).await;
    }
    if let (REMEMBER | READ, Ok(arguments)) = (name, &arguments) {
        return own(d, a, &call, name, arguments, Some(from)).await;
    }
    // drome's own publish of a named output: a read, never an act (2.6, FS-666).
    if name == crate::outputs::PUBLISH {
        return crate::outputs::call(d, a, &call, arguments.map_err(|(reason, _)| reason), Some(from)).await;
    }
    // drome's own post, to a member's conversations (9.1); anyone else's is a tool not granted.
    if name == crate::conversations::POST && !crate::conversations::joined(d, a).map_err(|e| Fault::internal(&e))?.is_empty() {
        return crate::conversations::call(d, a, &call, arguments.map_err(|(reason, _)| reason), Some(from)).await;
    }
    decide(d, a, &call, name, arguments, Some(from), None).await
}

/// Why a call that carries out `proposal` does not match it, as an ending, or None if it
/// matches: the proposal is one the node was given, its tool is the one proposed, and the digest
/// of the canonical JSON of the arguments sent is the one recorded (FS-148, FS-149). A call that
/// does not match is not made: it is closed `refused`, and the attempt ends `policy`, structural,
/// shown by the `proposed` record and that closing (FS-92).
fn unmatched(d: &Drome, a: &Attempt, call: &str, tool: &str, arguments: &Value, proposal: &str) -> Result<Option<Ending>, Fault> {
    let bare = tool.split('@').next().unwrap_or(tool);
    let digest = d.store.put(&canon::to_vec(arguments)).map_err(Fault::io)?;
    let why = match a.proposal(proposal) {
        None => format!("{proposal} is no proposal {} was given to carry out", a.node),
        Some(p) if p.tool != bare && Some(p.tool.clone()) != a.tool(bare).map(Resolved::offered) => {
            format!("the proposal {proposal} is a call to {}, not to {bare}", p.tool)
        }
        Some(p) if p.arguments != digest => {
            format!("the arguments sent, {digest}, are not those recorded when {proposal} was proposed, {}", p.arguments)
        }
        Some(_) => return Ok(None),
    };
    let proposed = d.db.seq_of(&a.job, Proposed::KIND, "call", proposal).map_err(Fault::db)?;
    let rec = Closing {
        target: Some(target_named(d, a, bare)),
        attempt: Some(a.id.clone()),
        arguments: Some(digest),
        ..Closing::of(call, "refused", why.clone())
    };
    let mut records: Vec<Ev> = proposed.into_iter().map(Ev::Seq).collect();
    records.push(Ev::Before(0));
    Ok(Some(Ending { before: vec![rec.record()], ..Ending::fail("policy", "structural", &why, records) }))
}

/// Whether a call to `tool` with arguments whose digest is `digest` is identical to the calls
/// the attempt has just made, as many times in a row as the loop threshold: the loop detector
/// compares tool and canonical arguments, over the calls made, in the order the log records them
/// (FS-110).
fn repeats(a: &Attempt, calls: &[CallRow], tool: &str, digest: &str) -> bool {
    let made = calls.iter().filter(|c| c.target_kind == "tool" && c.state == "settled");
    let run = made.rev().take_while(|c| c.target_name == tool && c.arguments == digest).count() as u64;
    run >= a.limits.loop_threshold
}

/// A call later in the response than `index` that the loop detector would stop, taking the calls
/// between as made: drome reads the whole response, so an `end` beside it loses (FS-95).
fn loop_in_response(a: &Attempt, calls: &[CallRow], response: &str, tcs: &[Value], index: usize) -> Option<(usize, String, Value)> {
    let mut made: Vec<(String, String)> = calls
        .iter()
        .filter(|c| c.target_kind == "tool" && c.state == "settled")
        .map(|c| (c.target_name.clone(), c.arguments.clone()))
        .collect();
    for (j, tc) in tcs.iter().enumerate().skip(index + 1) {
        let name = tc["function"]["name"].as_str().unwrap_or_default();
        let name = name.split('@').next().unwrap_or(name);
        let decided = calls.iter().any(|c| c.from_response.as_deref() == Some(response) && c.from_index == Some(j as u64));
        if decided || [END, COMPLAIN, CONCERN].contains(&name) {
            continue;
        }
        let Ok(args) = serde_json::from_str::<Value>(tc["function"]["arguments"].as_str().unwrap_or("{}")) else { continue };
        let digest = canon::sha256(&canon::to_vec(&args));
        let run = made.iter().rev().take_while(|(t, g)| t == name && *g == digest).count() as u64;
        if run >= a.limits.loop_threshold {
            return Some((j, name.to_string(), args));
        }
        made.push((name.to_string(), digest));
    }
    None
}

/// The call the loop detector stops: not made, closed `refused`, and the attempt ends `loop`,
/// shown by that closing (FS-110, FS-111, FS-91).
async fn loop_stop(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    tool: &str,
    arguments: &Value,
    from: Option<FromResponse>,
    overruled: Vec<Value>,
) -> Result<Value, Fault> {
    let digest = d.store.put(&canon::to_vec(arguments)).map_err(Fault::io)?;
    let reason = format!(
        "the loop detector stopped it: {} calls in a row to {tool} with the same arguments reach the loop threshold",
        a.limits.loop_threshold + 1
    );
    let rec = Closing {
        target: Some(target_named(d, a, tool)),
        from,
        attempt: Some(a.id.clone()),
        arguments: Some(digest),
        ..Closing::of(call, "refused", reason.clone())
    };
    let ending = Ending { before: vec![rec.record()], overruled, ..Ending::fail("loop", "structural", &reason, vec![Ev::Before(0)]) };
    Ok(ended(&runner::end(d, a, ending).await))
}

/// A call to drome's own `end` or `complain`. One the task may make ends the attempt with its
/// class, source `task` — or `upstream` for a complaint — shown by the call's intent (FS-93,
/// FS-106), unless the response also holds a call the loop detector stops, whose class is
/// stricter (FS-95). One it may not — a class it cannot claim, an input it was not given — is
/// answered with an error result, and the attempt goes on (FS-382); so is an `end` whose `to` or
/// `expects` its class cannot carry, `bad-arguments` (FS-518). An `end` with the class `request`
/// ends the attempt `blocked` on the request it raises, with no class (FS-518, FS-519).
async fn ending_call(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    name: &str,
    arguments: &Value,
    from: Option<FromResponse>,
    looping: Option<(usize, String, Value)>,
) -> Result<Value, Fault> {
    let reason = arguments["reason"].as_str().unwrap_or_default().to_string();
    let mut asked = None;
    let (class, refusal): (&'static str, Option<Value>) = if name == END {
        let given = arguments["class"].as_str().unwrap_or_default();
        // A program ends itself `budget` only before its memory limit, its reason beginning
        // `memory` (specs-fixes-15-v5, FS-382 as amended; academia's guard, FS-744).
        let memory_budget = (a.is_program() && reason.trim().starts_with("memory")).then_some(MEMORY_BUDGET);
        let allowed = TASK_CLASSES.iter().copied().chain(std::iter::once(crate::requests::REQUEST)).chain(memory_budget).find(|c| *c == given);
        let never_asks = allowed == Some(crate::requests::REQUEST) && !crate::requests::may_ask(&a.decl);
        match allowed.map(|c| (c, crate::requests::check(c, arguments))) {
            // A node declaring `requests: none` may not ask: told so, and the attempt goes on (FS-704).
            Some(_) if never_asks => ("", Some(json!({"error": {
                "code": "bad-arguments",
                "message": "this node may not ask: requests is none",
            }}))),
            Some((c, Ok(a))) => {
                asked = a;
                (c, None)
            }
            Some((c, Err(field))) => ("", Some(json!({"error": {
                "code": "bad-arguments",
                "field": field,
                "message": if c == crate::requests::REQUEST {
                    format!("a request takes to, session or owner, and optionally expects, a JSON Schema: its {field} is not one")
                } else {
                    format!("{field} is carried only by the class request, not by {c}")
                },
            }}))),
            None => ("", Some(json!({"error": {
                "code": "class-not-allowed",
                "message": format!("a task may end itself with the class {}, or ask with request, not {given:?}: drome observes the others itself", TASK_CLASSES.join(", ")),
            }}))),
        }
    } else {
        // An input the attempt was given: one its node's `ready` record names, or one it read as
        // an input, as a program reads its checkpoint.
        let input = arguments["input"].as_str().unwrap_or_default();
        let inputs: Vec<String> = d.db.reads_as(&a.job, &a.id, "input").map_err(Fault::db)?;
        if a.input(input).is_some() || inputs.iter().any(|i| i == input) {
            ("upstream", None)
        } else {
            ("", Some(json!({"error": {"code": "not-an-input", "message": format!("{input:?} is not an input this attempt was given")}})))
        }
    };
    if let Some(error) = refusal {
        let text = canon::to_string(&error);
        own_record(d, a, call, name, arguments, from, &text, true).await?;
        let mut answer = json!({"outcome": "settled", "call": call, "error": true});
        if a.is_program() {
            answer["result"] = error;
        }
        return Ok(answer);
    }
    let text = match &asked {
        Some(r) => format!("the attempt ends with a request to the {}", r.to),
        None => format!("the attempt ends, failed with the class {class}"),
    };
    let intent = own_record(d, a, call, name, arguments, from.clone(), &text, false).await?;
    if let Some((j, tool, args)) = looping {
        let lost = json!({"class": class, "source": "task", "evidenceRecords": [intent]});
        let from = from.map(|f| FromResponse { index: j as u64, ..f });
        let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
        return loop_stop(d, a, &next_call(a, &calls), &tool, &args, from, vec![lost]).await;
    }
    // The options a task gives its question, if it gives any (FS-209).
    let options: Vec<String> = arguments["options"].as_array().into_iter().flatten().filter_map(|o| o.as_str().map(str::to_string)).collect();
    // A request: the attempt ends blocked on the question it raises, with no class (4.8).
    if let Some(asked) = asked {
        let raised = crate::requests::question(d, a, &asked, &reason, options).map_err(|e| Fault::internal(&e))?;
        let why = format!("{} asks the {}: {}", a.node, asked.to, raised.question);
        let told = ended(&runner::end(d, a, Ending::requested(why, raised.question, raised.records)).await);
        if let Some(n) = raised.notify {
            crate::questions::spawn_notify(d, &a.job, n);
        }
        return Ok(told);
    }
    let why = if reason.is_empty() { format!("the task ended itself, class {class}") } else { reason };
    // A complaint's question names the input and the node that published it (FS-107).
    // One about an item of a Dataset, or a Model's weights, has no producer in the job: it names
    // the Dataset and its version, or the Model version, and the reason (FS-559).
    let names = (name == COMPLAIN).then(|| {
        let input = arguments["input"].as_str().unwrap_or_default().to_string();
        let given = a.input(&input);
        match given.filter(|i| i.dataset.is_some() || i.model.is_some()) {
            Some(i) => Names {
                input: Some(input.clone()),
                dataset: i.dataset.clone(),
                version: i.dataset.as_ref().and(i.version),
                model: i.model.clone(),
                reason: Some(why.clone()),
                ..Names::of(call, Some(name.into()), None)
            },
            None => Names { producer: given.map(|i| i.from.clone()), input: Some(input), ..Names::of(call, Some(name.into()), None) },
        }
    });
    Ok(ended(&runner::end(d, a, Ending { names, options, ..Ending::fail(class, "task", &why, vec![Ev::Seq(intent)]) }).await))
}

/// The reason of a concern in the response that names the tool call `id`, if one does.
fn concern_on(tool_calls: &[Value], id: &str) -> Option<String> {
    tool_calls.iter().filter(|t| t["function"]["name"] == CONCERN).find_map(|t| {
        let args: Value = serde_json::from_str(t["function"]["arguments"].as_str().unwrap_or("{}")).ok()?;
        (!id.is_empty() && args["call"] == id).then(|| args["reason"].as_str().unwrap_or("no reason given").to_string())
    })
}

/// Decides a call and, if it may be made now, makes it. `arguments` is the model's text where
/// it is not JSON, which is refused.
async fn decide(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    name: &str,
    arguments: Result<Value, (String, String)>,
    from: Option<FromResponse>,
    proposal: Option<String>,
) -> Result<Value, Fault> {
    let bare = name.split('@').next().unwrap_or(name);
    let arguments = match arguments {
        Ok(v) => v,
        Err((reason, text)) => {
            let digest = d.store.put(text.as_bytes()).map_err(Fault::io)?;
            return refuse(d, a, call, bare, &digest, from, reason).await;
        }
    };
    // An argument that names an artifact, for an endpoint Tool or one drome starts, is what the
    // tool receives from here on: its digest and its size (10.4, FS-786). One the attempt may not
    // read is answered to the call, and the tool receives nothing.
    let mut named = Vec::new();
    let arguments = match a.tool(bare).filter(|t| crate::tools::carries_artifacts(&t.spec)) {
        Some(_) => match crate::tools::name_artifacts(d, a, &arguments) {
            Ok((rewritten, found)) => {
                named = found;
                rewritten
            }
            Err(name) => {
                let digest = d.store.put(&canon::to_vec(&arguments)).map_err(Fault::io)?;
                let reason = format!("{}: {name} names no artifact {} may read: an input of its node, or a digest it has read", crate::tools::NOT_READABLE, a.id);
                return refuse(d, a, call, bare, &digest, from, reason).await;
            }
        },
        None => arguments,
    };
    for artifact in &named {
        // Read by the attempt, as any read is: fenced by its labels, and recorded (FS-164, FS-64).
        if let Some(reason) = crate::unit_api::read_fence(d, a, artifact).await? {
            return Ok(ended(&reason));
        }
        crate::unit_api::read_input(d, a, artifact).await?;
    }
    let digest = d.store.put(&canon::to_vec(&arguments)).map_err(Fault::io)?;
    if let Some(tool) = a.tool(bare).cloned() {
        // No call reaches a tool the policy does not place what the attempt has read on
        // (FS-162); and once it has read anything untrusted, every act asks first (FS-165). An
        // artifact the call names counts as an argument does.
        let read = crate::labels::of_attempt(d, a, &named).map_err(|e| Fault::internal(&e))?;
        crate::labels::record(&d.db, &digest, &read).map_err(|e| Fault::internal(&e))?;
        if !crate::labels::placed(&a.policy.spec, &read.level, "tools", &tool.name) {
            return Ok(ended(&crate::labels::refuse(d, a, "tool", &format!("{}@{}", tool.name, tool.version), &read).await));
        }
        if tool_class(&tool.spec) == "acts" && (read.untrusted || needs_approval(d, a, &tool, &arguments)?) {
            return wait_for_approval(d, a, call, &tool, &digest, from, proposal, read.untrusted).await;
        }
        let nth = d.db.calls_to(&a.job, &a.node, &tool.offered()).map_err(Fault::db)? + 1;
        return make(d, a, call, &tool, &arguments, from, nth, proposal).await;
    }
    if let Some(p) = crate::runner::find_pair(&a.proposes, bare) {
        let rec = Proposed { attempt: a.id.clone(), call: call.into(), tool: p.offered(), arguments: digest, from };
        if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
            return Err(Fault::log_refused(d, a, e).await);
        }
        return Ok(json!({"outcome": "proposed", "call": call}));
    }
    // A program naming a server Tool of several calls by its name alone names no one call (FS-886).
    if a.is_program() && crate::server_tools::split_ref(bare).1.is_none() {
        let of: Vec<&str> = a.tools.iter().filter(|t| t.name == bare && t.call.is_some()).filter_map(|t| t.call.as_deref()).collect();
        if of.len() > 1 {
            let reason = format!("{} names the Tool {bare}, which lists the calls {}: a call is named as {bare}.<call>", crate::server_tools::UNKNOWN_CALL, of.join(", "));
            return refuse(d, a, call, bare, &digest, from, reason).await;
        }
    }
    let reason = match crate::server_tools::split_offered(&reference_of(bare)) {
        (tool, Some(c)) if a.tools.iter().any(|t| t.name == tool) => format!("{tool}.{c} is not granted to {}: its Tool is, and not this call", a.node),
        _ => format!("{bare} is not granted to {}", a.node),
    };
    refuse(d, a, call, bare, &digest, from, reason).await
}

/// A name a call gives, as the name a model is offered: `<tool>.<call>` written `<tool>_<call>`.
fn reference_of(name: &str) -> String {
    match crate::server_tools::split_ref(name) {
        (tool, Some(c)) => format!("{}_{c}", tool.split('@').next().unwrap_or(tool)),
        (tool, None) => tool.to_string(),
    }
}

/// The target a call that names `name` closes on: the pair it names, a Tool's name and call
/// divided as a model is offered them (11.1), at the version the job resolves it to.
fn target_named(d: &Drome, a: &Attempt, name: &str) -> Target {
    if let Some(t) = a.tool(name) {
        return Target::tool(t.name.clone(), Some(t.version), t.call.clone());
    }
    let named = reference_of(name);
    let (tool, call) = crate::server_tools::split_offered(&named);
    let version = runner::resolve_for(d, &a.job, "Tool", tool).ok().map(|t| t.version);
    Target::tool(tool, version, call.map(str::to_string))
}

/// A call to a tool not granted: closed `refused`, never made, and the attempt goes on (FS-29
/// to FS-31).
async fn refuse(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    tool: &str,
    digest: &str,
    from: Option<FromResponse>,
    reason: String,
) -> Result<Value, Fault> {
    let rec = Closing {
        target: Some(target_named(d, a, tool)),
        from,
        attempt: Some(a.id.clone()),
        arguments: Some(digest.into()),
        ..Closing::of(call, "refused", reason.clone())
    };
    if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    Ok(json!({"outcome": "refused", "call": call, "reason": reason}))
}

/// Whether an `acts` call must wait for an approval under its node's approval mode (FS-34,
/// FS-39): always under `each`; under `preApproved`, unless the tool is listed, the value of its
/// target argument is a listed target, and fewer than the count of pre-approved calls have been
/// made in the attempt; one that declares no `targets` is bounded by count alone (FS-943). A node
/// that declares no approval mode makes its acts at once, but for an act of a risk class reserved
/// for a person, which waits whatever the node declares (FS-942).
fn needs_approval(d: &Drome, a: &Attempt, tool: &Resolved, arguments: &Value) -> Result<bool, Fault> {
    let approval = &a.decl["approval"];
    match approval["mode"].as_str() {
        None => Ok(crate::questions::reserved_risk(&tool.spec, &a.policy.spec)),
        Some("preApproved") => {
            let listed = approval["tools"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(Value::as_str)
                .any(|r| {
                    // The Tool, for all its calls, or this call (11.1).
                    let (base, call) = crate::server_tools::split_ref(r);
                    parse_ref(base).is_ok_and(|(name, _)| name == tool.name) && call.is_none_or(|c| tool.call.as_deref() == Some(c))
                });

            let target = crate::admission::target_arg(&tool.spec).and_then(|arg| arguments.get(arg)).and_then(|v| match v {
                Value::String(s) => Some(s.clone()),
                Value::Null => None,
                other => Some(other.to_string()),
            });
            // With no targets, the count alone bounds it (FS-943); admission has refused a listed
            // tool that names a targetArg then (FS-944).
            let on_target = match approval.get("targets") {
                None | Some(Value::Null) => true,
                Some(targets) => target.is_some_and(|t| targets.as_array().into_iter().flatten().any(|x| x.as_str() == Some(t.as_str()))),
            };
            let count = approval["count"].as_u64().unwrap_or(0);
            let made = d.db.pre_approved_made(&a.job, &a.id).map_err(Fault::db)?;
            Ok(!(listed && on_target && made < count))
        }
        Some(_) => Ok(true),
    }
}

/// An act that waits for an approval: a question naming the call, its tool and the digest of its
/// arguments, and the attempt ended `blocked`, its unit released (FS-35; ARCHITECTURE.md, "An
/// approval releases the unit"). The call has no intent until it is allowed. With no one to
/// answer, it is denied at once (FS-36).
#[allow(clippy::too_many_arguments)]
async fn wait_for_approval(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    tool: &Resolved,
    digest: &str,
    from: Option<FromResponse>,
    proposal: Option<String>,
    untrusted: bool,
) -> Result<Value, Fault> {
    if a.policy.approvers().is_empty() {
        let reason = "no answerer configured".to_string();
        let rec = Closing {
            target: Some(Target { kind: "tool".into(), name: tool.name.clone(), version: Some(tool.version), call: tool.call.clone() }),
            from,
            attempt: Some(a.id.clone()),
            arguments: Some(digest.into()),
            ..Closing::of(call, "denied", reason.clone())
        };
        return Ok(ended(&runner::end(d, a, Ending::denied(reason, vec![rec.record()], vec![Ev::Before(0)])).await));
    }
    let mode = a.decl["approval"]["mode"].as_str().unwrap_or_default();
    let mut q = Question {
        question: format!("{call}-q"),
        node: a.node.clone(),
        addressed_to: "person".into(),
        raised_by: "approval".into(),
        needed: format!("an approval of call {call} to {}", tool.name),
        why: if untrusted {
            format!("{} acts on the world, and {} has read untrusted content, which cannot authorise an act", tool.name, a.node)
        } else if mode.is_empty() {
            // A node that declares no approval mode asks only of a reserved risk class (FS-942).
            let risk = tool.spec["riskClass"].as_str().unwrap_or_default();
            format!("{} acts on the world in the risk class {risk}, which is reserved for a person", tool.name)
        } else {
            format!("{} acts on the world, and {} makes its acts under the approval mode {mode}", tool.name, a.node)
        },
        options: vec!["allow".into(), "deny".into()],
        waiting: vec![a.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(Names { proposal, ..Names::of(call, Some(tool.offered()), Some(digest.into())) }),
        attempt: Some(a.id.clone()),
        from,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    let reason = format!("call {call} to {} waits for an approval", tool.name);
    Ok(ended(&runner::end(d, a, Ending::blocked(reason, vec![q.record()])).await))
}

/// A concern: the call it names in the response is not made, and the attempt ends `blocked` on a
/// question carrying the concern's reason (FS-43, FS-44). One naming no call never comes here: it
/// is refused (FS-505).
async fn concern(d: &Arc<Drome>, a: &Arc<Attempt>, response: &str, (index, tc): (u64, Value), reason: String) -> Result<Value, Fault> {
    let calls = d.db.calls(&a.job, &a.id).map_err(Fault::db)?;
    let mut from = None;
    let tool = tc["function"]["name"].as_str().unwrap_or_default();
    let tool = tool.split('@').next().unwrap_or(tool).to_string();
    let names = match calls.iter().find(|c| c.from_response.as_deref() == Some(response) && c.from_index == Some(index)) {
        Some(c) => Names::of(&c.call, Some(tool), None),
        None => {
            let text = tc["function"]["arguments"].as_str().unwrap_or("{}");
            let bytes = serde_json::from_str::<Value>(text).map(|v| canon::to_vec(&v)).unwrap_or_else(|_| text.as_bytes().to_vec());
            let digest = d.store.put(&bytes).map_err(Fault::io)?;
            from = Some(FromResponse { response: response.into(), index });
            Names::of(&next_call(a, &calls), Some(tool), Some(digest))
        }
    };
    let what = format!("call {} to {}", names.call, names.tool.as_deref().unwrap_or_default());
    let mut q = Question {
        question: format!("{}-q", names.call),
        node: a.node.clone(),
        addressed_to: "person".into(),
        raised_by: "concern".into(),
        needed: format!("whether {what} should be made"),
        why: reason.clone(),
        options: vec![],
        waiting: vec![a.node.clone()],
        route: vec!["person".into()],
        deadline: None,
        on_expiry: None,
        default: None,
        names: Some(names),
        attempt: Some(a.id.clone()),
        from,
        labels: None,
        text: None,
    };
    crate::questions::finish(d, &a.job, &mut q);
    // drome's own wording names the concern, never its reason, which is written text (OQ-22).
    let why = "a concern".to_string();
    Ok(ended(&runner::end(d, a, Ending::blocked(why, vec![q.record()])).await))
}

/// A call to drome's own `remember` or `read`, between two commits like any other: its intent,
/// then its catalogue entry and settlement. It leaves drome for nothing: a note is kept as the
/// call's result, which every later request of the attempt carries (FS-79); a read answers the
/// artifact's content if the attempt may read it — one of its inputs, or what its requests have
/// carried, a spilled result among them — and otherwise the error `not-readable` (FS-63).
async fn own(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, name: &str, arguments: &Value, from: Option<FromResponse>) -> Result<Value, Fault> {
    let mut spilled = false;
    let (text, is_error) = if name == REMEMBER {
        (arguments["note"].as_str().map(str::to_string).unwrap_or_else(|| canon::to_string(&arguments["note"])), false)
    } else {
        let reference = arguments["reference"].as_str().unwrap_or_default();
        let readable = crate::unit_api::readable(d, a, reference)?;
        // What another project holds is refused as such, and the refusal recorded (FS-304).
        if !readable {
            if let Some(other) = crate::exports::other_project(d, a, reference).map_err(|e| Fault::internal(&e))? {
                let error = crate::exports::other_project_error(a, reference, &other);
                crate::exports::read_refused(d, a, reference, &other).await?;
                own_record(d, a, call, name, arguments, from, &canon::to_string(&error), true).await?;
                return Ok(own_told(a, call, true, error));
            }
        }
        // An artifact erased while the attempt ran ends the attempt (6.5).
        if readable {
            if let Some(e) = crate::erasure::of_artifact(d, reference).map_err(|e| Fault::internal(&e))? {
                return Ok(ended(&crate::unit_api::erased_read(d, a, reference, &e).await));
            }
        }
        // A losing candidate retention dropped answers its record, as a tool error (FS-200).
        let dropped = if readable { crate::retention::dropped(d, reference).map_err(|e| Fault::internal(&e))? } else { None };
        // Its presence is asked of the store; it is read only as far as the read gives it (FS-727).
        match readable.then(|| d.store.size(reference)).transpose().map_err(Fault::io)?.flatten() {
            _ if dropped.is_some() => (canon::to_string(&crate::retention::answer(dropped.as_ref().expect("checked"))), true),
            Some(_) => {
                if let Some(reason) = crate::unit_api::read_fence(d, a, reference).await? {
                    return Ok(ended(&reason));
                }
                crate::unit_api::read_input(d, a, reference).await?;
                let (text, cut) = read_result(d, &a.policy.spec, reference).map_err(Fault::io)?.unwrap_or_default();
                spilled = cut;
                (text, false)
            }
            None => (canon::to_string(&json!({"error": {"code": "not-readable"}})), true),
        }
    };
    own_record(d, a, call, name, arguments, from, &text, is_error).await?;
    let result = serde_json::from_str::<Value>(&text).ok().filter(|_| is_error || spilled).unwrap_or(Value::String(text));
    Ok(own_told(a, call, is_error, result))
}

/// What `drome_read` gives of the stored artifact `reference` under `policy`, and whether it is
/// spilled (FS-728): one larger than the policy's spill limit is its head, its tail, its own
/// digest and its size, read from the two ends of its file, never whole; any other, and every one
/// under a policy with no spill limit, its whole text. None if the store does not hold it. An
/// attempt's read and a judge's are this.
pub(crate) fn read_result(d: &Drome, policy: &Value, reference: &str) -> std::io::Result<Option<(String, bool)>> {
    let Some(size) = d.store.size(reference)? else { return Ok(None) };
    match crate::context::spill(policy) {
        Some(s) if size > s.limit as u64 => Ok(d
            .store
            .ends(reference, s.head, s.tail)?
            .map(|(head, tail, size)| (crate::context::spilled_ends(&head, &tail, size, reference), true))),
        _ => Ok(d.store.get(reference)?.map(|b| (String::from_utf8_lossy(&b).into_owned(), false))),
    }
}

/// What the unit is told of a call to one of drome's own tools that settled: an agent reads the
/// result in its next request, and is told whether it is an error; a program has the result here,
/// and an error's body as `error`, in the shape of drome's other errors, which a result that is no
/// error does not carry.
pub(crate) fn own_told(a: &Attempt, call: &str, is_error: bool, result: Value) -> Value {
    if !a.is_program() {
        return json!({"outcome": "settled", "call": call, "error": is_error});
    }
    let mut answer = json!({"outcome": "settled", "call": call, "result": result});
    if is_error {
        answer["error"] = answer["result"].get("error").cloned().unwrap_or(json!(true));
    }
    answer
}

/// Records a call to one of drome's own tools between its two commits, like any other: its
/// intent, then its catalogue entry and a settlement whose output is `text`. It leaves drome for
/// nothing. Returns the seq of its intent.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn own_record(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    name: &str,
    arguments: &Value,
    from: Option<FromResponse>,
    text: &str,
    is_error: bool,
) -> Result<i64, Fault> {
    let (seq, nth) = own_intent(d, a, call, name, arguments, from).await?;
    own_settle(d, a, call, name, arguments, nth, text, is_error, vec![]).await?;
    Ok(seq)
}

/// The intent of a call to one of drome's own tools, as `own_record` records it. Returns its seq,
/// and which call of the node to that tool it is, for the crash points.
pub(crate) async fn own_intent(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    name: &str,
    arguments: &Value,
    from: Option<FromResponse>,
) -> Result<(i64, u64), Fault> {
    own_intent_as(d, a, call, name, None, arguments, from).await
}

/// `own_intent`, for one of drome's own tools whose call has a class: `acts` for an export (6.2).
pub(crate) async fn own_intent_as(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    name: &str,
    class: Option<&str>,
    arguments: &Value,
    from: Option<FromResponse>,
) -> Result<(i64, u64), Fault> {
    let digest = d.store.put(&canon::to_vec(arguments)).map_err(Fault::io)?;
    crate::labels::stored(d, a, &[&digest]).map_err(|e| Fault::internal(&e))?;
    let nth = d.db.calls_to(&a.job, &a.node, name).map_err(Fault::db)? + 1;
    let at = a.at(name, nth);
    d.seams.at(&at, Point::P1);
    let intent = Intent {
        call: call.into(),
        attempt: a.id.clone(),
        identity: a.identity(),
        target: Target { kind: "tool".into(), name: name.into(), version: None, call: None },
        class: class.map(str::to_string),
        compensation: None,
        secret: None,
        arguments: digest,
        from,
        tokens: None,
        purpose: None,
        summarises: None,
        proposal: None,
        candidates: None,
        cache: None,
        people: None,
    };
    let seq = match d.db.append(&a.job, "", &[intent.record()]) {
        Ok(seqs) => seqs[0],
        Err(e) => return Err(Fault::log_refused(d, a, e).await),
    };
    d.seams.at(&at, Point::P2);
    Ok((seq, nth))
}

/// The settlement of a call to one of drome's own tools, whose output is `text`, with its
/// catalogue entry, and `with` appended before them in the same append: what the call did, such
/// as a node it created (4.4).
#[allow(clippy::too_many_arguments)]
pub(crate) async fn own_settle(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    name: &str,
    arguments: &Value,
    nth: u64,
    text: &str,
    is_error: bool,
    with: Vec<Record>,
) -> Result<(), Fault> {
    own_settle_as(d, a, call, name, arguments, nth, text, is_error, with, None).await
}

/// `own_settle`, its settlement recording why the act was refused, when it was (6.2).
#[allow(clippy::too_many_arguments)]
pub(crate) async fn own_settle_as(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    name: &str,
    arguments: &Value,
    nth: u64,
    text: &str,
    is_error: bool,
    with: Vec<Record>,
    refused: Option<String>,
) -> Result<(), Fault> {
    let at = a.at(name, nth);
    d.seams.at(&at, Point::P3);
    let output = canon::to_vec(&json!({"content": [{"type": "text", "text": text}], "isError": is_error}));
    let output = d.store.put(&output).map_err(Fault::io)?;
    // What drome's own tool answers — a note, what was read — carries what the attempt read.
    crate::labels::stored(d, a, &[&output]).map_err(|e| Fault::internal(&e))?;
    let lines = [json!({"call": call, "tool": name, "arguments": arguments}), json!({"output": output, "isError": is_error})];
    let host = crate::projects::detail_host_of_job(d, &a.job);
    let (reference, detail) = d.details.write(&host, &a.job, call, &lines).map_err(Fault::io)?;
    let mut recs = with;
    recs.extend([
        Catalogue { call: call.into(), reference, digest: detail, host, labels: json!({}) }.record(),
        Settlement { refused, ..Settlement::of(call, output) }.record(),
    ]);
    if let Err(e) = d.db.append(&a.job, "", &recs) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    d.seams.at(&at, Point::P4);
    Ok(())
}

/// What the intent of a call to an `acts` tool names as its compensation: the compensating tool
/// at an exact version, or `none` (FS-42).
pub(crate) fn compensation(d: &Drome, job: &str, tool: &Resolved) -> Value {
    // drome's ssh Tool undoes an act with its compensation command, over the same Tool (1.14, FS-653).
    if let Some(command) = tool.spec["compensation"]["command"].as_str().filter(|_| crate::definitions::is_ssh(&tool.spec)) {
        return json!({"tool": tool.name, "version": tool.version, "command": command});
    }
    let Some(r) = tool.spec["compensation"]["tool"].as_str() else { return json!("none") };
    // One call: of a server Tool, the one named or the one it lists (11.1, FS-887).
    // The call is named where the compensation names one; a Tool named alone is its one call.
    match runner::resolve_pairs_for(d, job, r).ok().and_then(|p| p.into_iter().next()) {
        Some(found) => match (&found.call, crate::server_tools::split_ref(r).1) {
            (Some(c), Some(_)) => json!({"tool": found.name, "version": found.version, "call": c}),
            _ => json!({"tool": found.name, "version": found.version}),
        },
        None => {
            let (t, _) = crate::server_tools::split_ref(r);
            json!({"tool": parse_ref(t).map(|(n, _)| n).unwrap_or_else(|_| t.to_string()), "version": null})
        }
    }
}

/// The secret a tool's manifest names as its credential: its name and version for the record,
/// its value for the call alone (FS-58, FS-60). A project that has no secret of that name has the
/// call refused, `no-credential`.
pub(crate) fn credential(d: &Drome, job: &str, tool: &Resolved) -> Result<Option<(Secret, String)>, Fault> {
    credential_in(d, &runner::project_of(d, job), tool)?.map_err(|why| Fault::internal(&why))
}

/// The credential of a call made for `project`: the secret the tool names, looked for in that
/// project alone, so that a secret of another project is never attached whatever a manifest asks
/// (FS-302). Its absence is the refusal's reason, `no-credential` naming the project.
pub(crate) fn credential_in(d: &Drome, project: &str, tool: &Resolved) -> Result<Result<Option<(Secret, String)>, String>, Fault> {
    let Some(r) = tool.spec["credential"].as_str() else { return Ok(Ok(None)) };
    let (name, version) = parse_ref(r).map_err(|e| Fault::internal(&e))?;
    let Some((version, manifest)) = d.db.resolve_in(project, "Secret", &name, version).map_err(Fault::db)? else {
        return Ok(Err(format!(
            "no-credential: the project {project} holds no secret {r}, which {} names as its credential: the call is not made",
            tool.name
        )));
    };
    let value = manifest["spec"]["value"].as_str().unwrap_or_default().to_string();
    Ok(Ok(Some((Secret { name, version }, value))))
}

/// Makes one tool call between its two commits, as the `nth` call of the attempt's node to
/// that tool, and returns what the unit is told: its outcome and, for a program, its result. A
/// call that carries out a proposal names it in its intent (FS-148).
#[allow(clippy::too_many_arguments)]
pub async fn make(
    d: &Arc<Drome>,
    a: &Arc<Attempt>,
    call: &str,
    tool: &Resolved,
    arguments: &Value,
    from: Option<FromResponse>,
    nth: u64,
    proposal: Option<String>,
) -> Result<Value, Fault> {
    // A Tool from outside whose approval the owner withdrew is called no more (5.30, FS-855).
    if let Some(stop) = crate::held::stop_if_withdrawn(d, a, "Tool", &tool.name, tool.version, &tool.spec).await? {
        return Ok(stop);
    }
    let class = tool_class(&tool.spec);
    let input = canon::to_vec(arguments);
    let digest = d.store.put(&input).map_err(Fault::io)?;
    let (secret, no_credential) = match credential_in(d, &runner::project_of(d, &a.job), tool)? {
        Ok(secret) => (secret, None),
        Err(why) => (None, Some(why)),
    };
    let at = a.at(&tool.name, nth);

    d.seams.at(&at, Point::P1);
    let intent = Intent {
        call: call.into(),
        attempt: a.id.clone(),
        identity: a.identity(),
        target: Target { kind: "tool".into(), name: tool.name.clone(), version: Some(tool.version), call: tool.call.clone() },
        class: Some(class.clone()),
        compensation: (class == "acts").then(|| compensation(d, &a.job, tool)),
        secret: secret.as_ref().map(|(s, _)| s.clone()),
        arguments: digest,
        from,
        tokens: None,
        purpose: None,
        summarises: None,
        proposal,
        candidates: None,
        cache: None,
        people: None,
    };
    // No act without its intent recorded (FS-13): an append that fails ends here.
    if let Err(e) = d.db.append(&a.job, "", &[intent.record()]) {
        return Err(Fault::log_refused(d, a, e).await);
    }
    d.seams.at(&at, Point::P2);
    // A tool whose credential the attempt's project does not hold receives nothing: the call is
    // closed refused, naming the project (FS-302).
    if let Some(why) = no_credential {
        if let Err(e) = d.db.append(&a.job, "", &[Closing::of(call, "refused", why.clone()).record()]) {
            return Err(Fault::log_refused(d, a, e).await);
        }
        return Ok(json!({"outcome": "refused", "call": call, "reason": why}));
    }

    let key = (tool.spec["idempotencyKey"] == "supported").then_some(call);
    let made = if class == "sandbox" {
        crate::sandbox::exec(d, a, tool, call, &input).await.map_err(crate::mcp::Failure::plain)
    } else if crate::definitions::is_ssh(&tool.spec) {
        call_mcp(d, tool, arguments, key, secret.as_ref().map(|(_, v)| v.as_str())).await
    } else {
        // An endpoint Tool, or one drome starts: its run may be kept as a task, and its call
        // may name artifacts (10.2 to 10.4).
        crate::tools::call(d, a, tool_ask(tool, call, arguments, key, secret.as_ref().map(|(_, v)| v.as_str()), None)).await
    };
    settle(d, a, call, tool, made, nth).await
}

/// What `tools::call` is asked for a call of `tool`: the artifacts are those its arguments name.
fn tool_ask(tool: &Resolved, call: &str, arguments: &Value, key: Option<&str>, secret: Option<&str>, resume: Option<Task>) -> crate::tools::Ask {
    let mut named = Vec::new();
    if crate::tools::carries_artifacts(&tool.spec) {
        crate::tools::artifacts_in(arguments, &mut named);
    }
    crate::tools::Ask {
        tool: tool.clone(),
        call: call.to_string(),
        arguments: arguments.clone(),
        artifacts: named.into_iter().map(|(hex, _)| hex).collect(),
        key: key.map(str::to_string),
        secret: secret.map(str::to_string),
        resume,
    }
}

/// A call made before drome last stopped, whose tool keeps its run as a task: asked about
/// again, to its end, and settled as the call's result, with no second `tools/call` (FS-772).
async fn go_on(d: &Arc<Drome>, a: &Arc<Attempt>, c: &CallRow, tool: &Resolved, task: Task) -> Result<Value, Fault> {
    let arguments: Value = d.store.get(&c.arguments).map_err(Fault::io)?.and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or(json!({}));
    let secret = credential_in(d, &runner::project_of(d, &a.job), tool)?.ok().flatten();
    let nth = d.db.calls_to(&a.job, &a.node, &tool.offered()).map_err(Fault::db)?;
    d.log(format!("{}: asking again about the task {} of {}, kept since before drome started", c.call, task.task_id, tool.name));

    let ask = tool_ask(tool, &c.call, &arguments, None, secret.as_ref().map(|(_, v)| v.as_str()), Some(task));
    let made = crate::tools::call(d, a, ask).await;
    settle(d, a, &c.call, tool, made, nth).await
}

/// Settles a call that was made, or that failed on its way, and returns what the unit is told.
async fn settle(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, tool: &Resolved, made: Result<crate::mcp::Exchange, crate::mcp::Failure>, nth: u64) -> Result<Value, Fault> {
    let class = tool_class(&tool.spec);
    let at = a.at(&tool.name, nth);
    // What a started Tool's call left in `/state` (FS-839).
    let state_bytes = crate::tool_units::take_state_bytes(&a.job, call);
    // A timeout, a rate limit or a dropped connection is a structural fact: the call settles as
    // an error, and the attempt fails `transient` (FS-92). A failure that says how the attempt
    // ends — a task that failed, a server that ended, a limit, an artifact not carried — ends
    // it so (10.1 to 10.4).
    let mut fact = None;
    let mut ends = None;
    let exchange = match made {
        Ok(x) => x,
        // Its attempt ended while the call was out: nothing is settled, and nothing asked.
        Err(_) if a.is_ended() => return Ok(ended("the attempt has ended")),
        Err(e) if class == "acts" && !e.unsent => return Ok(ended(&unknown_act(d, a, call, &tool.name, &e.message).await)),
        Err(e) => {
            ends = e.ends;
            fact = e.fact;
            crate::mcp::Exchange {
                output: canon::to_vec(&json!({"content": [{"type": "text", "text": format!("the tool could not be reached: {}", e.message)}], "isError": true})),
                lines: vec![json!({"error": e.message})],
                is_error: true,
            }
        }
    };
    d.seams.at(&at, Point::P3);

    let output = d.store.put(&exchange.output).map_err(Fault::io)?;
    // A tool's result carries its declared source's labels (FS-157).
    let result_labels = crate::labels::tool_result(&a.job, &a.policy.spec, &tool.spec);
    crate::labels::record(&d.db, &output, &result_labels).map_err(|e| Fault::internal(&e))?;
    let host = crate::projects::detail_host_of_job(d, &a.job);
    let (reference, detail) = d.details.write(&host, &a.job, call, &exchange.lines).map_err(Fault::io)?;
    let recs = [
        Catalogue { call: call.into(), reference, digest: detail, host, labels: json!({}) }.record(),
        Settlement { state_bytes, ..Settlement::of(call, output) }.record(),
    ];
    // An attempt whose unit stopped while the call was out has had it closed: nothing settles.
    let seqs = match d.db.settle_if_open(&a.job, call, &recs) {
        Ok(Some(seqs)) => seqs,
        Ok(None) => {
            d.log(format!("{call}: its result came after its attempt {} ended; it is not recorded", a.id));
            return Ok(ended("the attempt has ended"));
        }
        Err(e) => return Err(Fault::log_refused(d, a, e).await),
    };
    d.seams.at(&at, Point::P4);
    if let Some((class, reason)) = ends {
        return Ok(ended(&runner::end(d, a, Ending::fail(class, "structural", &reason, vec![Ev::Seq(seqs[1])])).await));
    }
    if let Some(fact) = fact {
        let reason = format!("the tool {} {fact}", tool.name);
        return Ok(ended(&runner::end(d, a, Ending::fail("transient", "structural", &reason, vec![Ev::Seq(seqs[1])])).await));
    }
    let mut answer = json!({"outcome": "settled", "call": call, "error": exchange.is_error});
    if a.is_program() {
        // Inline, or past the policy's spill limit, its head, its tail and a reference the
        // program may read (FS-72, FS-63).
        let row = d.db.call(&a.job, call).map_err(Fault::db)?.ok_or_else(|| Fault::internal("a settled call has no row"))?;
        let text = crate::gateway::result_text(d, &row)?;
        answer["result"] = match crate::context::spill(&a.policy.spec) {
            Some(s) if text.len() > s.limit => {
                let reference = d.store.put(text.as_bytes()).map_err(Fault::io)?;
                crate::labels::record(&d.db, &reference, &result_labels).map_err(|e| Fault::internal(&e))?;
                let read = Read::of(&a.id, &reference, "call-output");
                if let Err(e) = d.db.append(&a.job, "", &[read.record()]) {
                    return Err(Fault::log_refused(d, a, e).await);
                }
                // Beside `spilled`, the result's `isError` and the `drome/` keys of its `_meta`:
                // its class and its complaint still arrive (FS-793).
                let mut told: Value = serde_json::from_str(&crate::context::spilled(&text, &reference, s)).unwrap_or(Value::Null);
                let whole: Value = serde_json::from_slice(&exchange.output).unwrap_or(Value::Null);
                told["isError"] = json!(exchange.is_error);
                told["_meta"] = Value::Object(whole["_meta"].as_object().into_iter().flatten().filter(|(k, _)| k.starts_with("drome/")).map(|(k, v)| (k.clone(), v.clone())).collect());
                // And its `structuredContent`, whole: the limit measures the result's text, so
                // the object was never what was spilled, and `drome-call --output` finds the
                // artifact it names there (FS-792).
                if let Some(structured) = whole.get("structuredContent") {
                    told["structuredContent"] = structured.clone();
                }
                told
            }
            _ => serde_json::from_slice(&exchange.output)
                .unwrap_or_else(|_| Value::String(String::from_utf8_lossy(&exchange.output).into_owned())),
        };
    }
    Ok(answer)
}

/// One call of an MCP Tool: to its endpoint, or, for drome's ssh Tool, to drome's own ssh server,
/// with the version's hosts and timeout in `_meta` and the key, base64, as its credential (1.14).
pub(crate) async fn call_mcp(d: &Drome, tool: &Resolved, arguments: &Value, key: Option<&str>, secret: Option<&str>) -> Result<crate::mcp::Exchange, crate::mcp::Failure> {
    if crate::definitions::is_ssh(&tool.spec) {
        let endpoint = crate::ssh::endpoint().await.map_err(crate::mcp::Failure::plain)?;
        let credential = secret.map(crate::ssh::travelling);
        let meta = crate::ssh::meta(&tool.spec);
        return crate::mcp::call_with(&d.http, &endpoint, "ssh", arguments, key, credential.as_deref(), crate::ssh::wait(&tool.spec), Some(&meta)).await;
    }
    let endpoint = tool.spec["endpoint"].as_str().unwrap_or_default();
    let wait = crate::gateway::timeout_of(&tool.spec);
    crate::mcp::call(&d.http, endpoint, tool.served_name(), arguments, key, secret, wait).await

}

/// An act whose request failed on the way: it may have reached the tool, so its outcome is
/// unknown, as after a stop at P3 (FS-6, FS-7, FS-342).
async fn unknown_act(d: &Arc<Drome>, a: &Arc<Attempt>, call: &str, tool: &str, error: &str) -> String {
    let mut q = runner::person_question(
        &a.job,
        0,
        &a.node,
        "unknown",
        format!("whether call {call} to {tool} acted"),
        format!("the request to {tool} failed after it was sent, so whether it acted is not known: {error}"),
        Names::of(call, Some(tool.into()), None),
    );
    q.question = format!("{call}-q");
    q.attempt = Some(a.id.clone());
    crate::questions::finish(d, &a.job, &mut q);
    let before = vec![Closing::of(call, "unknown", format!("the act's request failed: {error}")).record(), q.record()];
    let ending = Ending {
        outcome: "unknown",
        class: None,
        node_state: Some("unknown"),
        node_outcome: Some("unknown"),
        before,
        ..Ending::fail("", "", "the outcome of an act is unknown", vec![])
    };
    runner::end(d, a, ending).await
}
