// SPDX-License-Identifier: Apache-2.0

//! drome's API, as far as areas 1.1 to 4.1 need it (ARCHITECTURE.md, "drome's API, from area
//! 1.1" and the sections after it, to "from area 4.1"):
//! HTTP/1.1 with JSON bodies under `/v0/`, on a Unix socket whose group is the only control on
//! who may call (FS-379). An error is a status and `{"error": <code>, "reasons": [...]}`, with
//! every reason (FS-245).
use std::sync::Arc;

use axum::Router;
use axum::body::Bytes;
use axum::extract::connect_info::{ConnectInfo, Connected};
use axum::extract::{Json, Path, Query, State};
use axum::http::{StatusCode, header};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use serde_json::{Value, json};

use crate::Drome;
use crate::admission::{self, AREAS_BUILT, Answer};
use crate::records::{Abandoned, Cancelled, Failed, Kind, NodeState, Publication, Resumed, Suspended};
use crate::approval::Came;

/// Who called: the peer's user, from the socket's credentials.
#[derive(Clone, Debug)]
pub struct Peer {
    pub uid: Option<u32>,
}

impl Connected<axum::serve::IncomingStream<'_, tokio::net::UnixListener>> for Peer {
    fn connect_info(stream: axum::serve::IncomingStream<'_, tokio::net::UnixListener>) -> Self {
        Peer { uid: stream.io().peer_cred().ok().map(|c| c.uid()) }
    }
}

/// A user's name, or its uid if it has none.
pub fn user_name(uid: u32) -> String {
    let mut buf = vec![0 as libc::c_char; 4096];
    let mut pwd: libc::passwd = unsafe { std::mem::zeroed() };
    let mut out: *mut libc::passwd = std::ptr::null_mut();
    let rc = unsafe { libc::getpwuid_r(uid, &mut pwd, buf.as_mut_ptr(), buf.len(), &mut out) };
    if rc == 0 && !out.is_null() {
        let name = unsafe { std::ffi::CStr::from_ptr(pwd.pw_name) };
        return name.to_string_lossy().into_owned();
    }
    uid.to_string()
}

pub struct ApiError {
    pub(crate) status: StatusCode,
    pub(crate) error: &'static str,
    pub(crate) reasons: Vec<String>,
    /// Fields the error's body carries beside `error` and `reasons`.
    pub(crate) extra: serde_json::Map<String, Value>,
}

impl ApiError {
    pub(crate) fn new(status: StatusCode, error: &'static str, reason: impl Into<String>) -> ApiError {
        ApiError { status, error, reasons: vec![reason.into()], extra: Default::default() }
    }
    pub(crate) fn with(mut self, field: &str, value: impl Into<Value>) -> ApiError {
        self.extra.insert(field.into(), value.into());
        self
    }
    pub(crate) fn not_found(reason: impl Into<String>) -> ApiError {
        ApiError::new(StatusCode::NOT_FOUND, "not-found", reason)
    }
    pub(crate) fn internal(reason: impl std::fmt::Display) -> ApiError {
        ApiError::new(StatusCode::INTERNAL_SERVER_ERROR, "internal", reason.to_string())
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let mut body = self.extra;
        body.insert("error".into(), json!(self.error));
        body.insert("reasons".into(), json!(self.reasons));
        (self.status, Json(Value::Object(body))).into_response()
    }
}

type Result<T> = std::result::Result<T, ApiError>;

pub fn router(d: Arc<Drome>) -> Router {
    let r = Router::new()
        .route("/v0/build", get(build))
        .route("/v0/hosts", get(hosts))
        .route("/v0/gpu-probes", get(gpu_probes))
        .route("/v0/gpu-probes/{probe}", axum::routing::delete(clear_gpu_probe))
        .route("/v0/apply", post(apply))
        .route("/v0/install", post(crate::install::install))
        .route("/v0/calls", get(crate::direct::list))
        .route("/v0/calls/{id}", get(crate::direct::read).delete(crate::direct::cancel))
        .route("/v0/call", post(crate::direct::make))
        .route("/v0/objects", get(objects))
        .route("/v0/objects/{kind}/{name}", get(object).delete(crate::held::delete))
        .route("/v0/objects/{kind}/{name}/move", post(crate::held::move_object))
        .route("/v0/views", get(crate::held::views))
        .route("/v0/objects/{kind}/{project}/{name}", get(object_in))
        .route("/v0/policies/{name}", get(policy_record))
        .route("/v0/roles/{name}", get(role_record))
        .route("/v0/templates/{name}", get(template_record))
        .route("/v0/conversations/{name}", get(conversation_record))
        .route("/v0/conversations/{name}/messages", get(conversation_messages).post(conversation_post))
        .route("/v0/conversations/{name}/join", post(conversation_join))
        .route("/v0/conversations/{name}/leave", post(conversation_leave))
        .route("/v0/requests", get(requests))
        .route("/v0/projects", get(projects))
        .route("/v0/projects/{name}", get(project))
        .route("/v0/projects/{name}/detail-hosts", get(detail_hosts))
        .route("/v0/projects/{name}/imports", get(imports))
        .route("/v0/projects/{name}/imports/{import}", get(import_record))
        .route("/v0/outside-approvals", get(outside_approvals).post(approve_outside))
        .route("/v0/outside-approvals/withdraw", post(crate::held::withdraw_outside))
        .route("/v0/skills", get(skills))
        .route("/v0/skills/{name}/{*path}", get(skill_file))
        .route("/v0/endpoint-models", post(endpoint_models))
        .route("/v0/secrets", post(set_secret))
        .route("/v0/schedules/{name}", get(crate::schedule::read))
        .route("/v0/schedules/{name}/fire", post(crate::schedule::fire))
        .route("/v0/schedules/{name}/approve", post(crate::schedule::approve))
        .route("/v0/schedules/{name}/withdraw", post(crate::held::withdraw_schedule))
        .route("/v0/schedules/{name}/suspend", post(crate::schedule::suspend))
        .route("/v0/schedules/{name}/resume", post(crate::schedule::resume))
        .route("/v0/schedules/{name}/cancel", post(crate::schedule::cancel))
        .route("/v0/approvals", get(approvals))
        .route("/v0/jobs/{job}", get(job))
        .route("/v0/jobs/{job}/cancel", post(cancel))
        .route("/v0/jobs/{job}/suspend", post(suspend))
        .route("/v0/jobs/{job}/resume", post(resume))
        .route("/v0/jobs/{job}/result", get(result))
        .route("/v0/jobs/{job}/log", get(log))
        .route("/v0/jobs/{job}/report", get(report))
        .route("/v0/jobs/{job}/status", get(status))
        .route("/v0/jobs/{job}/calls/{call}/detail", get(detail))
        .route("/v0/jobs/{job}/calls/{call}/request", get(rebuild))
        .route("/v0/jobs/{job}/questions/{question}", get(question))
        .route("/v0/jobs/{job}/questions/{question}/response", post(response))
        .route("/v0/jobs/{job}/questions/{question}/pass", post(pass))
        .route("/v0/jobs/{job}/nodes/{node}/rederive", post(rederive))
        .route("/v0/jobs/{job}/nodes/{node}/cancel", post(cancel_node))
        .route("/v0/jobs/{job}/units", get(units))
        .route("/v0/units/{unit}/kill", post(kill_unit))
        .route("/v0/runners", post(start_runners))
        .route("/v0/runners/release", post(release_runners))
        .route("/v0/datasets/{dataset}", get(dataset).delete(no_dataset_delete))
        .route("/v0/datasets/{dataset}/items", post(import))
        .route("/v0/datasets/{dataset}/import", post(crate::datasets::import))
        .route("/v0/datasets/{dataset}/items/{n}", get(dataset_item))
        .route("/v0/datasets/{dataset}/versions/{v}", get(dataset_version))
        .route("/v0/artifacts/{digest}/labels", get(labels))
        .route("/v0/artifacts/{digest}/lineage", get(lineage))
        .route("/v0/artifacts/{digest}/receipt", get(receipt))
        .route("/v0/artifacts/{digest}", get(artifact))
        .route("/v0/erasures", get(erasures).post(erase))
        .route("/v0/erasures/{id}", get(erasure))
        .route("/v0/releases", get(releases))
        .route("/v0/registrations", get(registrations));
    seam_routes(r)
        .fallback(|| async { ApiError::not_found("no such operation") })
        .layer(axum::middleware::from_fn_with_state(d.clone(), deleted_projects_reader))
        .layer(axum::middleware::from_fn(read_whole_body))
        .with_state(d)
}

/// What a deleted Project left is the owner's alone to read (FS-982): its jobs, with their logs,
/// results and reports, the artifacts only its jobs hold, and its own record with its spend and
/// its Imports. A deleted Project has no members, so anyone else is refused `other-project`,
/// whatever the route under `/v0/jobs/<job>`, `/v0/artifacts/<digest>` or `/v0/projects/<name>`.
/// One layer, so that no route to a job has to remember.
async fn deleted_projects_reader(State(d): State<Arc<Drome>>, request: axum::extract::Request, next: axum::middleware::Next) -> Response {
    let user = request.extensions().get::<ConnectInfo<Peer>>().and_then(|c| c.0.uid).map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(&d, &user) {
        let mut parts = request.uri().path().trim_start_matches('/').split('/');
        if let (Some("v0"), Some(what), Some(id)) = (parts.next(), parts.next(), parts.next()) {
            let left = match what {
                "jobs" => deleted_project_of(&d, &[id.to_string()]),
                // Its record, its spend, its Imports and where its detail logs are.
                "projects" => crate::projects::deleted_at(&d.db, id).map(|at| at.map(|_| id.to_string())),
                "artifacts" => d.db.jobs_holding(id).map_err(|e| e.to_string()).and_then(|jobs| deleted_project_of(&d, &jobs)),
                _ => Ok(None),
            };
            match left {
                Ok(None) => {}
                Ok(Some(project)) => {
                    let what = match what {
                        "jobs" => format!("the job {id} is of the project {project}"),
                        "artifacts" => format!("the artifact {id} is of the project {project}"),
                        _ => format!("{user} is no member of the project {project}"),
                    };
                    return ApiError::new(
                        StatusCode::FORBIDDEN,
                        "other-project",
                        format!("other-project: {what}, which was deleted: what it left is the owner's to read, and {user} is not the owner"),
                    )
                    .into_response();
                }
                Err(e) => return ApiError::internal(e).into_response(),
            }
        }
    }
    next.run(request).await
}

/// The deleted Project these jobs are of, if there is a job among them and each is a deleted
/// Project's.
fn deleted_project_of(d: &Drome, jobs: &[String]) -> std::result::Result<Option<String>, String> {
    let mut found = None;
    for job in jobs {
        let Some(project) = d.db.job_project(job).map_err(|e| e.to_string())? else { return Ok(None) };
        if crate::projects::deleted_at(&d.db, &project)?.is_none() {
            return Ok(None);
        }
        found = Some(project);
    }
    Ok(found)
}

/// Every request's body is read to its end before its answer is sent, refusals included: a Unix
/// socket closed with a body unread is reset, and a client still writing it then sees a broken
/// pipe instead of the answer (BS-300, run 877: a schedule's suspend, resume and fire answered
/// without reading the body sent). One layer for every route, the fallback and a wrong method
/// included, so that no handler has to remember: a handler reads what it wants of the body as it
/// streams in, and whatever it left is read, and dropped, before its response goes out.
pub(crate) async fn read_whole_body(request: axum::extract::Request, next: axum::middleware::Next) -> Response {
    use futures_util::StreamExt;
    let (parts, body) = request.into_parts();
    let rest = Arc::new(std::sync::Mutex::new(Some(body.into_data_stream())));
    let lent = {
        let rest = rest.clone();
        futures_util::stream::poll_fn(move |cx| match rest.lock().unwrap().as_mut() {
            Some(s) => s.poll_next_unpin(cx),
            None => std::task::Poll::Ready(None),
        })
    };
    let response = next.run(axum::extract::Request::from_parts(parts, axum::body::Body::from_stream(lent))).await;
    let left = rest.lock().unwrap().take();
    if let Some(mut left) = left {
        // A body that ends in an error was cut off by its client: there is nothing more to read.
        while let Some(Ok(_)) = left.next().await {}
    }
    response
}

async fn build(State(d): State<Arc<Drome>>) -> Json<Value> {
    Json(json!({
        "version": env!("CARGO_PKG_VERSION"),
        "testSeams": crate::seams::BUILT,
        "areas": AREAS_BUILT,
        // The version of the agora binary drome starts (10.10, FS-823).
        "agora": d.agora.as_ref().map(|a| a.version.clone()),
    }))
}

/// `GET /v0/hosts`: the hosts drome runs units on — one in v0, named by `--host-name` — with what
/// each offers and what is free of it now (7.3). It names what a host offers, not what runs there.
async fn hosts(State(d): State<Arc<Drome>>) -> Result<Json<Value>> {
    let mut held = d.db.held_resources().map_err(ApiError::internal)?;
    held.extend(d.ledger.lock().unwrap().values().cloned());
    // Its memory as it is now: what an attempt could start with, and what is in use outside
    // drome's units (7.11, FS-730).
    let now = crate::claims::read_memory(&d);
    Ok(Json(json!({"hosts": [d.inventory.to_json_now(&d.host, &held, now.as_ref())]})))
}

/// `GET /v0/gpu-probes`: every probe's result, newest first (7.6, FS-588); the owner and members
/// read it.
async fn gpu_probes(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(&d, &user) && crate::projects::projects_of(&d.db, &user).map_err(ApiError::internal)?.is_empty() {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "refused", format!("not-a-member: {user} is neither the owner nor a member of a project")));
    }
    Ok(Json(json!({"probes": d.db.gpu_probes().map_err(ApiError::internal)?})))
}

/// `DELETE /v0/gpu-probes/<probe>`: the owner's alone (FS-589), anyone else refused with nothing
/// changed. The pair's next use probes it again.
async fn clear_gpu_probe(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(probe): Path<String>) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(&d, &user) {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "refused", format!("not-the-owner: {user} is not the owner, who alone clears a probe's result (FS-589)"))
            .with("reason", "not-the-owner"));
    }
    if !d.db.delete_gpu_probe(&probe).map_err(ApiError::internal)? {
        return Err(ApiError::new(StatusCode::NOT_FOUND, "not-found", format!("no probe result {probe}")));
    }
    d.log(format!("the probe result {probe} was cleared by {user}"));
    Ok(Json(json!({"cleared": probe})))
}

async fn apply(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, body: Bytes) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    // A dry run says what applying would do and does none of it (5.5): the request is then
    // `{"manifests": [...], "dry_run": true}`; any other body is the manifests, as before.
    let (manifests, dry_run) = match serde_json::from_slice::<Value>(&body) {
        Ok(Value::Object(o)) if o.contains_key("manifests") && !o.contains_key("kind") => {
            let list = match o["manifests"].clone() {
                Value::Array(list) => list,
                Value::String(text) => admission::parse_manifests(text.as_bytes()).map_err(|e| ApiError::new(StatusCode::BAD_REQUEST, "malformed", e))?,
                one => vec![one],
            };
            (list, o.get("dry_run").and_then(Value::as_bool).unwrap_or(false))
        }
        _ => (admission::parse_manifests(&body).map_err(|e| ApiError::new(StatusCode::BAD_REQUEST, "malformed", e))?, false),
    };
    // The images GPU nodes run, resolved now for admission's pairs (7.6, FS-587).
    crate::gpu_probes::resolve_images(&d, &manifests).await;
    let mut answers = Vec::new();
    let mut started = Vec::new();
    for m in &manifests {
        // A new Model version's window is read from its server first (1.12, FS-610).
        // And a new Tool version's definition, from its server when it declares none (1.13, FS-641).
        let definition = crate::definitions::at_apply(&d, m, &user, dry_run).await;
        let a = match (model_window(&d, m, &user).await, definition) {
            (Some(window), _) => apply_made(&d, m, &user, dry_run, None, None, Some(&window), None),
            (None, Some(definition)) => {
                let a = apply_tool(&d, m, &user, dry_run, definition);
                // A kept server started for the apply is kept once its version is recorded, and
                // stopped otherwise (11.4).
                if m["kind"] == "Tool" && crate::kept::is_kept(&m["spec"]) && !dry_run {
                    crate::kept::settle_apply(&d, &user, m, a.as_ref().ok()).await;
                }
                a
            }
            // A Conversation is created at its agora, or joined there, before its version is
            // recorded (10.10, FS-824).
            (None, None) if m["kind"] == "Conversation" => apply_conversation(&d, m, &user, dry_run).await,
            (None, None) => apply_one(&d, m, &user, dry_run),
        }
        .map_err(ApiError::internal)?;
        if let (Some(job), "admitted") = (&a.job, a.outcome) {
            started.push(job.clone());
        }
        answers.push(a.to_json());
    }
    for job in started {
        start_job(&d, &job);
    }
    Ok(Json(json!({"objects": answers})))
}

/// Starts the nodes of a job just admitted.
pub fn start_job(d: &Arc<Drome>, job: &str) {
    let (d, job) = (d.clone(), job.to_string());
    tokio::spawn(async move {
        // A node that declares inputs waits until they are published (FS-134).
        for n in d.db.nodes(&job).unwrap_or_default() {
            crate::runner::start_node(&d, &job, &n.name, Default::default()).await;
        }
    });
}

/// A Tool's apply with the definition decided for it (1.13): refused with its reason when it could
/// not be read or is not an object's schema (FS-642, FS-643), once every other rule has passed;
/// else applied with it in its spec.
pub(crate) fn apply_tool(d: &Arc<Drome>, m: &Value, user: &str, dry_run: bool, definition: std::result::Result<Value, String>) -> std::result::Result<Answer, String> {
    match definition {
        Err(reason) => {
            let checked = apply_one(d, m, user, true)?;
            if checked.outcome == "refused" {
                return Ok(checked);
            }
            Ok(Answer { outcome: "refused", reasons: vec![reason], ..checked })
        }
        Ok(def) => apply_made(d, m, user, dry_run, None, None, None, Some(&def)),
    }
}

/// A Conversation's apply (10.10): once every other rule has passed, the conversation is created
/// at the agora that holds it, or joined where it exists; an agora that cannot be reached
/// refuses it `agora-not-reached`, naming the endpoint and the failure, and nothing is
/// recorded (FS-824). A dry run reaches no agora.
async fn apply_conversation(d: &Arc<Drome>, m: &Value, user: &str, dry_run: bool) -> std::result::Result<Answer, String> {
    let checked = apply_one(d, m, user, true)?;
    if dry_run || checked.outcome == "refused" {
        return Ok(checked);
    }
    let Ok(Ok(project)) = crate::projects::declare_into(d, user, "Conversation", m) else { return apply_one(d, m, user, false) };
    match crate::conversations::reach(d, &project, m).await {
        Ok(()) => apply_one(d, m, user, false),
        Err(reason) => Ok(Answer { outcome: "refused", reasons: vec![reason], ..checked }),
    }
}

pub(crate) fn apply_one(d: &Arc<Drome>, m: &Value, user: &str, dry_run: bool) -> std::result::Result<Answer, String> {
    apply_one_with(d, m, user, dry_run, None)
}

/// The window of a Model version the apply would record, read from its server (1.12, FS-610 to
/// FS-617): None for anything else, and for a manifest the apply refuses before any read — one
/// the schema or its project refuses, and a version already held, whose re-application reads
/// nothing (FS-618).
async fn model_window(d: &Arc<Drome>, m: &Value, user: &str) -> Option<crate::windows::Decided> {
    if m["kind"] != "Model" || !m["spec"].is_object() || !d.admission.schema_reasons(m).is_empty() {
        return None;
    }
    let Ok(Ok(project)) = crate::projects::declare_into(d, user, "Model", m) else { return None };
    let name = m["metadata"]["name"].as_str()?;
    let version = m["metadata"]["version"].as_u64();
    if let Some(v) = version {
        if d.db.resolve_in(&project, "Model", name, Some(v)).ok()?.is_some() {
            return None;
        }
    }
    Some(crate::windows::read(d, name, version, &m["spec"]).await)
}

/// `apply_one`, for a Job a schedule's firing admits: `schedule` is what its `admitted` record
/// names of the firing (5.8).
///
/// A Job naming a Template is made from it first (8.2): the manifest as submitted is checked
/// against the schema, the Template resolved and its parameters put in place, and what is made is
/// then applied as any job is — by every rule of admission, a re-application (5.5) or a dry run
/// among them — each of its reasons naming the Template. A re-application is made from the
/// version its job was admitted with, unless it pins another.
///
/// A Job is then completed by its defaults (8.3): what it leaves out, from the Template, Policy and
/// Role `default` of its project or `shared`, then drome's own; what is admitted, schema first, is
/// the job as completed, and its `admitted` record says what each default supplied.
pub fn apply_one_with(d: &Arc<Drome>, m: &Value, user: &str, dry_run: bool, schedule: Option<&Value>) -> std::result::Result<Answer, String> {
    if m["kind"] != "Job" || !m["spec"].is_object() {
        return apply_made(d, m, user, dry_run, schedule, None, None, None);
    }
    // A node's kind first, before every default (8.4): what was submitted stays `submitted`.
    let submitted = m;
    let mut supplied = crate::defaults::Supplied::default();
    let inferred = crate::defaults::infer_kinds(m, &mut supplied);
    let m = &inferred;
    let name = m["metadata"]["name"].as_str().unwrap_or_default().to_string();
    let refused = |reasons: Vec<String>| Answer {
        kind: "Job".into(),
        name: name.clone(),
        version: m["metadata"]["version"].as_u64(),
        outcome: "refused",
        job: None,
        reasons,
        changes: None,
        extra: None,
    };
    let (project, mut reasons) = match crate::projects::declare_into(d, user, "Job", m)? {
        Ok(project) => (project, vec![]),
        Err(reasons) => (m["metadata"]["project"].as_str().unwrap_or(crate::projects::DEFAULT).to_string(), reasons),
    };
    let mut job = m.clone();
    let mut template = None;
    let mut from = None;
    if crate::templates::names_template(m) {
        let schema = d.admission.schema_reasons(m);
        if !schema.is_empty() {
            reasons.extend(schema);
            return Ok(refused(reasons));
        }
        let reference = m["spec"]["template"].as_str().unwrap_or_default();
        let pin = match crate::reapply::target(d, &name)? {
            Some(job) => crate::templates::admitted_version(&d.db, &job.job_id, reference)?,
            None => None,
        };
        match crate::templates::make(&d.db, &project, m, pin) {
            Err(more) => {
                reasons.extend(more);
                return Ok(refused(reasons));
            }
            Ok(made) => {
                job = made.manifest.clone();
                from = Some(made.template.clone());
                template = Some(made);
            }
        }
    } else if let Some((reference, _)) = crate::defaults::declared(&d.db, &project, "Template")? {
        // A job naming no Template is made from the Template `default`, which supplies the
        // top-level fields the job leaves out and never its nodes (FS-427).
        let mut named = m.clone();
        named["spec"]["template"] = json!(reference);
        match crate::templates::make(&d.db, &project, &named, None) {
            Err(more) => {
                reasons.extend(more);
                return Ok(refused(reasons));
            }
            Ok(made) => {
                job = made.manifest;
                if m["spec"].get("nodes").is_none() {
                    job["spec"].as_object_mut().map(|s| s.remove("nodes"));
                }
                from = Some(made.template);
                supplied.template = Some(reference);
            }
        }
    }
    let owner = d.owner_name();
    let project_layer = match crate::projects::policy_of(&d.db, &project)? {
        Some(r) => admission::resolve(&d.db, &project, "Policy", &r).ok().map(|(_, p)| p["spec"].clone()),
        None => None,
    };
    let base = crate::defaults::Base { own_questions: d.questions.is_none(), owner: &owner, project_layer };
    let completed = crate::defaults::complete(&d.db, &project, &job, &base, &mut supplied)?;
    let c = Completed { declared: submitted.clone(), manifest: completed, template, supplied };
    let mut a = apply_made(d, &c.manifest, user, dry_run, schedule, Some(&c), None, None)?;
    if let Some(t) = &from {
        a.reasons = a.reasons.iter().map(|r| crate::templates::from(r, t)).collect();
    }
    Ok(a)
}

/// A Schedule `m` of `project`, its `job` replaced by a copy completed as a firing's admission
/// would complete it with the defaults in force now: made from its Template, or the Template
/// `default`, then completed by the Policy and Role `default` and drome's own (5.13, FS-489). Only
/// checked: what is registered is `m` as declared. The reasons when its Template cannot make it.
fn completed_schedule(d: &Arc<Drome>, project: &str, m: &Value) -> std::result::Result<std::result::Result<Value, Vec<String>>, String> {
    if !m["spec"]["job"].is_object() {
        return Ok(Ok(m.clone()));
    }
    let job = json!({"apiVersion": "drome/v0", "kind": "Job",
                     "metadata": {"name": m["metadata"]["name"], "version": 1, "project": project},
                     "spec": m["spec"]["job"]});
    let mut supplied = crate::defaults::Supplied::default();
    let mut job = crate::defaults::infer_kinds(&job, &mut supplied);
    if crate::templates::names_template(&job) {
        // A Template named without a version resolves to the one current now, as a firing would.
        match crate::templates::make(&d.db, project, &job, None) {
            Err(reasons) => return Ok(Err(reasons)),
            Ok(made) => job = made.manifest,
        }
    } else if let Some((reference, _)) = crate::defaults::declared(&d.db, project, "Template")? {
        let mut named = job.clone();
        named["spec"]["template"] = json!(reference);
        match crate::templates::make(&d.db, project, &named, None) {
            Err(reasons) => return Ok(Err(reasons)),
            Ok(made) => {
                let declares_nodes = job["spec"].get("nodes").is_some();
                job = made.manifest;
                if !declares_nodes {
                    job["spec"].as_object_mut().map(|s| s.remove("nodes"));
                }
            }
        }
    }
    let owner = d.owner_name();
    let project_layer = match crate::projects::policy_of(&d.db, project)? {
        Some(r) => admission::resolve(&d.db, project, "Policy", &r).ok().map(|(_, p)| p["spec"].clone()),
        None => None,
    };
    let base = crate::defaults::Base { own_questions: d.questions.is_none(), owner: &owner, project_layer };
    let completed = crate::defaults::complete(&d.db, project, &job, &base, &mut supplied)?;
    let mut copy = m.clone();
    copy["spec"]["job"] = completed["spec"].clone();
    Ok(Ok(copy))
}

/// A Job as admission reads it (8.2, 8.3): as submitted, as made from its Template and completed
/// by its defaults, the Template it names, and what the defaults supplied.
struct Completed {
    declared: Value,
    manifest: Value,
    template: Option<crate::templates::Made>,
    supplied: crate::defaults::Supplied,
}

impl Completed {
    /// Whether what is admitted differs from what was submitted: the job then runs on what was
    /// made, stored beside the declaration (8.2).
    fn made(&self) -> bool {
        self.manifest != self.declared
    }
}

/// `apply_one_with`, for a manifest as it is admitted: a Job, as `made` completed it; a Model,
/// with the `window` its server's read decided (1.12); a Tool, with its `definition` (1.13).
#[allow(clippy::too_many_arguments)]
fn apply_made(
    d: &Arc<Drome>,
    m: &Value,
    user: &str,
    dry_run: bool,
    schedule: Option<&Value>,
    made: Option<&Completed>,
    window: Option<&crate::windows::Decided>,
    definition: Option<&Value>,
) -> std::result::Result<Answer, String> {
    let kind = m["kind"].as_str().unwrap_or_default().to_string();
    let name = m["metadata"]["name"].as_str().unwrap_or_default().to_string();
    let declared = m["metadata"]["version"].as_u64();
    let refused = |reasons: Vec<String>| Answer {
        kind: kind.clone(),
        name: name.clone(),
        version: declared,
        outcome: "refused",
        job: None,
        reasons,
        changes: None,
        extra: None,
    };
    // Where it is declared, and whether its declarer may: a caller who is no member of the
    // project, a kind it may not write, a tool it may not grant and `shared` written by anyone but
    // the owner are each a reason, beside the others a manifest has (FS-249, FS-251, FS-298,
    // FS-299).
    let (project, not_permitted) = match crate::projects::declare_into(d, user, &kind, m)? {
        Ok(project) => (project, vec![]),
        Err(reasons) => (m["metadata"]["project"].as_str().unwrap_or(crate::projects::DEFAULT).to_string(), reasons),
    };
    let project = project.as_str();
    // A Schedule's job is checked as its defaults complete it, each reason naming the field under
    // the Schedule's path (5.13, FS-489).
    let mut reasons = if kind == "Schedule" {
        match completed_schedule(d, project, m)? {
            Ok(copy) => d.admission.schema_reasons_naming(&copy, "/spec/job"),
            Err(template) => {
                let mut r = d.admission.schema_reasons(m).into_iter().filter(|r| !r.starts_with("/spec/job")).collect::<Vec<_>>();
                r.extend(template.into_iter().map(|t| format!("/spec/job: {t}")));
                r
            }
        }
    } else {
        d.admission.schema_reasons(m)
    };
    // A Check run neither as a program nor as a call, or as both, is refused naming the rule,
    // whatever the schema says of it (12.1, FS-947, FS-950).
    if kind == "Check" {
        for r in crate::judging::shape_reasons(m) {
            if !reasons.contains(&r) {
                reasons.push(r);
            }
        }
    }
    // A fuse the schema refuses is refused naming it too, as area 3.2's admission names it: the
    // schema's reasons name only where in the manifest it is.
    if !reasons.is_empty() && kind == "Job" {
        let nodes = m["spec"]["nodes"].as_array().map(Vec::as_slice).unwrap_or_default();
        reasons.extend(admission::fuse_decl_reasons(nodes));
        // So is a resolver differing from its node in its model alone (FS-214).
        reasons.extend(admission::resolver_reasons(nodes));
        // A declaration is refused with every reason it has, so what admission refuses of it
        // beside the schema — a width above the policy's maximum, an edge to nothing — is listed
        // with the schema's (FS-245).
        if let Err(more) = admission::admit_job_on(&d.db, project, "", m, &d.host()) {
            for r in more {
                if !reasons.contains(&r) {
                    reasons.push(r);
                }
            }
        }
    }
    if reasons.is_empty() {
        reasons = admission::early_reasons(m);
        // A width range is refused until area 5.4, and the checks FS-349 asks for still run at
        // its maximum, each giving its own reason beside it.
        let ranged = m["spec"]["nodes"].as_array().into_iter().flatten().any(|n| n["width"].is_object());
        if kind == "Job" && ranged {
            reasons.extend(admission::width_reasons(&d.db, project, m));
            reasons.extend(admission::fuse_width_reasons(&d.db, project, m["spec"]["nodes"].as_array().map(Vec::as_slice).unwrap_or_default()));
            // A range at the end of the job counts at its maximum as well (FS-368).
            let nodes = m["spec"]["nodes"].as_array().map(Vec::as_slice).unwrap_or_default();
            reasons.extend(admission::result_reasons(nodes, m["spec"]["result"].as_str().unwrap_or_default()));
        }
    }
    // A policy that sets a rule of the base policy looser is refused, whichever layer it is (FS-253).
    if kind == "Policy" {
        for r in admission::base_rule_reasons(&m["spec"]) {
            if !reasons.contains(&r) {
                reasons.push(r);
            }
        }
    }
    // A project's policy may only tighten the owner's, checked when the project names it and
    // again at each new version of it (FS-300).
    let more = match kind.as_str() {
        "Project" if reasons.is_empty() => crate::projects::project_reasons(d, m)?,
        "Policy" if reasons.is_empty() => crate::projects::policy_reasons(d, project, m)?,
        _ => vec![],
    };
    for r in more {
        if !reasons.contains(&r) {
            reasons.push(r);
        }
    }
    // A schedule's trigger is read by drome's own evaluator and its tz database (FS-290).
    if kind == "Schedule" {
        for r in crate::schedule::trigger_reasons(&m["spec"]) {
            if !reasons.contains(&r) {
                reasons.push(r);
            }
        }
        // No Schedule names a deleted object in its job (5.29, FS-847): refused now, where its
        // firings would be refused one by one.
        for r in crate::held::deleted_reasons(d, project, &m["spec"]["job"]) {
            if !reasons.contains(&r) {
                reasons.push(r);
            }
        }
        // And a cancelled schedule's name is used once (FS-484).
        for r in crate::schedule::name_reasons(d, project, &name)? {
            if !reasons.contains(&r) {
                reasons.push(r);
            }
        }
    }
    if !not_permitted.is_empty() {
        reasons.splice(0..0, not_permitted);
    }
    if !reasons.is_empty() {
        return Ok(refused(reasons));
    }
    if kind == "Tool" {
        let reasons = admission::tool_reasons(&d.db, project, m);
        if !reasons.is_empty() {
            return Ok(refused(reasons));
        }
    }
    // A Check's cases are held out of training by their label (7.9, FS-711).
    if kind == "Check" {
        if let Some(reason) = crate::cases::registration_reason(&d.db, m) {
            return Ok(refused(vec![reason]));
        }
        // Its call is one a Tool of its project lists, and its arguments its own (12.1, FS-947).
        let reasons = crate::judging::registration_reasons(&d.db, project, m);
        if !reasons.is_empty() {
            return Ok(refused(reasons));
        }
    }
    // A Conversation never crosses projects, and its labels are fixed by its first version (9.1).
    if kind == "Conversation" {
        let reasons = crate::conversations::registration_reasons(&d.db, project, m)?;
        if !reasons.is_empty() {
            return Ok(refused(reasons));
        }
    }
    // A Model whose window its server could not give, or gives smaller than declared, records no
    // version (1.12, FS-613, FS-614); a dry run reads as an apply does.
    let decided = (kind == "Model").then(|| window.cloned().unwrap_or_else(|| crate::windows::decide(m["spec"]["contextWindow"].as_u64(), None, "")));
    if let Some(w) = &decided {
        if let Some((reason, _)) = &w.refusal {
            let mut a = refused(vec![reason.clone()]);
            a.extra = Some(w.answer());
            return Ok(a);
        }
    }
    // A dry run of anything but a Job is no more than its checks, which have just been made.
    if dry_run && kind != "Job" {
        return Ok(Answer { kind, name, version: declared, outcome: "dry-run", job: None, reasons: vec![], changes: None, extra: decided.map(|w| w.answer()) });
    }
    match kind.as_str() {
        // A Secret is kept as it came, and its value never leaves drome but with its tool's
        // calls (FS-56 to FS-61): nothing here answers with it.
        // Names are unique within a project and kind, and an object is never changed in place: a
        // version the project holds already is refused (FS-297).
        // A Template is registered on its schema alone: its job is checked once its parameters
        // are in place, by each job naming it (8.2).
        "Tool" | "Model" | "Policy" | "Secret" | "Skill" | "Check" | "Dataset" | "Schedule" | "Project" | "Role" | "Template" | "Conversation" => {
            // A Model's version is recorded with its window (1.12).
            let mut stored = match &decided {
                Some(w) => {
                    let mut s = m.clone();
                    s["spec"] = w.recorded(&m["spec"]);
                    s
                }
                None => m.clone(),
            };
            // A Tool's version is recorded with its definition (1.13).
            // A server Tool's are each call's, kept on the call (11.1, FS-873).
            if let (Some(Value::Object(per)), Some(s)) = (definition.and_then(|d| d.get("calls")), stored["spec"].as_object_mut()) {
                for (call, def) in per {
                    if let Some(c) = s.get_mut("calls").and_then(|c| c.get_mut(call)).and_then(Value::as_object_mut) {
                        c.insert("definition".into(), def.clone());
                    }
                }
            } else if let (Some(def), Some(s)) = (definition, stored["spec"].as_object_mut()) {
                s.insert("definition".into(), def.clone());
            }
            // An installation's record of what it read, by digest (11.3, FS-902).
            if let (Some(installed), Some(s)) = (definition.and_then(|d| d.get("installed")), stored["spec"].as_object_mut()) {
                s.insert("installed".into(), installed.clone());
            }
            // A Dataset applied again after its deletion is a new one (5.22, FS-635): its
            // manifest's next version, whatever the declaration names.
            let declared = if kind == "Dataset" && d.db.dataset_deleted(&d.db.dataset_key(project, &name).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?.is_some() { None } else { declared };
            match d.db.register_in(project, &kind, &name, declared, &stored, user) {
                Ok(version) => {
                    if kind == "Schedule" {
                        crate::schedule::registered(d, &name)?;
                    }
                    Ok(Answer { kind, name, version: Some(version), outcome: "registered", job: None, reasons: vec![], changes: None, extra: decided.map(|w| w.answer()) })
                }
                Err(crate::db::RegisterError::Exists(v)) => {
                    let held = if project.is_empty() { "drome".to_string() } else { format!("the project {project}") };
                    Ok(refused(vec![format!(
                        "version-exists: {held} already holds {kind} {name} version {v}: an object is never changed in place, and a later version is declared as one"
                    )]))
                }
                Err(e) => Err(e.to_string()),
            }
        }
        "Job" => {
            // A name that is an unfinished job re-applies it (5.5).
            if let Some(job) = crate::reapply::target(d, &name)? {
                return crate::reapply::apply(d, m, user, dry_run, &job);
            }
            // A project whose spend in its period has reached its cap admits no job (FS-301).
            let over = crate::projects::budget_reasons(&d.db, project)?;
            if !over.is_empty() {
                return Ok(refused(over));
            }
            // A node whose image failed on every GPU of its kind is refused before anything runs
            // (7.6, FS-587), with whatever else admission refuses.
            let probes = crate::gpu_probes::admission_reasons(d, m);
            if dry_run {
                let host = d.host();
                return Ok(match admission::admit_job_on(&d.db, project, "", m, &host) {
                    Err(mut reasons) => {
                        reasons.extend(probes);
                        refused(reasons)
                    }
                    Ok(_) if !probes.is_empty() => refused(probes),
                    Ok(_) => Answer { kind, name, version: declared, outcome: "dry-run", job: None, reasons: vec![], changes: None, extra: None },
                });
            }
            // The declaration is the manifest as submitted; a job made from a Template runs on
            // what was made, stored beside it (8.2).
            let declaration = match made {
                Some(c) if c.made() => {
                    d.store.put(&admission::declaration_bytes(&c.manifest)).map_err(|e| e.to_string())?;
                    d.store.put(&admission::declaration_bytes(&c.declared)).map_err(|e| e.to_string())?
                }
                _ => d.store.put(&admission::declaration_bytes(m)).map_err(|e| e.to_string())?,
            };
            // The contract it seals is readable by the digest `accepts` names, whatever completed it
            // (8.3).
            if m["spec"]["accepts"].is_object() {
                d.store.put(&crate::canon::to_vec(&m["spec"]["accepts"])).map_err(|e| e.to_string())?;
            }
            match admission::admit_job_on(&d.db, project, &declaration, m, &d.host()) {
                Err(mut reasons) => {
                    reasons.extend(probes);
                    Ok(refused(reasons))
                }
                Ok(_) if !probes.is_empty() => Ok(refused(probes)),
                Ok(mut job) => {
                    // Each node as resolved from its Role, readable before the record names it (8.1).
                    for r in &job.resolved {
                        d.store.put(&r.bytes()).map_err(|e| e.to_string())?;
                    }
                    // The declarer is named on this record and nowhere else of the log (FS-250).
                    job.records[0].body["by"] = json!(user);
                    // And the project it is declared in, which decides who re-applies it (5.5), and
                    // the period of the project's budget it is charged to for good (FS-301).
                    job.records[0].body["project"] = json!(project);
                    if let Some(period) = crate::projects::period_now(&d.db, project)? {
                        job.records[0].body["projectPeriod"] = period;
                    }
                    // The version of each policy layer in force now, which a layer that is pinned
                    // keeps for the job's whole run (FS-256), is on the record as admission made it
                    // (FS-964).
                    if let Some(s) = schedule {
                        job.records[0].body["schedule"] = s.clone();
                    }
                    // The Template, the parameters as used and the job as made (8.2, FS-397), and
                    // what each default supplied (8.3).
                    if let Some(c) = made {
                        if let Some(t) = &c.template {
                            job.records[0].body["template"] = json!(t.template);
                            job.records[0].body["params"] = t.params.clone();
                        }
                        if c.made() {
                            job.records[0].body["made"] = json!(crate::canon::sha256(&admission::declaration_bytes(&c.manifest)));
                        }
                        job.records[0].body["defaults"] = c.supplied.to_json();
                    }
                    d.db.append(&job.id, "", &job.records).map_err(|e| e.to_string())?;
                    // Runners reserved for the next job of this name are this one's (4.1).
                    d.runners.lock().unwrap().bind(&name, &job.id);
                    Ok(Answer { kind, name, version: declared, outcome: "admitted", job: Some(job.id), reasons: vec![], changes: None, extra: None })
                }
            }
        }
        _ => Ok(refused(vec![format!("/kind: {kind} is not built yet")])),
    }
}

#[derive(serde::Deserialize)]
struct Listed {
    kind: Option<String>,
    project: Option<String>,
    /// With `true`, what was deleted is listed too, marked (5.28, FS-840).
    all: Option<String>,
}

/// Whether a query's `all` asks for what has ended too: `true`, or `1`.
pub(crate) fn asks_all(all: Option<&str>) -> bool {
    matches!(all, Some("true" | "1"))
}

/// A refusal of the kind `Job` by the two operations that read what is declared (FS-844): a job
/// is listed by `views` and read by `view`.
fn job_is_no_object(read: bool) -> ApiError {
    let reason = if read {
        "bad-kind: a Job is not read by object: a job is read by view, with its id, which views lists"
    } else {
        "bad-kind: a Job is not listed by objects: the jobs and schedules of a project are listed by views"
    };
    ApiError::new(StatusCode::UNPROCESSABLE_ENTITY, "bad-kind", reason)
}

/// `GET /v0/objects?kind=<k>&project=<p>` (5.17, FS-515, FS-516): every object the project holds,
/// in `shared` and among the built-in Checks of `drome`, one entry `{"kind", "name", "project",
/// "version"}` at its newest version, ordered by kind, then name, then project, byte by byte; no
/// spec. The project is the one named, or the caller's only one. Refused, in this order: `bad-kind`
/// for a kind outside SCHEMA.yaml's manifest kinds, `project-required` for a caller of several
/// naming none, `other-project` for a project the caller is no member of.
async fn objects(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Query(q): Query<Listed>) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let kind = q.kind.filter(|k| !k.is_empty());
    let all = asks_all(q.all.as_deref());
    if kind.as_deref() == Some("Job") {
        return Err(job_is_no_object(false));
    }
    if let Some(k) = kind.as_deref().filter(|k| *k != IMPORT && !admission::MANIFEST_KINDS.contains(k)) {
        return Err(ApiError::new(
            StatusCode::UNPROCESSABLE_ENTITY,
            "refused",
            format!("bad-kind: {k} is not a manifest kind: the kinds are {}, and {IMPORT}, what the project received", admission::MANIFEST_KINDS.join(", ")),
        ));
    }
    // The kind Project alone: each declared Project the caller is a member of, and for the owner
    // each one declared, whatever project the call names (FS-841).
    if kind.as_deref() == Some("Project") {
        return Ok(Json(json!({"objects": project_entries(&d, &user, None, all)?})));
    }
    let named = q.project.filter(|p| !p.is_empty()).map_or(Value::Null, Value::String);
    let project = callers_project(&d, &user, &named, "the list")?;
    // The owner lists what a deleted Project left, which has no members (FS-982).
    if crate::projects::entry(&d.db, &project, &user).map_err(ApiError::internal)?.is_none() && !crate::projects::reads_what_it_left(&d, &project, &user).map_err(ApiError::internal)? {
        return Err(ApiError::new(
            StatusCode::FORBIDDEN,
            "refused",
            format!("other-project: {user} is no member of the project {project}, and lists only what a project of theirs holds"),
        ));
    }
    let mut out: Vec<(String, String, String, u64)> = Vec::new();
    for p in [project.as_str(), crate::projects::SHARED] {
        for (k, name, version) in d.db.newest_in(p, kind.as_deref()).map_err(ApiError::internal)? {
            out.push((k, name, p.to_string(), version));
        }
    }
    if kind.as_deref().is_none_or(|k| k == "Check") {
        for name in crate::defaults::BUILT_IN_CHECKS {
            if let Some((version, _)) = crate::defaults::built_in(name, None) {
                out.push(("Check".into(), name.to_string(), crate::defaults::RESERVED.into(), version));
            }
        }
    }
    let key = |e: &(String, String, String, u64)| (e.0.clone().into_bytes(), e.1.clone().into_bytes(), e.2.clone().into_bytes());
    out.sort_by_key(key);
    out.dedup_by(|a, b| (&a.0, &a.1, &a.2) == (&b.0, &b.1, &b.2));
    let mut entries: Vec<Value> = Vec::new();
    // A listing that names no kind includes the entry of the project listed, where it is declared.
    let own = if kind.is_none() { project_entries(&d, &user, Some(&project), false)? } else { vec![] };
    for (kind, name, project, version) in out {
        let mut e = json!({"kind": kind, "name": name, "project": project, "version": version});
        // An object deleted since its newest version was applied is listed with `all` alone,
        // marked with the time (FS-840; FS-689 as amended).
        if project != crate::defaults::RESERVED {
            match d.db.version_gone(&project, &kind, &name, version).map_err(ApiError::internal)? {
                Some(_) if !all => continue,
                Some(crate::db::Gone::Deleted { at }) => e["deleted"] = json!({"at": at}),
                // One moved away is listed with `all` alone too, marked with where it went (FS-985).
                Some(crate::db::Gone::Moved { to, at }) => e["moved"] = json!({"to": to, "at": at}),
                None => {}
            }
        }
        // An object naming bytes a delete removed says so, as they stand now (FS-690).
        if matches!(kind.as_str(), "Model" | "Tool") {
            if let Some((_, manifest)) = d.db.resolve_in(&project, &kind, &name, Some(version)).map_err(ApiError::internal)? {
                if !names_deleted(&d, &manifest["spec"]).map_err(ApiError::internal)?.is_empty() {
                    e["names-deleted"] = json!(true);
                }
            }
        }
        entries.push(e);
    }
    // What the project listed received from another, each name at its latest version (FS-869):
    // no manifest kind, and never looked for in `shared`.
    if kind.as_deref().is_none_or(|k| k == IMPORT) {
        let mut latest: Vec<Value> = Vec::new();
        for row in d.db.imports(&project, None).map_err(ApiError::internal)? {
            let e = json!({"kind": IMPORT, "name": row.name, "project": project, "version": row.version});
            match latest.last_mut() {
                Some(last) if last["name"] == row.name.as_str() => *last = e,
                _ => latest.push(e),
            }
        }
        entries.extend(latest);
    }
    // By kind, then name, then project: a Project's entry among the others.
    entries.extend(own);
    entries.sort_by_key(|e| (text_of(e, "kind").into_bytes(), text_of(e, "name").into_bytes(), text_of(e, "project").into_bytes()));
    Ok(Json(json!({"objects": entries})))
}

fn text_of(e: &Value, field: &str) -> String {
    e[field].as_str().unwrap_or_default().to_string()
}

/// The kind `objects` and `object` read an import under (5.28, FS-869): what a project received
/// from another (FS-306), which no manifest declares.
pub(crate) const IMPORT: &str = "Import";

/// `object` for the kind `Import` (FS-869): the record of the import `name` of the project named,
/// or of the caller's only one, at its latest version or the one named: its digest, its
/// reference, `<name>@<version>` as a job's input pins it, and under `from` the reference to the
/// exporting project's record. `not-found` for a name the project received nothing under, or a
/// version it has not: `shared` holds no import, and is not looked in. `other-project` for a
/// project the caller is no member of.
fn import_object(d: &Drome, user: &str, name: &str, version: Option<u64>, project: Option<String>) -> Result<Json<Value>> {
    let named = project.filter(|p| !p.is_empty()).map_or(Value::Null, Value::String);
    let project = callers_project(d, user, &named, "the read")?;
    if !crate::projects::is_owner(d, user) && crate::projects::entry(&d.db, &project, user).map_err(ApiError::internal)?.is_none() {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "other-project", format!("other-project: {user} is no member of the project {project}, and reads only what a project of theirs received")));
    }
    let rows = d.db.imports(&project, Some(name)).map_err(ApiError::internal)?;
    let found = match version {
        Some(v) => rows.iter().find(|r| r.version == v),
        None => rows.last(),
    };
    let Some(row) = found else {
        let at = version.map(|v| format!(" at version {v}")).unwrap_or_default();
        let why = if rows.is_empty() { "an import is made by an export into the project" } else { "it has no such version" };
        return Err(ApiError::not_found(format!("not-found: the project {project} holds no Import {name}{at}: {why}")));
    };
    let mut out = crate::exports::import_json(row);
    out["kind"] = json!(IMPORT);
    out["project"] = json!(project);
    out["reference"] = json!(format!("{}@{}", row.name, row.version));
    Ok(Json(out))
}

/// The entries of the declared Projects `user` may see, by name (FS-841): those they are a member
/// of, and for the owner every one; `only`, when given, that one alone. A project that holds no
/// declaration, the implicit `default`, `shared` and `drome`, has no entry. A deleted Project is
/// listed with `all` alone, for the owner, who alone reads what it left, marked (FS-982).
fn project_entries(d: &Drome, user: &str, only: Option<&str>, all: bool) -> Result<Vec<Value>> {
    let owner = crate::projects::is_owner(d, user);
    let mut out = Vec::new();
    for name in crate::projects::names_ever(&d.db).map_err(ApiError::internal)? {
        if only.is_some_and(|o| o != name) {
            continue;
        }
        if let Some(at) = crate::projects::deleted_at(&d.db, &name).map_err(ApiError::internal)? {
            if all && owner {
                let version = d.db.versions_in(crate::db::PROJECTLESS, "Project", &name).map_err(ApiError::internal)?.last().map(|v| v.0);
                out.push(json!({"kind": "Project", "name": name, "project": name, "version": version, "deleted": {"at": at}}));
            }
            continue;
        }
        let Some((version, _)) = crate::projects::declared(&d.db, &name).map_err(ApiError::internal)? else { continue };
        if owner || crate::projects::entry(&d.db, &name, user).map_err(ApiError::internal)?.is_some() {
            out.push(json!({"kind": "Project", "name": name, "project": name, "version": version}));
        }
    }
    Ok(out)
}

/// `object` for the kind `Project` (FS-841): its spec at its latest version or the one named;
/// `not-found` for a Project not declared, `other-project` for one the caller is no member of.
fn project_object(d: &Drome, user: &str, name: &str, version: Option<u64>) -> Result<Json<Value>> {
    let at = version.map(|v| format!(" at version {v}")).unwrap_or_default();
    let missing = || ApiError::not_found(format!("not-found: no Project {name} is declared{at}"));
    // A deleted Project is read still, by the owner alone: it has no members (FS-981, FS-982).
    let deleted = crate::projects::deleted_at(&d.db, name).map_err(ApiError::internal)?;
    if deleted.is_none() && crate::projects::declared(&d.db, name).map_err(ApiError::internal)?.is_none() {
        return Err(missing());
    }
    if !crate::projects::is_owner(d, user) && crate::projects::entry(&d.db, name, user).map_err(ApiError::internal)?.is_none() {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "other-project", format!("other-project: {user} is no member of the project {name}, and reads only a project of theirs")));
    }
    let (version, manifest) = d.db.resolve_in(crate::db::PROJECTLESS, "Project", name, version).map_err(ApiError::internal)?.ok_or_else(missing)?;
    let mut out = json!({"kind": "Project", "name": name, "project": name, "version": version, "spec": manifest["spec"]});
    if let Some(at) = deleted {
        out["deleted"] = json!({"at": at});
    }
    Ok(Json(out))
}

/// Each digest a Model's or a Tool's spec names in an artifact field — a Model's `weights`, a
/// Tool's `vm.disk` and `vm.key` — whose bytes a Dataset's delete removed, as `GET
/// /v0/artifacts/<digest>` answers it now: `{"field", "digest", "at"}` (5.22, FS-690).
fn names_deleted(d: &Drome, spec: &Value) -> std::result::Result<Vec<Value>, String> {
    let mut out = Vec::new();
    for (field, v) in [("weights", &spec["weights"]), ("vm.disk", &spec["vm"]["disk"]), ("vm.key", &spec["vm"]["key"])] {
        let Some(digest) = v.as_str() else { continue };
        if let Some(del) = d.db.deletion_of(digest).map_err(|e| e.to_string())? {
            out.push(json!({"field": field, "digest": digest, "at": del["at"]}));
        }
    }
    Ok(out)
}

#[derive(serde::Deserialize)]
struct Version {
    version: Option<u64>,
    /// The project to read the object in, then `shared`; without it, wherever it is held (6.1).
    project: Option<String>,
}

/// `GET /v0/objects/<kind>/<project>/<name>`: `object`, read in `project`: a built-in Check is
/// `GET /v0/objects/Check/drome/nonempty` (8.3).
async fn object_in(State(d): State<Arc<Drome>>, peer: ConnectInfo<Peer>, Path((kind, project, name)): Path<(String, String, String)>, Query(q): Query<Version>) -> Result<Json<Value>> {
    let q = Version { project: Some(project), ..q };
    object(State(d), peer, Path((kind, name)), Query(q)).await
}

/// `GET /v0/objects/<kind>/<name>?version=<n>`: a registered object as it was registered, the
/// newest version when none is named (ARCHITECTURE.md, "Registering a Check"). A Check's also says
/// whether it is validated (FS-194), and whether its newest version is flagged (FS-197).
async fn object(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path((kind, name)): Path<(String, String)>, Query(q): Query<Version>) -> Result<Json<Value>> {
    if kind == "Job" {
        return Err(job_is_no_object(true));
    }
    if kind == "Project" {
        let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
        return project_object(&d, &user, &name, q.version);
    }
    if kind == IMPORT {
        let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
        return import_object(&d, &user, &name, q.version, q.project);
    }
    let project = match q.project.as_deref() {
        Some(p) => d.db.resolve_from(p, &kind, &name, None).map_err(ApiError::internal)?.map(|(found, _, _)| found),
        None => d.db.project_holding(&kind, &name, None).map_err(ApiError::internal)?,
    };
    let found = match &project {
        Some(p) => d.db.resolve_in(p, &kind, &name, q.version).map_err(ApiError::internal)?,
        None => None,
    };
    let at = q.version.map(|v| format!(" at version {v}")).unwrap_or_default();
    let (version, manifest) = found.ok_or_else(|| ApiError::not_found(format!("no {kind} {name} is registered{at}")))?;
    let project = project.unwrap_or_default();
    // The versions a deleted Project's objects left are the owner's alone to read (FS-982).
    if crate::projects::deleted_at(&d.db, &project).map_err(ApiError::internal)?.is_some() {
        let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
        if !crate::projects::is_owner(&d, &user) {
            return Err(ApiError::new(
                StatusCode::FORBIDDEN,
                "other-project",
                format!("other-project: the {kind} {name} is of the project {project}, which was deleted: what it left is the owner's to read, and {user} is not the owner"),
            ));
        }
    }
    let mut spec = manifest["spec"].clone();
    // A Secret's value never leaves drome but with its tool's calls (FS-56 to FS-61).
    if let Some(s) = spec.as_object_mut().filter(|_| kind == "Secret") {
        s.remove("value");
    }
    let mut out = json!({"kind": kind, "name": name, "version": version, "project": project});
    // A Tool's class and its version's definition (1.13, 1.14).
    // A server Tool's are each call's, under `calls` (11.1).
    if kind == "Tool" && !crate::server_tools::is_server(&spec) {
        out["class"] = json!(admission::tool_class(&spec));
        out["definition"] = spec["definition"].clone();
    }
    if kind == "Tool" && crate::server_tools::is_server(&spec) {
        out["calls"] = crate::server_tools::listed(&name, &spec)["calls"].clone();
        // What an installation read, and whether its server serves another since (11.3).
        out["installed"] = spec["installed"].clone();
        out["changed"] = match d.db.tool_changed(&project, &name, version).map_err(ApiError::internal)? {
            Some((at, calls)) => json!({"at": at, "calls": calls}),
            None => Value::Null,
        };
        // How a kept server is (11.4, FS-911).
        out["kept"] = crate::kept::object_state(&d, &project, &name, version, &spec);
    }

    if kind == "Check" {
        out["validated"] = json!(admission::validated(&spec));
        out["flagged"] = json!(admission::flagged(&d.db, &project, &name).is_some());
    }
    // A Model's version keeps the cache step its server gets, from what it declares (6.3, FS-309).
    if kind == "Model" {
        out["cacheStep"] = json!(crate::cache::step(&spec));
        // Its window and where it came from (1.12, FS-620).
        out["window"] = crate::windows::of(&spec);
    }
    // A Model's or a Skill's labels, and the record of a version a job registered (7.2).
    if kind == "Model" || kind == "Skill" {
        let labels = crate::registrations::object_labels(&d.db, &project, &kind, &name, version, &spec).map_err(ApiError::internal)?;
        out["labels"] = labels.map(|(_, l)| l.to_json()).unwrap_or(Value::Null);
        let registration = d.db.registration_of(&project, &kind, &name, version).map_err(ApiError::internal)?;
        out["registration"] = registration
            .map(|r| json!({"job": r.job, "node": r.node, "call": r.call, "digest": r.digest, "receipt": r.receipt, "comparison": r.comparison, "answer": r.answer}))
            .unwrap_or(Value::Null);
    }
    // A Dataset version applied before a delete, marked with its time (FS-689); an object naming
    // bytes a delete removed, each such field (FS-690).
    if kind == "Model" || kind == "Tool" {
        let deleted = names_deleted(&d, &spec).map_err(ApiError::internal)?;
        if !deleted.is_empty() {
            out["deleted"] = json!(deleted);
        }
    }
    // A version applied before its object's delete, marked with the time (FS-845, FS-689).
    if project != crate::defaults::RESERVED {
        match d.db.version_gone(&project, &kind, &name, version).map_err(ApiError::internal)? {
            Some(crate::db::Gone::Deleted { at }) => out["deleted"] = json!({"at": at}),
            // A version applied before its object's move, marked with where it went (FS-985).
            Some(crate::db::Gone::Moved { to, at }) => out["moved"] = json!({"to": to, "at": at}),
            None => {}
        }
    }
    out["spec"] = spec;
    Ok(Json(out))
}

#[derive(serde::Deserialize)]
struct Registered {
    kind: Option<String>,
    name: Option<String>,
}

/// `GET /v0/registrations?kind=&name=`: every version a job registered, oldest first, or those of
/// one object (ARCHITECTURE.md, "drome's API, from area 7.2", "Reading").
async fn registrations(State(d): State<Arc<Drome>>, Query(q): Query<Registered>) -> Result<Json<Value>> {
    let rows = d.db.registrations(q.kind.as_deref().filter(|k| !k.is_empty()), q.name.as_deref().filter(|n| !n.is_empty())).map_err(ApiError::internal)?;
    Ok(Json(json!({"registrations": rows.iter().map(crate::db::RegistrationRow::to_json).collect::<Vec<_>>()})))
}

/// `GET /v0/policies/<name>`: every version of a policy, oldest first, with who registered it, when,
/// and the digest of its spec (ARCHITECTURE.md, "A policy's versions and who wrote them").
async fn policy_record(State(d): State<Arc<Drome>>, Path(name): Path<String>) -> Result<Json<Value>> {
    let versions = d.db.versions_of("Policy", &name).map_err(ApiError::internal)?;
    if versions.is_empty() {
        return Err(ApiError::not_found(format!("no Policy {name} is registered")));
    }
    let versions: Vec<Value> = versions.into_iter().map(|(v, by, at, digest)| json!({"version": v, "by": by, "at": at, "digest": digest})).collect();
    Ok(Json(json!({"name": name, "versions": versions})))
}

/// `GET /v0/roles/<name>`: a Role as the caller's project reads it, in that project or `shared`,
/// with every version, oldest first: who registered it, when, and the digest of its spec, which
/// `GET /v0/artifacts/<digest>` resolves (ARCHITECTURE.md, "drome's API, from area 8.1").
async fn role_record(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let project = crate::projects::project_of(&d.db, &user);
    let found = crate::roles::record(&d.db, &project, "Role", &name).map_err(ApiError::internal)?;
    Ok(Json(found.ok_or_else(|| ApiError::not_found(format!("no Role {name} is registered in {project} or shared")))?))
}

/// `GET /v0/templates/<name>`: a Template as `GET /v0/roles/<name>` answers for a Role
/// (ARCHITECTURE.md, "drome's API, from area 8.2").
async fn template_record(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let project = crate::projects::project_of(&d.db, &user);
    let found = crate::roles::record(&d.db, &project, "Template", &name).map_err(ApiError::internal)?;
    Ok(Json(found.ok_or_else(|| ApiError::not_found(format!("no Template {name} is registered in {project} or shared")))?))
}

/// `GET /v0/conversations/<name>`: a Conversation of the caller's project, as `GET
/// /v0/roles/<name>` answers for a Role, with its labels as completed (9.1).
async fn conversation_record(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let project = crate::conversations::holding(&d, &user, &name).map_err(ApiError::internal)?;
    let project = project.ok_or_else(|| ApiError::not_found(format!("no Conversation {name} is registered in a project of {user}")))?;
    let found = crate::conversations::record(&d.db, &project, &name).map_err(ApiError::internal)?;
    Ok(Json(found.ok_or_else(|| ApiError::not_found(format!("no Conversation {name} is registered in {project}")))?))
}

#[derive(serde::Deserialize)]
struct AfterSeq {
    after: Option<u64>,
    wait: Option<u64>,
}

/// The header the CLI and the MCP server mark their requests with (ARCHITECTURE.md, "drome's API,
/// from area 9.3").
pub const SURFACE_HEADER: &str = "drome-surface";

/// The surface a request says it came by: `cli` or `mcp` as its header says, `api` otherwise. The
/// mark tells apart what the owner's own programs say they are, not who calls: that is the peer.
fn surface_of(headers: &axum::http::HeaderMap) -> &'static str {
    match headers.get(SURFACE_HEADER).and_then(|v| v.to_str().ok()).map(str::trim) {
        Some("cli") => "cli",
        Some("mcp") => "mcp",
        _ => "api",
    }
}

/// A join, a leave or a post of the owner or their session (9.3): its caller, who must be the
/// owner, refused `owner-only` otherwise, recording nothing (FS-464); and the project holding the
/// conversation `name`, 404 if none of the caller's does.
fn people_call(d: &Drome, peer: &Peer, name: &str) -> Result<(String, String)> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(d, &user) {
        return Err(ApiError::new(
            StatusCode::FORBIDDEN,
            "owner-only",
            format!("{user} is not the owner: only the owner joins a conversation, lets the session in, and posts to one"),
        ));
    }
    let project = crate::conversations::holding(d, &user, name).map_err(ApiError::internal)?;
    let project = project.ok_or_else(|| ApiError::not_found(format!("no Conversation {name} is registered in a project of {user}")))?;
    conversation_stands(d, &project, name)?;
    Ok((user, project))
}

/// `{"session": <bool>}` of a join's or a leave's body; false when absent.
fn session_asked(body: &[u8]) -> bool {
    serde_json::from_slice::<Value>(body).ok().and_then(|v| v["session"].as_bool()).unwrap_or(false)
}

/// Who a post is of, from its `as` and the surface it came by (9.4, FS-474): `owner` or `session`
/// as named; absent, the session's through the MCP server and the owner's otherwise; anything else
/// none, refused `bad-as`.
fn poster(as_: &Value, surface: &str) -> Option<&'static str> {
    match as_ {
        Value::Null if surface == "mcp" => Some(crate::conversations::SESSION),
        Value::Null => Some(crate::conversations::OWNER),
        Value::String(a) if a == crate::conversations::OWNER => Some(crate::conversations::OWNER),
        Value::String(a) if a == crate::conversations::SESSION => Some(crate::conversations::SESSION),
        _ => None,
    }
}

/// What a join or a leave answers: the conversation, who stands joined, and whether it changed.
fn join_answer(d: &Drome, project: &str, name: &str, changed: bool) -> Result<Json<Value>> {
    let rows = d.db.joins(project, name).map_err(ApiError::internal)?;
    let joined: Vec<Value> = crate::db::joined_by(&rows).into_iter().map(|(who, since)| json!({"as": who, "since": since})).collect();
    Ok(Json(json!({"conversation": name, "joined": joined, "changed": changed})))
}

/// `POST /v0/conversations/<name>/join` `{"session"}`: joins the owner, or lets the session in
/// (FS-462, FS-463). Only the owner asks, on any surface: from 9.4 a join marked `mcp` is made as
/// any other, `session` saying whose it is, and the mark only recorded (FS-473). A join of one
/// already joined changes and records nothing.
async fn conversation_join(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path(name): Path<String>,
    headers: axum::http::HeaderMap,
    body: Bytes,
) -> Result<Json<Value>> {
    let (user, project) = people_call(&d, &peer, &name)?;
    let surface = surface_of(&headers);
    let who = if session_asked(&body) { crate::conversations::SESSION } else { crate::conversations::OWNER };
    let changed = d.db.join_change(&project, &name, who, "join", &user, surface).map_err(ApiError::internal)?;
    if changed {
        d.log(format!("{who} joined the conversation {name} of {project}, through {surface}"));
    }
    join_answer(&d, &project, &name, changed)
}

/// `POST /v0/conversations/<name>/leave` `{"session"}`: ends the owner's join, or the session's,
/// as `session` says on every surface (FS-462, FS-463, FS-473). A leave of one not joined changes
/// and records nothing.
async fn conversation_leave(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path(name): Path<String>,
    headers: axum::http::HeaderMap,
    body: Bytes,
) -> Result<Json<Value>> {
    let (user, project) = people_call(&d, &peer, &name)?;
    let surface = surface_of(&headers);
    let who = if session_asked(&body) { crate::conversations::SESSION } else { crate::conversations::OWNER };
    let changed = d.db.join_change(&project, &name, who, "leave", &user, surface).map_err(ApiError::internal)?;
    if changed {
        d.log(format!("{who} left the conversation {name} of {project}, through {surface}"));
    }
    join_answer(&d, &project, &name, changed)
}

/// `POST /v0/conversations/<name>/messages` `{"text", "as"}`: a post as `as`, `owner` or `session`;
/// with `as` absent, the session's when marked `mcp` and the owner's otherwise (FS-466, FS-474).
/// Stored as a member's is, labelled with the conversation's labels (FS-470). Refused, storing
/// nothing: `owner-only`; `bad-text` for a text that is not a non-empty string; `bad-as` for an
/// `as` that is neither (9.4); `not-joined` when the poster is not joined (FS-465); `message-too-long` beyond the
/// spill limit of the project's policy as layered on the owner's (FS-470).
async fn conversation_post(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path(name): Path<String>,
    headers: axum::http::HeaderMap,
    body: Bytes,
) -> Result<Response> {
    let (user, project) = people_call(&d, &peer, &name)?;
    let surface = surface_of(&headers);
    let doc = serde_json::from_slice::<Value>(&body).unwrap_or(Value::Null);
    let Some(text) = doc["text"].as_str().filter(|t| !t.is_empty()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "bad-text", "a post's text is a non-empty string"));
    };
    let who = match poster(&doc["as"], surface) {
        Some(who) => who,
        None => return Err(ApiError::new(StatusCode::BAD_REQUEST, "bad-as", format!("a post's as is owner or session, not {}", doc["as"]))),
    };
    let people = crate::conversations::people(&d.db, &project, &name).map_err(ApiError::internal)?;
    if !people.iter().any(|p| p == who) {
        return Err(ApiError::new(StatusCode::CONFLICT, "not-joined", format!("the {who} is not joined to {name}: a post needs a join")).with("as", who));
    }
    if let Some(limit) = crate::conversations::people_limit(&d, &project).map_err(ApiError::internal)?.filter(|l| text.len() > *l) {
        return Err(ApiError::new(
            StatusCode::PAYLOAD_TOO_LARGE,
            "message-too-long",
            format!("the post is {} bytes, longer than the spill limit of {limit} bytes", text.len()),
        )
        .with("bytes", text.len())
        .with("limit", limit));
    }
    let person = crate::db::Person { who: who.into(), by: user, surface: surface.into() };
    let seq = match crate::conversations::post_as(&d, &project, &name, &person, text).await {
        Ok(seq) => seq,
        // Its agora takes no message that long (10.9, FS-820).
        Err(crate::conversations::PeopleError::TooLong { bytes, limit }) => {
            return Err(ApiError::new(StatusCode::PAYLOAD_TOO_LARGE, "message-too-long", format!("the post is {bytes} bytes, and its agora takes {limit} bytes at most"))
                .with("bytes", bytes)
                .with("limit", limit));
        }
        // Its agora was not reached: nothing is posted (10.10).
        Err(crate::conversations::PeopleError::Agora(reason)) => return Err(ApiError::new(StatusCode::BAD_GATEWAY, crate::agora_client::NOT_REACHED, reason)),
        Err(crate::conversations::PeopleError::Internal(e)) => return Err(ApiError::internal(e)),
    };
    Ok((StatusCode::CREATED, Json(json!({"seq": seq}))).into_response())
}

/// `GET /v0/conversations/<name>/messages?after=<seq>&wait=<seconds>`: its messages from `after`,
/// oldest first, to a caller its project's policy allows every principal it is private to (9.1,
/// FS-413); with `wait` and none, held until one is posted or the seconds pass, at most 300 (9.3,
/// FS-471).
async fn conversation_messages(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path(name): Path<String>,
    Query(q): Query<AfterSeq>,
) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let project = crate::conversations::holding(&d, &user, &name).map_err(ApiError::internal)?;
    let project = project.ok_or_else(|| ApiError::not_found(format!("no Conversation {name} is registered in a project of {user}")))?;
    conversation_stands(&d, &project, &name)?;
    let labels = crate::conversations::labels_of(&d.db, &project, &name).map_err(ApiError::internal)?;
    let labels = labels.ok_or_else(|| ApiError::not_found(format!("no Conversation {name} is registered in {project}")))?;
    if !crate::conversations::may_read(&d, &project, &name, &labels, &user).map_err(ApiError::internal)? {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "labels", format!("{user} may not read what the conversation {name} is private to"))
            .with("principals", crate::questions::principals(&labels)));
    }
    let messages = crate::conversations::listed_wait(&d, &project, &name, q.after.unwrap_or(0), q.wait).await.map_err(|e| {
        // Its agora was not reached (10.10): no message is given.
        if e.starts_with(crate::agora_client::NOT_REACHED) { ApiError::new(StatusCode::BAD_GATEWAY, crate::agora_client::NOT_REACHED, e) } else { ApiError::internal(e) }
    })?;
    Ok(Json(json!({"conversation": name, "labels": labels.to_json(), "messages": messages})))
}

#[derive(serde::Deserialize)]
struct RequestsQuery {
    after: Option<u64>,
    wait: Option<u64>,
    #[serde(rename = "as")]
    as_: Option<String>,
}

/// `GET /v0/requests?after=<seq>&wait=<seconds>&as=<who>`, the inbox's read until area 4.8: the
/// entries of the open questions the caller may answer, after `after`, oldest first; with `wait`
/// and none, held until one is recorded or `wait` seconds pass, at most 300 (4.6, FS-421, FS-424).
/// `as` `session` gives the entries offered to the session, `owner` those offered to a person or
/// the owner, and none both; anything else is refused 400 `bad-as` (FS-522).
async fn requests(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Query(q): Query<RequestsQuery>) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let Some(as_) = crate::inbox::As::parse(q.as_.as_deref()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "bad-as", format!("a read of the requests is as session or owner, not {}", q.as_.unwrap_or_default())));
    };
    Ok(Json(crate::inbox::wait(&d, &user, q.after.unwrap_or(0), q.wait, as_).await.map_err(ApiError::internal)?))
}

/// `GET /v0/projects`: every project, `default` and `shared` with those declared, and the version
/// of each in force (ARCHITECTURE.md, "drome's API, from area 6.1").
async fn projects(State(d): State<Arc<Drome>>) -> Result<Json<Value>> {
    let mut names = crate::projects::names(&d.db).map_err(ApiError::internal)?;
    for n in [crate::projects::DEFAULT, crate::projects::SHARED] {
        if !names.iter().any(|h| h == n) {
            names.push(n.to_string());
        }
    }
    names.sort();
    let mut out = Vec::new();
    for n in names {
        let version = crate::projects::declared(&d.db, &n).map_err(ApiError::internal)?.map(|(v, _)| v);
        out.push(json!({"name": n, "version": version, "implicit": version.is_none()}));
    }
    Ok(Json(json!({"projects": out})))
}

/// `GET /v0/projects/<name>`: a project's versions, its spec in force and its spend per period.
async fn project(State(d): State<Arc<Drome>>, Path(name): Path<String>) -> Result<Json<Value>> {
    let found = crate::projects::answer(&d, &name).map_err(ApiError::internal)?;
    Ok(Json(found.ok_or_else(|| ApiError::not_found(format!("no project {name}")))?))
}

/// `GET /v0/projects/<name>/detail-hosts`: the hosts that hold a detail log of the project, with a
/// count each (FS-303).
async fn detail_hosts(State(d): State<Arc<Drome>>, Path(name): Path<String>) -> Result<Json<Value>> {
    // What a deleted Project left is still read (FS-982).
    if !crate::projects::exists(&d.db, &name).map_err(ApiError::internal)? && crate::projects::deleted_at(&d.db, &name).map_err(ApiError::internal)?.is_none() {
        return Err(ApiError::not_found(format!("no project {name}")));
    }
    let hosts = crate::projects::detail_hosts(&d, &name).map_err(ApiError::internal)?;
    Ok(Json(json!({"project": name, "hosts": hosts})))
}

/// `GET /v0/projects/<name>/imports`: what crossed into the project, by name: the latest version
/// of each, with how many versions it has (6.2).
async fn imports(State(d): State<Arc<Drome>>, Path(name): Path<String>) -> Result<Json<Value>> {
    // What a deleted Project left is still read (FS-982).
    if !crate::projects::exists(&d.db, &name).map_err(ApiError::internal)? && crate::projects::deleted_at(&d.db, &name).map_err(ApiError::internal)?.is_none() {
        return Err(ApiError::not_found(format!("no project {name}")));
    }
    let rows = d.db.imports(&name, None).map_err(ApiError::internal)?;
    let mut out: Vec<Value> = Vec::new();
    for row in &rows {
        let entry = json!({"name": row.name, "version": row.version, "versions": row.version, "digest": row.digest});
        match out.last_mut() {
            Some(last) if last["name"] == row.name.as_str() => *last = entry,
            _ => out.push(entry),
        }
    }
    Ok(Json(json!({"project": name, "imports": out})))
}

/// `GET /v0/projects/<name>/imports/<import>`: the record of each version of an import, oldest
/// first: its digest, its labels, and where it came from (FS-306).
async fn import_record(State(d): State<Arc<Drome>>, Path((name, import)): Path<(String, String)>) -> Result<Json<Value>> {
    let rows = d.db.imports(&name, Some(&import)).map_err(ApiError::internal)?;
    if rows.is_empty() {
        return Err(ApiError::not_found(format!("the project {name} holds no import {import}")));
    }
    let versions: Vec<Value> = rows.iter().map(crate::exports::import_json).collect();
    Ok(Json(json!({"project": name, "name": import, "versions": versions})))
}

/// `GET /v0/outside-approvals`: every approval the owner gave of an outside tool or model, per
/// project and per version, oldest first (FS-308).
async fn outside_approvals(State(d): State<Arc<Drome>>) -> Result<Json<Value>> {
    let rows = d.db.outside_approvals().map_err(ApiError::internal)?;
    let list: Vec<Value> = rows.iter().map(outside_json).collect();
    Ok(Json(json!({"approvals": list})))
}

/// `DELETE /v0/datasets/<name>`, which area 5.22 had and area 5.29 took away (FS-845): a route
/// drome does not have, 404. A Dataset is deleted as every object is.
async fn no_dataset_delete(Path(name): Path<String>) -> ApiError {
    ApiError::not_found(format!("no such route: the Dataset {name} is deleted, as an object of any kind is, with DELETE /v0/objects/Dataset/{name}"))
}

/// A deleted Conversation is read, posted to and joined no more (5.29, FS-849): 410 `deleted`,
/// naming it.
fn conversation_stands(d: &Drome, project: &str, name: &str) -> Result<()> {
    if let Some((version, _)) = d.db.resolve_in(project, "Conversation", name, None).map_err(ApiError::internal)? {
        if let Some((to, at)) = d.db.version_moved(project, "Conversation", name, version).map_err(ApiError::internal)? {
            return Err(ApiError::new(StatusCode::GONE, "moved", format!("moved: the Conversation {name} of {project} was moved to {to} at {at}, with its messages")));
        }
    }
    match d.db.object_deleted(project, "Conversation", name).map_err(ApiError::internal)? {
        Some(at) => Err(ApiError::new(StatusCode::GONE, "deleted", format!("deleted: the Conversation {name} of {project} was deleted at {at}, and its messages were erased"))),
        None => Ok(()),
    }
}

#[derive(serde::Deserialize)]
struct WithAll {
    all: Option<String>,
}

/// `GET /v0/approvals?all=true`: every outside approval that stands, as `GET
/// /v0/outside-approvals` lists it, and every person's approval of a schedule's version, each
/// with its kind, oldest first (5.12, FS-487). With `all`, those ended too, each with `ended`,
/// `{"at", "by", "why"}`, `why` being `withdrawn`, `deleted` or, of an object moved out of `shared`, `moved` (5.30, FS-854;
/// FS-988).
async fn approvals(State(d): State<Arc<Drome>>, Query(q): Query<WithAll>) -> Result<Json<Value>> {
    let mut list: Vec<Value> = d.db.outside_approvals().map_err(ApiError::internal)?.iter().map(outside_json).collect();
    list.extend(crate::schedule::approvals(&d).map_err(ApiError::internal)?);
    if asks_all(q.all.as_deref()) {
        list.extend(d.db.ended_approvals().map_err(ApiError::internal)?.iter().map(crate::held::ended_json));
    }
    // Times on the durable clock compare as text; the sort is stable, so ties keep their order.
    list.sort_by(|a, b| a["at"].as_str().unwrap_or_default().cmp(b["at"].as_str().unwrap_or_default()));
    Ok(Json(json!({"approvals": list})))
}

fn outside_json(a: &crate::db::OutsideApproval) -> Value {
    json!({"kind": a.kind, "name": a.name, "version": a.version, "project": a.project, "digest": a.digest, "by": a.by, "at": a.at})
}

/// `POST /v0/outside-approvals` with `{"kind", "name", "version", "project"}`: the owner's approval
/// of that version of an outside tool or model for one project, bound to the version's digest. Only
/// the owner approves (403 `refused`, `not-the-owner`); the version must be one the project reads.
/// `version` and `project` may be left out (5.9): the latest version the project reads, and the
/// caller's only project, else 422 `project-required`. Given again, it answers the record held.
async fn approve_outside(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, body: Bytes) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(&d, &user) {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "refused", format!("not-the-owner: only the owner approves what comes from outside, and {user} is not the owner")));
    }
    let b: Value = serde_json::from_slice(&body).map_err(|e| ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("the body is not JSON: {e}")))?;
    let malformed = || ApiError::new(StatusCode::BAD_REQUEST, "malformed", "an approval is {\"kind\", \"name\"}, with \"version\" and \"project\" optional");
    let (Some(kind), Some(name)) = (b["kind"].as_str(), b["name"].as_str()) else { return Err(malformed()) };
    let named_version = match &b["version"] {
        Value::Null => None,
        v => Some(v.as_u64().ok_or_else(malformed)?),
    };
    // From area 10.11, a Conversation whose agora is outside the owner's custody too (FS-835).
    if kind != "Tool" && kind != "Model" && kind != "Conversation" {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("{kind}: only a Tool, a Model or a Conversation is marked as from outside")));
    }
    // No project named: the caller's only one, as for `apply` (5.9, FS-438).
    let project = match &b["project"] {
        Value::Null => {
            let mine = crate::projects::projects_of(&d.db, &user).map_err(ApiError::internal)?;
            match mine.as_slice() {
                [one] => one.clone(),
                [] => return Err(ApiError::new(StatusCode::UNPROCESSABLE_ENTITY, "refused", format!("not-a-member: {user} is no member of any project to approve it for"))),
                many => {
                    return Err(ApiError::new(
                        StatusCode::UNPROCESSABLE_ENTITY,
                        "refused",
                        format!("project-required: {user} is a member of the projects {}, and the approval names none", many.join(", ")),
                    ));
                }
            }
        }
        v => v.as_str().ok_or_else(malformed)?.to_string(),
    };
    let project = project.as_str();
    if !crate::projects::exists(&d.db, project).map_err(ApiError::internal)? || project == crate::projects::SHARED {
        return Err(ApiError::not_found(format!("no project {project} runs jobs to approve it for")));
    }
    // No version named: the latest the project reads, which the answer names (FS-438).
    let found = d.db.resolve_from(project, kind, name, named_version).map_err(ApiError::internal)?;
    let (held, version, manifest) = found.ok_or_else(|| match named_version {
        Some(v) => ApiError::not_found(format!("the project {project} reads no {kind} {name} version {v}")),
        None => ApiError::not_found(format!("the project {project} reads no {kind} {name}")),
    })?;
    // A deleted object's version is approved no more (5.29, FS-850).
    if let Some(at) = d.db.version_deleted(&held, kind, name, version).map_err(ApiError::internal)? {
        return Err(ApiError::not_found(format!("deleted: the {kind} {name} version {version} of {held} was deleted at {at}")));
    }
    let approval = crate::db::OutsideApproval {
        kind: kind.into(),
        name: name.into(),
        version,
        project: project.into(),
        digest: admission::spec_digest(&manifest),
        by: user,
        at: String::new(),
    };
    d.db.approve_outside(&approval).map_err(ApiError::internal)?;
    let held = d.db.outside_approvals().map_err(ApiError::internal)?;
    let got = held.iter().find(|a| a.kind == kind && a.name == name && a.version == version && a.project == project).map(outside_json);
    Ok(Json(got.unwrap_or(Value::Null)))
}

/// The project a request of `user` is for: the one it names, or the caller's only project, as for
/// `apply` and `approve` (5.9), else 422 `refused`, `project-required` or `not-a-member`.
pub(crate) fn callers_project(d: &Drome, user: &str, named: &Value, what: &str) -> Result<String> {
    match named {
        Value::Null => {
            let mine = crate::projects::projects_of(&d.db, user).map_err(ApiError::internal)?;
            match mine.as_slice() {
                [one] => Ok(one.clone()),
                [] => Err(ApiError::new(StatusCode::UNPROCESSABLE_ENTITY, "refused", format!("not-a-member: {user} is no member of any project, and {what} names none"))),
                many => Err(ApiError::new(
                    StatusCode::UNPROCESSABLE_ENTITY,
                    "refused",
                    format!("project-required: {user} is a member of the projects {}, and {what} names none", many.join(", ")),
                )),
            }
        }
        Value::String(p) if !p.is_empty() => Ok(p.clone()),
        _ => Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("{what}'s project is a name"))),
    }
}

/// `GET /v0/skills`: every client skill's entry, in the shape of SEP-2640's `skills/list` (5.10,
/// FS-441), to any caller; and from area 11.6 each installed skill the caller is given, its entry
/// naming its Tool (FS-936, FS-941).
async fn skills(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>) -> Json<Value> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let mut out = crate::skills::entries().clone();
    if let Some(list) = out["skills"].as_array_mut() {
        list.extend(crate::installed_skills::visible(&d, &user).iter().map(|i| crate::installed_skills::entry(&d, i)));
    }
    Json(out)
}

/// `GET /v0/skills/<name>/<path>`: a client skill's file, as included in the binary, or an
/// installed skill's, as its installation kept it (FS-937); 404 `unknown-skill` for a skill drome
/// does not serve the caller, 404 for a path its entry does not list.
async fn skill_file(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path((name, path)): Path<(String, String)>) -> Result<Response> {
    if let Some(skill) = crate::skills::find(&name) {
        let data = crate::skills::file(skill, &path).ok_or_else(|| ApiError::not_found(format!("the client skill {name} has no file {path}")))?;
        return Ok(([(header::CONTENT_TYPE, crate::skills::media_type(&path))], data).into_response());
    }
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let installed = crate::installed_skills::visible(&d, &user).into_iter().find(|i| i.name == name);
    let i = installed.ok_or_else(|| ApiError::new(StatusCode::NOT_FOUND, "unknown-skill", format!("unknown-skill: drome serves no skill {name}")))?;
    let data = crate::installed_skills::file(&d, &i, &path).ok_or_else(|| ApiError::not_found(format!("the skill {name} has no file {path}")))?;
    Ok(([(header::CONTENT_TYPE, crate::skills::media_type(&path))], data).into_response())
}

/// A reqwest error with what lies beneath it, which says why a connection failed. A request's
/// errors name its URL, never its headers, so no credential is in them.
fn error_chain(e: &reqwest::Error) -> String {
    let mut out = e.to_string();
    let mut source = std::error::Error::source(e);
    while let Some(s) = source {
        out.push_str(&format!(": {s}"));
        source = s.source();
    }
    out
}

/// The header a model list request names Anthropic's API version with (FS-500).
pub const ANTHROPIC_VERSION: (&str, &str) = ("anthropic-version", "2023-06-01");

/// `POST /v0/endpoint-models` with `{"url", "credential"?, "project"?}` (5.10, FS-446, FS-447):
/// `GET <url>/models` sent from drome's host with the gateway's client and its default timeout,
/// with the named secret of the project as a bearer token, as the gateway sends a Model's. The
/// owner only, refused before anything is sent; a secret the project does not hold is refused
/// before anything is sent too. Nothing is recorded: no job makes the request. It names
/// Anthropic's API version besides, `ANTHROPIC_VERSION` (5.15, FS-500).
async fn endpoint_models(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, body: Bytes) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(&d, &user) {
        return Err(ApiError::new(
            StatusCode::FORBIDDEN,
            "refused",
            format!("not-the-owner: only the owner asks an endpoint what it serves, as it reaches drome's network with a project's secret, and {user} is not the owner"),
        ));
    }
    let b: Value = serde_json::from_slice(&body).map_err(|e| ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("the body is not JSON: {e}")))?;
    let malformed = |why: &str| ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("{why}: the request is {{\"url\"}}, with \"credential\" and \"project\" optional"));
    let url = b["url"].as_str().filter(|u| !u.is_empty()).ok_or_else(|| malformed("it names no url"))?;
    let target = format!("{}/models", url.trim_end_matches('/'));
    match reqwest::Url::parse(&target) {
        Ok(u) if u.scheme() == "http" || u.scheme() == "https" => {}
        _ => return Err(malformed(&format!("{url} is not an http or https URL"))),
    }
    let credential = match &b["credential"] {
        Value::Null => None,
        Value::String(r) if !r.is_empty() => Some(r.as_str()),
        _ => return Err(malformed("its credential is a secret's name")),
    };
    let value = match credential {
        None => None,
        Some(r) => {
            let project = callers_project(&d, &user, &b["project"], "the request")?;
            let (name, version) = admission::parse_ref(r).map_err(|e| malformed(&e))?;
            match d.db.resolve_in(&project, "Secret", &name, version).map_err(ApiError::internal)? {
                Some((_, m)) => Some(m["spec"]["value"].as_str().unwrap_or_default().to_string()),
                None => {
                    return Err(ApiError::new(
                        StatusCode::UNPROCESSABLE_ENTITY,
                        "refused",
                        format!("no-credential: the project {project} holds no secret {r}: nothing is sent"),
                    ));
                }
            }
        }
    };
    // Anthropic's model list wants its API version named; other servers ignore the header (FS-500).
    let mut request = d
        .http
        .get(&target)
        .header(header::ACCEPT, "application/json")
        .header(ANTHROPIC_VERSION.0, ANTHROPIC_VERSION.1)
        .timeout(crate::gateway::timeout_of(&Value::Null));
    if let Some(v) = &value {
        request = request.bearer_auth(v);
    }
    let unreachable = |e: reqwest::Error| ApiError::new(StatusCode::BAD_GATEWAY, "refused", format!("endpoint-unreachable: {target}: {}", error_chain(&e)));
    let response = request.send().await.map_err(unreachable)?;
    let status = response.status();
    let bytes = response.bytes().await.map_err(unreachable)?;
    if !status.is_success() {
        return Err(ApiError::new(StatusCode::BAD_GATEWAY, "refused", format!("endpoint-status: {target} answered {status}")).with("status", status.as_u16()));
    }
    let not_a_list = |why: &str| ApiError::new(StatusCode::BAD_GATEWAY, "refused", format!("endpoint-not-a-list: {target} answered {why}, not a model list"));
    let body: Value = serde_json::from_slice(&bytes).map_err(|_| not_a_list("a body that is not JSON"))?;
    let Some(data) = body.get("data").and_then(Value::as_array) else { return Err(not_a_list("JSON with no data list")) };
    let models: Vec<Value> = data.iter().filter_map(|m| m["id"].as_str()).map(|id| json!({"id": id})).collect();
    Ok(Json(json!({"models": models, "body": body})))
}

/// `POST /v0/secrets` with `{"name", "value", "project"?}` (5.10, FS-448): the Secret's next
/// version in the project, 1 for a name it does not hold, registered as `apply` registers a
/// Secret, with its membership refusals. The answer names it, never its value.
async fn set_secret(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, body: Bytes) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let b: Value = serde_json::from_slice(&body).map_err(|_| ApiError::new(StatusCode::BAD_REQUEST, "malformed", "the body is not JSON"))?;
    let malformed = || ApiError::new(StatusCode::BAD_REQUEST, "malformed", "a secret is {\"name\", \"value\"}, with \"project\" optional");
    let (Some(name), Some(value)) = (b["name"].as_str().filter(|n| !n.is_empty()), b["value"].as_str()) else { return Err(malformed()) };
    if value.is_empty() {
        return Err(ApiError::new(StatusCode::UNPROCESSABLE_ENTITY, "refused", format!("empty-secret: the value given for the secret {name} is empty")));
    }
    let project = callers_project(&d, &user, &b["project"], "the secret")?;
    let version = d.db.resolve_in(&project, "Secret", name, None).map_err(ApiError::internal)?.map_or(1, |(v, _)| v + 1);
    let manifest = json!({
        "apiVersion": "drome/v0",
        "kind": "Secret",
        "metadata": {"name": name, "version": version, "project": project},
        "spec": {"value": value},
    });
    let a = apply_one(&d, &manifest, &user, false).map_err(ApiError::internal)?;
    if a.outcome == "refused" {
        return Err(ApiError { status: StatusCode::UNPROCESSABLE_ENTITY, error: "refused", reasons: a.reasons, extra: Default::default() });
    }
    Ok(Json(json!({"name": name, "version": version, "project": project})))
}

fn job_row(d: &Drome, job: &str) -> Result<crate::db::JobRow> {
    d.db.job(job).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("no job {job}")))
}

async fn job(State(d): State<Arc<Drome>>, Path(job): Path<String>) -> Result<Json<Value>> {
    let j = job_row(&d, &job)?;
    let declaration = crate::runner::declaration(&d, &job).map_err(ApiError::internal)?;
    let policy = crate::runner::policy(&d, &j.policy).map_err(ApiError::internal)?;
    let admitted = crate::runner::admitted_nodes(&d, &job).map_err(ApiError::internal)?;
    let mut nodes = serde_json::Map::new();
    for n in d.db.nodes(&job).map_err(ApiError::internal)? {
        let attempts: Vec<Value> = d
            .db
            .attempts(&job, &n.name)
            .map_err(ApiError::internal)?
            .into_iter()
            .map(|a| json!({"attempt": a.attempt, "outcome": a.outcome, "class": a.class, "replaces": a.replaces, "branch": a.branch}))
            .collect();
        let questions: Vec<Value> = d.db.questions(&job, &n.name).map_err(ApiError::internal)?.iter().map(crate::questions::listed).collect();
        let (width, branches) = branches(&d, &job, &n, &declaration, &policy.spec).map_err(ApiError::internal)?;
        let mut node = json!({"kind": n.kind, "state": n.state, "outcome": n.outcome, "attempts": attempts, "questions": questions,
                              "width": width, "branches": branches, "depth": 1});
        // While a request of its current attempt waits for its Model's `concurrency` (5.27,
        // FS-760); absent otherwise.
        if n.state == "running"
            && let Some(model) = attempts.iter().rev().filter(|a| a["outcome"].is_null()).find_map(|a| a["attempt"].as_str().and_then(crate::queue::waiting_for))
        {
            node["waitingFor"] = json!({"model": model});
        }
        // The Role it runs on, `name@version`, or null (8.1).
        node["role"] = json!(admitted.iter().find(|a| a.name == n.name).and_then(|a| a.role.clone()));
        // The Conversations it joined, `[]` for none (9.1).
        node["agora"] = json!(admitted.iter().find(|a| a.name == n.name).map(|a| a.agora.clone()).unwrap_or_default());
        // Its named outputs, as its published attempt published them, `{}` for none (2.6).
        node["outputs"] = json!(crate::outputs::current(&d, &job, &n.name).map_err(ApiError::internal)?);
        // A node created at run time, with its owner, the attempt that created it and its depth
        // (FS-237).
        if let Some(c) = crate::growth::created_record(&d, &job, &n.name).map_err(ApiError::internal)? {
            node["owner"] = json!(c.owner);
            node["attempt"] = json!(c.attempt);
            node["depth"] = json!(c.depth);
            node["allowance"] = json!(c.allowance);
        }
        nodes.insert(n.name.clone(), node);
    }
    let acceptance = crate::acceptance::view(&d, &job).map_err(ApiError::internal)?;
    // What stopped the job, with the record's fields, if it was abandoned or failed (5.4).
    let abandoned = d.db.bodies(&job, Abandoned::KIND).map_err(ApiError::internal)?.into_iter().next();
    let failed = d.db.bodies(&job, Failed::KIND).map_err(ApiError::internal)?.into_iter().next();
    // The Template it is made from, `name@version`, and its parameters as used, or null (8.2).
    let (template, params) = crate::templates::of_job(&d.db, &job).map_err(ApiError::internal)?;
    // While suspended, its state says so, with who and since when; and its deadline as it now
    // stands (5.14, FS-497).
    let suspended = crate::status::suspended(&d, &job).map_err(ApiError::internal)?;
    let state = if suspended.is_null() || j.outcome.is_some() { json!(j.state) } else { json!("suspended") };
    let deadline = d.db.job_deadline(&job).map_err(ApiError::internal)?;
    Ok(Json(json!({"job": j.job_id, "name": j.name, "state": state, "outcome": j.outcome, "nodes": nodes, "acceptance": acceptance,
                   "abandoned": abandoned, "failed": failed, "template": template, "params": params,
                   "suspended": suspended, "deadline": deadline})))
}

/// `GET /v0/jobs/<job>/result`: what the finished job delivers, as `artifact()` is answered; a job
/// not finished is refused (ARCHITECTURE.md, "Delivering a result"; FS-267, FS-269).
async fn result(State(d): State<Arc<Drome>>, Path(job): Path<String>) -> Result<Json<Value>> {
    let j = job_row(&d, &job)?;
    // A cancelled job has finished: no artifact, no failure, no receipt, and who cancelled it and
    // when, from its `cancelled` record (5.13, FS-491).
    if j.cancelled {
        let rows = d.db.records(&job, 0).map_err(ApiError::internal)?;
        let record = rows.iter().find(|r| r.kind == Cancelled::KIND);
        let cancelled = record.map(|r| {
            let body: Value = serde_json::from_str(&r.body).unwrap_or(Value::Null);
            json!({"by": body["by"], "at": r.at})
        });
        return Ok(Json(json!({"state": "cancelled", "artifact": null, "failure": null, "receipt": null, "cancelled": cancelled})));
    }
    match crate::stopper::delivery(&d, &job).map_err(ApiError::internal)? {
        Some(mut delivered) => {
            // The receipt of what is delivered comes with it (5.6, FS-280).
            let receipt = match (delivered["state"].as_str(), delivered["artifact"].as_str()) {
                (Some(state @ ("discharged" | "abandoned")), Some(artifact)) => Some(crate::receipt::of(&d, &job, state, artifact).map_err(ApiError::internal)?),
                _ => None,
            };
            delivered["receipt"] = receipt.unwrap_or(Value::Null);
            delivered["cancelled"] = Value::Null;
            Ok(Json(delivered))
        }
        None => Err(ApiError::new(StatusCode::CONFLICT, "not-finished", format!("{job} has not finished"))),
    }
}

/// `GET /v0/artifacts/<digest>/receipt`: the receipt of a delivered result, under the artifact's
/// labels (ARCHITECTURE.md, "Reading a receipt"; FS-280 to FS-284).
async fn receipt(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(digest): Path<String>) -> Result<Json<Value>> {
    let digest = crate::canon::read_digest(&digest).to_string();
    let no_receipt = || ApiError::new(StatusCode::NOT_FOUND, "no-receipt", format!("{digest} is not a delivered result"));
    if !crate::canon::is_digest(&digest) {
        return Err(no_receipt());
    }
    let Some((job, state)) = crate::receipt::delivered_by(&d, &digest).map_err(ApiError::internal)? else {
        return registered_receipt(&d, &peer, &digest).await;
    };
    let labels = crate::labels::of(&d.db, &digest).map_err(ApiError::internal)?.unwrap_or_else(crate::labels::Labels::public);
    let j = job_row(&d, &job)?;
    let policy = crate::runner::policy(&d, &j.policy).map_err(ApiError::internal)?;
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::questions::may_read(d.scheduling_agent.as_deref(), &job, &policy.spec, &labels, &user) {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "labels", format!("{user} may not read what {digest} is private to"))
            .with("principals", crate::questions::principals(&labels)));
    }
    Ok(Json(crate::receipt::of(&d, &job, &state, &digest).map_err(ApiError::internal)?))
}

/// The receipt of an artifact a job registered, as it was made at the owner's allow (7.2, FS-331),
/// under the artifact's labels.
async fn registered_receipt(d: &Arc<Drome>, peer: &Peer, digest: &str) -> Result<Json<Value>> {
    let no_receipt = || ApiError::new(StatusCode::NOT_FOUND, "no-receipt", format!("{digest} is neither a delivered result nor a registered artifact"));
    let Some(r) = d.db.registrations_of(digest).map_err(ApiError::internal)?.into_iter().next() else { return Err(no_receipt()) };
    let labels = crate::labels::of(&d.db, digest).map_err(ApiError::internal)?.unwrap_or_else(crate::labels::Labels::public);
    let j = job_row(d, &r.job)?;
    let policy = crate::runner::policy(d, &j.policy).map_err(ApiError::internal)?;
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::questions::may_read(d.scheduling_agent.as_deref(), &r.job, &policy.spec, &labels, &user) {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "labels", format!("{user} may not read what {digest} is private to"))
            .with("principals", crate::questions::principals(&labels)));
    }
    let bytes = d.store.get(&r.receipt).map_err(ApiError::internal)?.ok_or_else(no_receipt)?;
    Ok(Json(serde_json::from_slice(&bytes).map_err(ApiError::internal)?))
}

/// `GET /v0/jobs/<job>/report`: what the log says of the job, from area 4.5 its `coverage`
/// (ARCHITECTURE.md, "The job's report"; FS-242).
async fn report(State(d): State<Arc<Drome>>, Path(job): Path<String>) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    Ok(Json(crate::report::of(&d, &job).map_err(ApiError::internal)?))
}

#[derive(serde::Deserialize)]
struct Follow {
    follow: Option<String>,
}

/// `GET /v0/jobs/<job>/status`: the job's status as it stands, one message; with `?follow=1`, the
/// same connection kept open and a message sent as a line of JSON after each change of a node's
/// state, until the client closes or the job has an outcome (ARCHITECTURE.md, "Status, pushed";
/// FS-287, FS-288).
async fn status(State(d): State<Arc<Drome>>, Path(job): Path<String>, Query(q): Query<Follow>) -> Result<Response> {
    job_row(&d, &job)?;
    if !matches!(q.follow.as_deref(), Some("1" | "true")) {
        return Ok(Json(crate::status::message(&d, &job, None).map_err(ApiError::internal)?).into_response());
    }
    let stream = crate::status::follow(d, job).map_err(ApiError::internal)?;
    Ok(([(header::CONTENT_TYPE, "application/x-ndjson")], axum::body::Body::from_stream(stream)).into_response())
}

/// A node's width and its branches, as `job()` gives them: each with its model, its state —
/// `running`, `candidate` or `failed` — its candidate, and the `transient` retries it has left
/// (ARCHITECTURE.md, "Candidates, and the node's outcome").
fn branches(d: &Drome, job: &str, n: &crate::db::NodeRow, declaration: &Value, policy: &Value) -> std::result::Result<(u64, Vec<Value>), String> {
    let admitted = crate::runner::admitted_node(d, job, &n.name)?;
    let width = admitted.as_ref().and_then(|a| a.width).unwrap_or(1);
    let (attempt_models, pool) = admitted.map(|a| (a.attempt_models, a.pool)).unwrap_or_default();
    let limits = crate::recovery::Limits::of(&crate::runner::node_decl(declaration, &n.name), policy, pool);
    let seen = d.db.read(|c| crate::fanout::Seen::read(c, job, &n.name)).map_err(|e| e.to_string())?;
    let branches = crate::fanout::branches(&seen, width, &limits)
        .into_iter()
        .map(|b| {
            let model = b.model.or_else(|| crate::fanout::branch_model(n.model.as_deref(), &attempt_models, b.branch));
            json!({"branch": b.branch, "model": model, "state": b.state, "candidate": b.candidate, "transientRetriesLeft": b.retries_left})
        })
        .collect();
    Ok((width, branches))
}

async fn cancel(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(job): Path<String>) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    // Recorded under the lock attempts are numbered and recorded under, so that no attempt is
    // recorded started after the `cancelled` record: one that is, nothing would end (issue #139).
    // A job that has an outcome, a cancelled one among them, is refused `finished`, and nothing is
    // recorded (FS-486, fixes-8), as `suspend` refuses one.
    {
        let _starting = d.starting.lock().unwrap();
        let j = job_row(&d, &job)?;
        not_finished(&j)?;
        let by = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
        let mut recs = vec![Cancelled { by }.record()];
        for n in d.db.nodes(&job).map_err(ApiError::internal)? {
            if n.state == "admitted" {
                recs.push(NodeState::new(&n.name, "cancelled", Some("cancelled")).record());
            }
        }
        d.db.append(&job, "", &recs).map_err(ApiError::internal)?;
    }
    // What the job still runs ends, and its questions close (FS-435, FS-436).
    crate::cancellation::end_what_runs(&d, &job).await.map_err(ApiError::internal)?;
    Ok(Json(json!({"job": job, "cancelled": true})))
}

/// The new deadline a suspension or a resumption is given, `{"deadlineSeconds": n}`, n an integer
/// of at least 1; an empty body, or `{}`, gives none (5.14, FS-496).
fn new_deadline(body: &[u8]) -> Result<Option<u64>> {
    let bad = |why: String| ApiError::new(StatusCode::BAD_REQUEST, "bad-deadline", why);
    if body.iter().all(u8::is_ascii_whitespace) {
        return Ok(None);
    }
    let v: Value = serde_json::from_slice(body).map_err(|e| ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("the body is not JSON: {e}")))?;
    match v.get("deadlineSeconds") {
        None | Some(Value::Null) => Ok(None),
        Some(n) => match n.as_u64() {
            Some(s) if s >= 1 => Ok(Some(s)),
            _ => Err(bad(format!("deadlineSeconds is an integer of at least 1, not {n}"))),
        },
    }
}

/// A job that has an outcome is neither suspended nor resumed (5.14).
fn not_finished(j: &crate::db::JobRow) -> Result<()> {
    match &j.outcome {
        Some(o) => Err(ApiError::new(StatusCode::CONFLICT, "finished", format!("{} has ended {o}", j.job_id))),
        None => Ok(()),
    }
}

/// `POST /v0/jobs/<job>/suspend`: the job starts no attempt until it is resumed; what runs goes on,
/// and its questions and its deadline, unless a new one is given (ARCHITECTURE.md, "drome's API,
/// from area 5.14"; FS-493 to FS-497). Recorded under the lock attempts are recorded under, so
/// that none is recorded started after the `suspended` record.
async fn suspend(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(job): Path<String>, body: Bytes) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    let seconds = new_deadline(&body)?;
    let by = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let changed = {
        let _starting = d.starting.lock().unwrap();
        let j = job_row(&d, &job)?;
        not_finished(&j)?;
        let was = d.db.suspension(&job).map_err(ApiError::internal)?.is_some();
        let deadline = seconds.and_then(crate::stopper::deadline_at);
        if !was || deadline.is_some() {
            d.db.append(&job, "", &[Suspended { by, deadline }.record()]).map_err(ApiError::internal)?;
        }
        !was
    };
    if changed {
        d.log(format!("{job}: suspended"));
    }
    let deadline = d.db.job_deadline(&job).map_err(ApiError::internal)?;
    Ok(Json(json!({"job": job, "state": "suspended", "changed": changed, "deadline": deadline})))
}

/// `POST /v0/jobs/<job>/resume`: what the suspension kept from starting starts, in the order it
/// was called for (5.14).
async fn resume(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(job): Path<String>, body: Bytes) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    let seconds = new_deadline(&body)?;
    let by = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let (changed, waiting) = {
        let _starting = d.starting.lock().unwrap();
        let j = job_row(&d, &job)?;
        not_finished(&j)?;
        let was = d.db.suspension(&job).map_err(ApiError::internal)?;
        let deadline = seconds.and_then(crate::stopper::deadline_at);
        if was.is_some() || deadline.is_some() {
            let lasted = was.as_ref().and_then(|(_, at)| humantime::parse_rfc3339(at).ok()).map(|at| crate::db::clock().duration_since(at).unwrap_or_default().as_secs_f64());
            d.db.append(&job, "", &[Resumed { by, seconds: lasted, deadline }.record()]).map_err(ApiError::internal)?;
        }
        let waiting = if was.is_some() { d.deferred.lock().unwrap().remove(&job).unwrap_or_default() } else { vec![] };
        (was.is_some(), waiting)
    };
    if changed {
        d.log(format!("{job}: resumed, {} starts waiting", waiting.len()));
        crate::runner::start_deferred(&d, &job, waiting);
    }
    let deadline = d.db.job_deadline(&job).map_err(ApiError::internal)?;
    Ok(Json(json!({"job": job, "state": "running", "changed": changed, "deadline": deadline})))
}

#[derive(serde::Deserialize)]
struct After {
    after: Option<i64>,
    /// From area 5.24, each a comma-separated list (FS-707).
    node: Option<String>,
    attempt: Option<String>,
    kind: Option<String>,
}

/// The record kinds "In each job's log" lists, which a log's `kind` filter takes (FS-707).
pub const LOG_KINDS: &[&str] = &[
    "abandoned", "acceptance", "admitted", "answer", "attempt-ended", "attempt-started", "cancelled", "catalogue", "check", "checkpoint",
    "choice", "closed", "closing", "comparison", "complaint", "contract-amended", "created", "declined", "discharged", "emitted", "erased",
    "expired", "failed", "fused", "gpu-probe", "held", "image-fetch", "intent", "lease", "node", "notified", "offered", "posted", "proposed",
    "publication", "pushed", "question", "read", "ready", "reapplied", "refused", "rejected", "response", "resumed", "retention",
    "settlement", "stale", "staleness", "stream", "supersession", "suspended", "task", "task-status", "unit", "waiting", "withdrawn",
];

fn list(v: &Option<String>) -> Vec<String> {
    v.as_deref().unwrap_or_default().split(',').map(str::trim).filter(|s| !s.is_empty()).map(str::to_string).collect()
}

/// `GET /v0/jobs/<job>/log?after=<seq>&node=<a,b>&attempt=<a,b>&kind=<k,l>` (FS-707): the records
/// matching every filter given, in log order, filtered in the query.
async fn log(State(d): State<Arc<Drome>>, Path(job): Path<String>, Query(q): Query<After>) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    let (nodes, attempts, kinds) = (list(&q.node), list(&q.attempt), list(&q.kind));
    if let Some(k) = kinds.iter().find(|k| !LOG_KINDS.contains(&k.as_str())) {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "bad-kind", format!("{k} is no record kind: the kinds are {}", LOG_KINDS.join(", "))).with("kind", json!(k)));
    }
    let rows = if nodes.is_empty() && attempts.is_empty() && kinds.is_empty() {
        d.db.records(&job, q.after.unwrap_or(0)).map_err(ApiError::internal)?
    } else {
        d.db.records_filtered(&job, q.after.unwrap_or(0), &nodes, &attempts, &kinds).map_err(ApiError::internal)?
    };
    Ok(Json(json!({"records": rows})))
}

fn bytes(data: Vec<u8>) -> Response {
    ([(header::CONTENT_TYPE, "application/octet-stream")], data).into_response()
}

/// Resolving a reference (FS-124, FS-130): an artifact a client may read, what a record
/// references — a call's arguments, its output, a response as it arrived, what an attempt read,
/// what a check reported, a published output. An output's `emitted` record references nothing a
/// client may read, so an output not published resolves to nothing, unless its bytes are
/// readable under such another reference (FS-8, FS-83; ARCHITECTURE.md, "The store serves bytes,
/// not outputs"). A reference resolves to the same bytes for ever: the store never changes one
/// (FS-126).
async fn artifact(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(digest): Path<String>) -> Result<Response> {
    // The digest alone, or after `sha256:`, as an answer names an artifact (FS-996).
    let digest = crate::canon::read_digest(&digest).to_string();
    // Bytes read by digest alone carry the strictest of their labels, and a caller their readers
    // leave out is refused them (fixes-13, FS-688; 1.16, FS-692, FS-694).
    if crate::canon::is_digest(&digest) {
        let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
        let cut = cut_for(&d, &digest, &user).map_err(ApiError::internal)?;
        if !cut.is_empty() {
            return Err(ApiError::new(StatusCode::FORBIDDEN, "labels", format!("{user} may not read what {digest} is private to: {}", cut.join(", ")))
                .with("principals", cut));
        }
    }
    // An erased artifact resolves to its erasure, and to no content (FS-313).
    if crate::canon::is_digest(&digest) {
        if let Some(e) = crate::erasure::of_artifact(&d, &digest).map_err(ApiError::internal)? {
            return Ok(erased(&e, &digest));
        }
        // A payload a Dataset's deletion removed resolves to the deletion, and to no content
        // (5.22, FS-636).
        if let Some(del) = d.db.deletion_of(&digest).map_err(ApiError::internal)? {
            let reason = format!("{digest} was removed when the Dataset {} was deleted", del["dataset"].as_str().unwrap_or_default());
            return Ok((StatusCode::GONE, Json(json!({"error": "deleted", "reasons": [reason], "deleted": del}))).into_response());
        }
    }
    if !crate::canon::is_digest(&digest) {
        return Err(ApiError::not_found(format!("no readable artifact {digest}")));
    }
    if !d.db.servable(&digest).map_err(ApiError::internal)? {
        // A Role's or a Template's spec, by the digest its versions list (8.1, 8.2).
        return match crate::roles::spec_of(&d.db, &digest).map_err(ApiError::internal)? {
            Some(spec) => Ok(bytes(spec)),
            None => Err(ApiError::not_found(format!("no readable artifact {digest}"))),
        };
    }
    // A losing candidate retention dropped resolves to its record, and to no content (FS-200).
    if let Some(r) = crate::retention::dropped(&d, &digest).map_err(ApiError::internal)? {
        return Ok((StatusCode::GONE, Json(crate::retention::answer(&r))).into_response());
    }
    // Streamed from its file, never held whole (FS-549).
    let (body, size) = d.store.body(&digest).await.map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("{digest} is not in the store")))?;
    Ok(streamed(body, size))
}

/// An artifact's bytes as a response streamed from the store, with their length.
pub fn streamed(body: axum::body::Body, size: u64) -> Response {
    ([(header::CONTENT_TYPE, "application/octet-stream".to_string()), (header::CONTENT_LENGTH, size.to_string())], body).into_response()
}

/// `POST /v0/datasets/<name>/items`: stores the bytes as an item of the Dataset, labelled as it
/// declares, each dimension it omits the strictest (FS-154, FS-155), and records the import. The
/// body is stored as it arrives, whatever its size; one cut short stores nothing (FS-549).
async fn import(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(dataset): Path<String>, body: axum::body::Body) -> Result<Json<Value>> {
    // A deleted Dataset gains nothing until it is applied again (5.22).
    let (_, key) = crate::datasets::stored(&d, &dataset)?;
    let (declared, labels) = crate::labels::dataset(&d.db, &dataset).map_err(ApiError::not_found)?;
    let digest = d.store.put_stream(body).await.map_err(|e| match e {
        crate::store::Incoming::Cut(_) => ApiError::new(StatusCode::BAD_REQUEST, "cut-short", e.to_string()),
        crate::store::Incoming::Io(e) => ApiError::internal(e),
    })?;
    crate::labels::record(&d.db, &digest, &labels).map_err(ApiError::internal)?;
    let by = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    // `version` is the series version the import made, never the manifest's (7.1).
    let (n, version) = d.db.import(&key, declared, &digest, &by).map_err(ApiError::internal)?;
    d.log(format!("{dataset} version {version}: item {n} imported, {digest}"));
    Ok(Json(json!({"digest": digest, "dataset": dataset, "version": version, "item": n})))
}

/// `GET /v0/datasets/<name>`: the Dataset's series, oldest first, version 0 included with nothing
/// added (ARCHITECTURE.md, "Reading a Dataset").
async fn dataset(State(d): State<Arc<Drome>>, Path(name): Path<String>) -> Result<Json<Value>> {
    let (project, key) = crate::datasets::stored(&d, &name)?;
    let registered = d.db.versions_of("Dataset", &name).map_err(ApiError::internal)?.into_iter().next().map(|(_, _, at, _)| at);
    let mut versions = vec![json!({"version": 0, "added": [], "by": null, "at": registered})];
    let series = d.db.dataset_series(&key).map_err(ApiError::internal)?;
    let version = series.last().map(|s| s.version).unwrap_or(0);
    versions.extend(series.into_iter().map(|s| json!({"version": s.version, "added": s.added, "by": s.by, "at": s.at})));
    Ok(Json(json!({"name": name, "project": project, "version": version, "versions": versions})))
}

/// `GET /v0/datasets/<name>/versions/<v>`: every item version `v` holds, in order; 404 for a
/// version not yet made.
async fn dataset_version(State(d): State<Arc<Drome>>, Path((name, v)): Path<(String, u64)>) -> Result<Json<Value>> {
    let (_, key) = crate::datasets::stored(&d, &name)?;
    if v > d.db.dataset_version(&key).map_err(ApiError::internal)? {
        return Err(ApiError::not_found(format!("{name} has no version {v} yet")));
    }
    // Each item with its path and the item it supersedes (5.21, FS-629).
    let items: Vec<Value> = d
        .db
        .dataset_rows_at(&key, v)
        .map_err(ApiError::internal)?
        .into_iter()
        .map(|i| json!({"item": i.item, "digest": i.digest, "path": i.path, "supersedes": i.supersedes}))
        .collect();
    Ok(Json(json!({"name": name, "version": v, "items": items})))
}

/// `GET /v0/datasets/<name>/items/<n>`: the item's record: its digest, labels, the version that
/// added it and what made that version, and the item it supersedes. An erased item says so.
async fn dataset_item(State(d): State<Arc<Drome>>, Path((name, n)): Path<(String, u64)>) -> Result<Json<Value>> {
    let (_, key) = crate::datasets::stored(&d, &name)?;
    let item = d.db.dataset_item(&key, n).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("{name} holds no item {n}")))?;
    let labels = crate::labels::of(&d.db, &item.digest).map_err(ApiError::internal)?.map(|l| l.to_json());
    let mut out = json!({
        "item": item.item, "digest": item.digest, "labels": labels, "version": item.version, "by": item.by, "supersedes": item.supersedes,
        "path": item.path,
    });
    if crate::erasure::of_artifact(&d, &item.digest).map_err(ApiError::internal)?.is_some() {
        out["erased"] = json!(true);
    }
    Ok(Json(out))
}

/// `GET /v0/artifacts/<digest>/labels`: the artifact's three labels (FS-153).
/// The principals of `digest`'s labels whose readers leave `user` out, read by digest alone: for
/// each job that holds the bytes, its policy's readers decide (FS-709), and one that lets the
/// caller in is enough; what is private to a job that holds them, as before; bytes no job holds,
/// the owner's alone.
pub(crate) fn cut_for(d: &Drome, digest: &str, user: &str) -> std::result::Result<Vec<String>, String> {
    let Some(labels) = crate::labels::of(&d.db, digest)? else { return Ok(vec![]) };
    if labels.level != "private" {
        return Ok(vec![]);
    }
    // The owner reads whatever drome holds by digest, as for audit and erasure.
    let owner = crate::projects::is_owner(d, user);
    if owner {
        return Ok(vec![]);
    }
    let jobs = d.db.jobs_holding(digest).map_err(|e| e.to_string())?;
    let mut others = labels.clone();
    others.principals.retain(|p| !jobs.contains(p));
    if others.principals.is_empty() {
        return Ok(vec![]);
    }
    if jobs.is_empty() {
        return Ok(if owner { vec![] } else { others.principals.iter().cloned().collect() });
    }
    let mut cut = Vec::new();
    for job in &jobs {
        let Some(j) = d.db.job(job).map_err(|e| e.to_string())? else { continue };
        let policy = crate::runner::policy(d, &j.policy)?;
        let who = crate::questions::Who { owner, session: false };
        let here = crate::questions::cut_by(d.scheduling_agent.as_deref(), job, &policy.spec, &others, user, who);
        if here.is_empty() {
            return Ok(vec![]);
        }
        cut = here;
    }
    Ok(cut)
}

async fn labels(State(d): State<Arc<Drome>>, Path(digest): Path<String>) -> Result<Json<Value>> {
    let digest = crate::canon::read_digest(&digest).to_string();
    let labels = crate::labels::of(&d.db, &digest).map_err(ApiError::internal)?;
    let labels = labels.ok_or_else(|| ApiError::not_found(format!("no labelled artifact {digest}")))?;
    Ok(Json(labels.to_json()))
}

/// `GET /v0/artifacts/<digest>/lineage`: what published it, what that read, the candidates a fuse
/// chose it from and why each other lost, and what it superseded and why (ARCHITECTURE.md,
/// "Lineage"; FS-201, FS-202).
async fn lineage(State(d): State<Arc<Drome>>, Path(digest): Path<String>) -> Result<Json<Value>> {
    let digest = crate::canon::read_digest(&digest).to_string();
    let found = crate::lineage::of(&d, &digest).map_err(ApiError::internal)?;
    Ok(Json(found.ok_or_else(|| ApiError::not_found(format!("nothing published {digest}")))?))
}

/// The execution detail a call's catalogue entry references, from the host that holds it (FS-24).
async fn detail(State(d): State<Arc<Drome>>, Path((job, call)): Path<(String, String)>) -> Result<Response> {
    job_row(&d, &job)?;
    // Erased detail resolves to its erasure, and to no detail (FS-313).
    if let Some(e) = crate::erasure::of_detail(&d, &job, &call).map_err(ApiError::internal)? {
        return Ok(erased(&e, &format!("the detail of {call}")));
    }
    let entry = d.db.catalogue(&job, &call).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("{call} has no catalogue entry")))?;
    if d.seams.host_unavailable(&entry.host) {
        return Err(ApiError::new(StatusCode::SERVICE_UNAVAILABLE, "host-unavailable", format!("the detail of {call} is on {}, which is unavailable", entry.host)));
    }
    if entry.host != d.host && !d.details.holds(&entry.host) {
        return Err(ApiError::not_found(format!("the detail of {call} is on {}, which this drome cannot reach", entry.host)));
    }
    let data = d
        .details
        .read(&entry.reference)
        .map_err(ApiError::internal)?
        .ok_or_else(|| ApiError::not_found(format!("the detail of {call} is missing on {}", entry.host)))?;
    Ok(bytes(data))
}

// --- erasure and release (ARCHITECTURE.md, "drome's API, from area 6.5")

/// What a reference to something an erasure removed answers: 410, with the erasure.
fn erased(e: &crate::db::ErasureRow, what: &str) -> Response {
    let reason = format!("{what} was erased by erasure {} of {}", e.id, e.principal);
    (StatusCode::GONE, Json(json!({"error": "erased", "reasons": [reason], "erased": crate::erasure::resolved(e)}))).into_response()
}

/// `POST /v0/erasures` with `{"principal"}`: the owner's alone (FS-317); anyone else is refused
/// and nothing is erased. The answer is the erasure.
async fn erase(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, body: Bytes) -> Result<Json<Value>> {
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    if !crate::projects::is_owner(&d, &user) {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "refused", format!("not-the-owner: {user} is not the owner, who alone erases (FS-317)"))
            .with("reason", "not-the-owner"));
    }
    let b: Value = serde_json::from_slice(&body).unwrap_or(Value::Null);
    let Some(principal) = b["principal"].as_str().filter(|p| !p.is_empty()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "an erasure names the principal: {\"principal\"}"));
    };
    let e = crate::erasure::erase(&d, principal, &user).map_err(ApiError::internal)?;
    // An open question whose text it took expires at once (OQ-22).
    crate::questions::expire_erased(&d).await;
    // Each message whose copy it took is erased at its conversation's agora too (10.10, FS-830).
    let taken: Vec<String> = e.reached["artifacts"].as_array().into_iter().flatten().filter_map(|v| v.as_str().map(str::to_string)).collect();
    crate::conversations::erase_at_agoras(&d, &taken).await;
    Ok(Json(serde_json::to_value(e).map_err(ApiError::internal)?))
}

/// `GET /v0/erasures`: every erasure, oldest first.
async fn erasures(State(d): State<Arc<Drome>>) -> Result<Json<Value>> {
    Ok(Json(json!({"erasures": d.db.erasures().map_err(ApiError::internal)?})))
}

/// `GET /v0/erasures/<id>`: one erasure, with what it reached and what it has yet to.
async fn erasure(State(d): State<Arc<Drome>>, Path(id): Path<String>) -> Result<Json<Value>> {
    let found = id.parse::<i64>().ok().map(|id| d.db.erasure(id)).transpose().map_err(ApiError::internal)?.flatten();
    let e = found.ok_or_else(|| ApiError::not_found(format!("no erasure {id}")))?;
    Ok(Json(serde_json::to_value(e).map_err(ApiError::internal)?))
}

#[derive(serde::Deserialize)]
struct Principal {
    principal: Option<String>,
}

/// `GET /v0/releases?principal=<p>`: every delivered result whose lineage reaches `p` (FS-318),
/// read by the owner and by the people the owner's policy lists as `p`'s readers.
async fn releases(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Query(q): Query<Principal>) -> Result<Json<Value>> {
    let Some(principal) = q.principal.filter(|p| !p.is_empty()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "a release query names the principal: ?principal=<p>"));
    };
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let owner_policy = crate::projects::owner_policy(&d).map_err(ApiError::internal)?;
    let reader = owner_policy["readers"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|r| r["principal"] == principal.as_str())
        .any(|r| r["people"].as_array().into_iter().flatten().any(|x| x.as_str() == Some(user.as_str())));
    if !crate::projects::is_owner(&d, &user) && !reader {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "labels", format!("{user} may not read what was released from the data of {principal}"))
            .with("principals", json!([principal])));
    }
    let releases = crate::erasure::releases(&d, &principal).map_err(ApiError::internal)?;
    Ok(Json(json!({"principal": principal, "releases": releases})))
}

/// The model request of `call` as drome sent it, byte for byte, rebuilt from the log and the
/// store: its intent names the request's bytes as its arguments (FS-62). With `upstream=<n>`, for
/// a call on Claude Code's wire, the n-th request Anthropic received, its credentials redacted, as
/// its `upstream` record names it (1.11).
async fn rebuild(State(d): State<Arc<Drome>>, Path((job, call)): Path<(String, String)>, Query(q): Query<Upstream>) -> Result<Response> {
    job_row(&d, &job)?;
    let row = d.db.call(&job, &call).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("no call {call} in {job}")))?;
    if row.target_kind != "model" {
        return Err(ApiError::new(StatusCode::CONFLICT, "not-a-model-request", format!("{call} is a call to a tool, not a model request")));
    }
    if let Some(n) = q.upstream {
        let n: u64 = n.parse().map_err(|_| ApiError::new(StatusCode::BAD_REQUEST, "malformed", "upstream is a number, from 1"))?;
        let records = d.db.records_where(&job, crate::claude_code::UPSTREAM, "call", &call).map_err(ApiError::internal)?;
        let digest = records
            .iter()
            .find(|(_, _, b)| b["n"].as_u64() == Some(n))
            .and_then(|(_, _, b)| b["request"].as_str().map(str::to_string))
            .ok_or_else(|| ApiError::not_found(format!("{call} has no request {n} to Anthropic")))?;
        let data = d.store.get(&digest).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("request {n} of {call} is not in the store")))?;
        return Ok(bytes(data));
    }
    let data = d
        .store
        .get(&row.arguments)
        .map_err(ApiError::internal)?
        .ok_or_else(|| ApiError::not_found(format!("the request of {call} is not in the store")))?;
    Ok(bytes(data))
}

// --- responses (ARCHITECTURE.md, "Answering an approval", "Who answers", "drome's API, from area 4.8")

#[derive(serde::Deserialize)]
struct Upstream {
    upstream: Option<String>,
}

/// Whose a response is, from its `as` and the surface it came by (4.8, FS-524): `owner` or
/// `session` as named; absent, the session's through the MCP server and the owner's otherwise, as a
/// post's (FS-474); anything else none, refused `bad-as`.
fn responder(as_: &Value, surface: &str) -> Option<&'static str> {
    match as_ {
        Value::Null if surface == "mcp" => Some(crate::requests::SESSION),
        Value::Null => Some(crate::requests::OWNER),
        Value::String(a) if a == crate::requests::OWNER => Some(crate::requests::OWNER),
        Value::String(a) if a == crate::requests::SESSION => Some(crate::requests::SESSION),
        _ => None,
    }
}

/// Who is responding to `q` as `user`, as `as_`, if they may (ARCHITECTURE.md, "Who answers",
/// "Responding"). As the session: the owner's credentials, for a request whose current offer is
/// the session's, refused `reserved-for-person` for a question that is not a request and
/// `not-offered` for a request offered to the owner (FS-524). As the owner: for a registration the
/// owner alone (FS-326); for a request the owner, or a person the policy names as an approver; for
/// any other question one of those people, or the scheduling agent while it is offered it (FS-217,
/// FS-218).
fn respondent(d: &Drome, policy: &crate::runner::Policy, q: &crate::db::QuestionRow, user: &str, as_: &str) -> Result<crate::records::AnsweredBy> {
    let person = |user: &str| crate::records::AnsweredBy { kind: crate::questions::PERSON.into(), identity: user.into() };
    // A Check's question to a person is routed and answered as a request is (7.9, FS-715), and so
    // is one about a unit that stands at its memory limit (7.13, FS-738).
    let request = q.raised_by == crate::requests::REQUEST || q.raised_by == crate::cases::RAISED_BY || q.raised_by == crate::unit_memory::RAISED_BY;
    if as_ == crate::requests::SESSION {
        if !crate::projects::is_owner(d, user) {
            return Err(ApiError::new(StatusCode::FORBIDDEN, "not-an-answerer", format!("{user} is not the owner: the session responds with the owner's credentials")));
        }
        if !request {
            return Err(ApiError::new(StatusCode::FORBIDDEN, "reserved-for-person", format!("{} is no request: only a person responds to it, not the session", q.question)));
        }
        if q.at() != Some(crate::requests::SESSION) {
            return Err(ApiError::new(StatusCode::FORBIDDEN, "not-offered", format!("{} is not offered to the session: the owner responds to it", q.question)));
        }
        return Ok(crate::records::AnsweredBy { kind: crate::requests::SESSION.into(), identity: user.into() });
    }
    // A registration is answered by the owner alone, whoever else the policy names (FS-326).
    if crate::registrations::is_registration(q) {
        if !crate::projects::is_owner(d, user) {
            return Err(ApiError::new(StatusCode::FORBIDDEN, "refused", format!("not-the-owner: {} is a registration, which only the owner adopts, and {user} is not the owner", q.question)));
        }
        return Ok(person(user));
    }
    if request {
        if crate::projects::is_owner(d, user) || policy.approvers().iter().any(|a| a == user) {
            return Ok(person(user));
        }
        return Err(ApiError::new(StatusCode::FORBIDDEN, "not-an-answerer", format!("{user} is neither the owner nor one of the people the policy's approvers name")));
    }
    crate::questions::answerer(d.scheduling_agent.as_deref(), &policy.approvers(), q, user).map_err(refusal)
}

/// The form of a response that came whole (FS-525): refused 413 `response-too-long` past the spill
/// limit of the project's policy, over its UTF-8 bytes, as a post is (FS-407); and for a request
/// with `expects`, 422 `bad-response` when it does not parse as JSON or does not validate.
fn response_form(d: &Drome, job: &str, q: &crate::db::QuestionRow, response: &Value) -> Result<()> {
    let bytes = match response {
        Value::String(t) => t.len(),
        Value::Null => 0,
        other => crate::canon::to_vec(other).len(),
    };
    let project = crate::runner::project_of(d, job);
    if let Some(limit) = crate::conversations::people_limit(d, &project).map_err(ApiError::internal)?.filter(|l| bytes > *l) {
        return Err(ApiError::new(
            StatusCode::PAYLOAD_TOO_LARGE,
            "response-too-long",
            format!("the response is {bytes} bytes, longer than the spill limit of {limit} bytes"),
        )
        .with("bytes", bytes)
        .with("limit", limit));
    }
    // A unit at its memory limit is answered wait or end, and nothing else (7.13, FS-739).
    if q.raised_by == crate::unit_memory::RAISED_BY && crate::unit_memory::option_of(response).is_none() {
        return Err(ApiError::new(StatusCode::UNPROCESSABLE_ENTITY, "bad-response", format!("{} is answered wait or end, not {response}", q.question)));
    }
    if q.raised_by == crate::requests::REQUEST || q.raised_by == crate::cases::RAISED_BY {
        let record = crate::questions::record_of(d, job, &q.question).map_err(ApiError::internal)?.unwrap_or(Value::Null);
        if let Some(expects) = record.get("expects").filter(|e| !e.is_null()) {
            if let Err(detail) = crate::requests::validate(expects, response) {
                return Err(ApiError::new(StatusCode::UNPROCESSABLE_ENTITY, "bad-response", format!("the response does not meet the request's expects: {detail}"))
                    .with("detail", detail));
            }
        }
    }
    Ok(())
}

/// `POST /v0/jobs/<job>/questions/<question>/response` `{"response", "note"?, "as"?}`: a response
/// to a question, `answer` until area 4.8 (FS-523). Its refusals, in order, each recording
/// nothing: 400 `bad-as`; 409 `not-current`; 409 `answered` (or how the job ended); 403 for whom
/// may not respond (`respondent`); 413 `response-too-long`; 422 `bad-response`.
async fn response(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path((job, question)): Path<(String, String)>,
    request: axum::extract::Request,
) -> Result<Response> {
    let surface = surface_of(request.headers());
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let found = (|| -> Result<(crate::db::JobRow, crate::db::QuestionRow)> {
        let j = job_row(&d, &job)?;
        let q = d
            .db
            .question(&job, &question)
            .map_err(ApiError::internal)?
            .ok_or_else(|| ApiError::not_found(format!("no question {question} in {job}")))?;
        Ok((j, q))
    })();
    let body = request.into_body();
    // A refusal is answered once the whole request is read, as every answer is (`read_whole_body`).
    let (j, q) = found?;
    // The body is read to its end by a task of its own, so that an answer cut off mid-body is
    // still recorded, as an answer of kind `error`: for an approval and a declassification, which
    // anything but an allow denies. Any other question is answered with text, and only an answer
    // that arrived whole counts (ARCHITECTURE.md, "Questions, until area 4.2").
    let cut_off_counts = q.raised_by == "approval" || q.raised_by == crate::labels::DECLASSIFY || crate::registrations::is_registration(&q);
    let (fire, sent) = tokio::sync::oneshot::channel();
    let task = tokio::spawn(async move {
        let came = match axum::body::to_bytes(body, 1 << 20).await {
            Ok(b) => Came::Whole(b.to_vec()),
            Err(e) if cut_off_counts => Came::CutOff(e.to_string()),
            Err(e) => return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("the response did not arrive whole: {e}"))),
        };
        let doc = match &came {
            Came::Whole(b) => serde_json::from_slice::<Value>(b).ok(),
            Came::CutOff(_) => None,
        };
        let as_ = doc.as_ref().and_then(|v| v.get("as")).cloned().unwrap_or(Value::Null);
        let Some(as_) = responder(&as_, surface) else {
            return Err(ApiError::new(StatusCode::BAD_REQUEST, "bad-as", format!("a response's as is owner or session, not {as_}")));
        };
        // A response is addressed to the attempt that raised its question, and is refused once a
        // later attempt of that attempt's branch has started, before anything else is said of it
        // (FS-208; ARCHITECTURE.md, "The fence").
        if let Some(current) = q.attempt.as_deref().map(|a| later_in_branch(&d, &job, &q.node, a)).transpose()?.flatten() {
            let addressed = q.attempt.clone().unwrap_or_default();
            return Err(ApiError::new(
                StatusCode::CONFLICT,
                "not-current",
                format!("{question} was raised by {addressed}, and {current} has started in its branch since"),
            )
            .with("attempt", addressed)
            .with("current", current));
        }
        if !q.open {
            return Err(closed(&q));
        }
        if let Some(how) = crate::cancellation::ended_as(&d, &job) {
            return Err(job_ended(&q, how));
        }
        let policy = crate::runner::policy(&d, &j.policy).map_err(ApiError::internal)?;
        let by = respondent(&d, &policy, &q, &user, as_)?;
        let mut given = crate::approval::Given::from_api(&came, by, surface);
        if matches!(came, Came::Whole(_)) {
            response_form(&d, &job, &q, &given.answer)?;
        }
        let kind = given.by.kind.clone();
        // The session's response, read under the job's policy as it now stands (4.10, FS-705).
        if kind == crate::requests::SESSION {
            given.trusted_by = crate::requests::trusted_by(&d, &job).map_err(ApiError::internal)?;
        }
        let recorded = {
            let _routing = d.routing.lock().await;
            // Answered meanwhile, or no longer offered to the scheduling agent or the session:
            // refused as then.
            let now = d.db.question(&job, &q.question).map_err(ApiError::internal)?.unwrap_or_else(|| q.clone());
            if !now.open {
                return Err(closed(&now));
            }
            if let Some(how) = crate::cancellation::ended_as(&d, &job) {
                return Err(job_ended(&now, how));
            }
            if kind == crate::questions::SCHEDULER && now.at() != Some(crate::questions::SCHEDULER) {
                return Err(ApiError::new(StatusCode::FORBIDDEN, "not-an-answerer", format!("{} is no longer offered to the scheduling agent", q.question)));
            }
            if kind == crate::requests::SESSION && now.at() != Some(crate::requests::SESSION) {
                return Err(ApiError::new(StatusCode::FORBIDDEN, "not-offered", format!("{} is no longer offered to the session: the owner responds to it", q.question)));
            }
            given.after = Some(sent);
            crate::approval::given(&d, &job, &now, given).await
        };
        recorded.map_err(ApiError::internal)?;
        // A response from a person ends the route: a resolver still running is stopped, and its
        // output ignored.
        if kind == crate::questions::PERSON {
            crate::questions::stop_resolvers(&d, &job, &q.question).await;
        }
        Ok(answered_response(json!({"question": question, "answered": true}), fire))
    });
    match task.await {
        Ok(r) => r,
        Err(e) => Err(ApiError::internal(e)),
    }
}

/// Fires its sender when dropped.
struct Fire(Option<tokio::sync::oneshot::Sender<()>>);

impl Drop for Fire {
    fn drop(&mut self) {
        if let Some(tx) = self.0.take() {
            let _ = tx.send(());
        }
    }
}

/// The answer's response, whose body fires `fire` once it has been handed to the connection
/// whole: what an allow makes waits for it, so a stop there never cuts the response off.
fn answered_response(body: Value, fire: tokio::sync::oneshot::Sender<()>) -> Response {
    let bytes = axum::body::Bytes::from(serde_json::to_vec(&body).expect("JSON serialises"));
    let stream = futures_util::stream::unfold((Some(bytes), Fire(Some(fire))), |(next, fire)| async move {
        next.map(|b| (Ok::<_, std::convert::Infallible>(b), (None, fire)))
    });
    ([(header::CONTENT_TYPE, "application/json")], axum::body::Body::from_stream(stream)).into_response()
}

/// The refusal of an answer to a question that takes none: answered already, or expired, since
/// after its deadline a question takes no answer (ARCHITECTURE.md, "Expiry").
fn closed(q: &crate::db::QuestionRow) -> ApiError {
    if let Some(seq) = q.closed.as_deref().and_then(|c| c.strip_prefix(crate::db::REAPPLIED_PREFIX)) {
        return ApiError::new(
            StatusCode::CONFLICT,
            crate::cancellation::CANCELLED,
            format!("{} was closed when the re-application recorded at seq {seq} cancelled its node, and takes no answer", q.question),
        );
    }
    if let Some(how) = q.closed.as_deref().filter(|c| ENDINGS.contains(c)) {
        return job_ended(q, how);
    }
    if q.expired {
        return ApiError::new(StatusCode::CONFLICT, "expired", format!("{} expired unanswered, and takes no answer", q.question));
    }
    ApiError::new(StatusCode::CONFLICT, "answered", format!("{} is answered already", q.question))
}

/// How a job ends, each the reason its questions' `closed` records give (FS-436).
const ENDINGS: [&str; 4] = [crate::cancellation::CANCELLED, "abandoned", "failed", "discharged"];

/// An answer to a question of a job that has ended, refused 409 with how it ended: its end closed
/// the question, or is closing it (FS-436, issues #129 and #146).
fn job_ended(q: &crate::db::QuestionRow, how: &str) -> ApiError {
    let (code, reason): (&'static str, String) = match how {
        "abandoned" => ("abandoned", format!("{} was closed when its job was abandoned, and takes no answer", q.question)),
        "failed" => ("failed", format!("{} was closed when its job failed, and takes no answer", q.question)),
        "discharged" => ("discharged", format!("{} was closed when its job was discharged, and takes no answer", q.question)),
        _ => ("cancelled", format!("{} was closed with its job's cancellation, and takes no answer", q.question)),
    };
    ApiError::new(StatusCode::CONFLICT, code, reason)
}

fn refusal((status, error, reason): crate::questions::Refusal) -> ApiError {
    ApiError::new(status, error, reason)
}

/// `POST /v0/jobs/<job>/questions/<question>/pass`: the scheduling agent passes a question offered
/// to it, which goes on along its route at once (FS-213). Anyone else is refused `not-offered`.
async fn pass(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path((job, question)): Path<(String, String)>,
    _body: Bytes,
) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    let q = d.db.question(&job, &question).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("no question {question} in {job}")))?;
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    crate::questions::pass(&d, &job, &q, &user).await.map_err(refusal)?;
    Ok(Json(json!({"question": question, "passed": true})))
}

/// `GET /v0/jobs/<job>/questions/<question>`: the question as its record holds it, with its labels,
/// the offers so far and where on its route it is; refused to a caller not allowed every principal
/// it is private to (FS-221).
async fn question(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path((job, question)): Path<(String, String)>) -> Result<Json<Value>> {
    let j = job_row(&d, &job)?;
    let q = d.db.question(&job, &question).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("no question {question} in {job}")))?;
    let view = crate::questions::view(&d, &job, &q).map_err(ApiError::internal)?;
    let labels = crate::questions::labels_of(&view);
    let policy = crate::runner::policy(&d, &j.policy).map_err(ApiError::internal)?;
    let user = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let who = crate::questions::Who { owner: crate::projects::is_owner(&d, &user), session: false };
    if !crate::questions::cut_by(d.scheduling_agent.as_deref(), &job, &policy.spec, &labels, &user, who).is_empty() {
        return Err(ApiError::new(StatusCode::FORBIDDEN, "labels", format!("{user} may not read what {question} is private to"))
            .with("principals", crate::questions::principals(&labels)));
    }
    Ok(Json(view))
}

/// The latest attempt of `attempt`'s branch of `node`, if one has started after it.
fn later_in_branch(d: &Drome, job: &str, node: &str, attempt: &str) -> Result<Option<String>> {
    let rows = d.db.attempts(job, node).map_err(ApiError::internal)?;
    let Some(at) = rows.iter().position(|r| r.attempt == attempt) else { return Ok(None) };
    let branch = rows[at].branch;
    Ok(rows[at + 1..].iter().filter(|r| r.branch == branch).next_back().map(|r| r.attempt.clone()))
}

// --- runners (ARCHITECTURE.md, "Runners and runner control")

/// `POST /v0/runners`: starts `count` runners reserved for the next job admitted under the
/// manifest name `job`, which claim nothing until released.
async fn start_runners(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let (Some(job), Some(count)) = (b["job"].as_str(), b["count"].as_u64().filter(|c| *c >= 1)) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "start_runners needs job, a manifest name, and count, at least 1"));
    };
    let runners = d.runners.lock().unwrap().reserve(job, count);
    d.log(format!("runners {} reserved for the next job {job}", runners.join(", ")));
    Ok(Json(json!({"runners": runners})))
}

/// `POST /v0/runners/release`: releases the runners reserved for the job, by its id, together.
async fn release_runners(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(job) = b["job"].as_str() else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "release_runners needs job, a job's id"));
    };
    job_row(&d, job)?;
    let released = crate::claims::release(&d, job);
    d.log(format!("{job}: {released} runners released"));
    Ok(Json(json!({"released": released})))
}

// --- re-deriving a node (ARCHITECTURE.md, "Re-deriving a node")

/// `POST /v0/jobs/<job>/nodes/<node>/rederive`: one new attempt of a derivation node whose output
/// is published. Its new output is a new artifact; the earlier one stays resolvable (FS-126).
async fn rederive(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path((job, node)): Path<(String, String)>,
    _body: Bytes,
) -> Result<Json<Value>> {
    let j = job_row(&d, &job)?;
    let n = d.db.node(&job, &node).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("no node {node} in {job}")))?;
    if n.kind != "derivation" {
        return Err(ApiError::new(
            StatusCode::CONFLICT,
            "not-a-derivation",
            format!("{node} is an effect node: a new attempt could repeat its acts"),
        ));
    }
    if d.db.seq_of(&job, Publication::KIND, "node", &node).map_err(ApiError::internal)?.is_none() {
        return Err(ApiError::new(StatusCode::CONFLICT, "not-published", format!("{node} has published no output to re-derive")));
    }
    if j.cancelled || n.state != "success" {
        return Err(ApiError::new(StatusCode::CONFLICT, "not-settled", format!("{node} is {}, not done with its last attempt", n.state)));
    }
    let last = d.db.attempts(&job, &node).map_err(ApiError::internal)?.last().map(|a| a.attempt.clone());
    let by = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let start = crate::runner::Start { by: Some(by), replaces: last, kind: Some("rederive"), ..Default::default() };
    let (d2, job2, node2) = (d.clone(), job.clone(), node.clone());
    tokio::spawn(async move { crate::runner::start_node(&d2, &job2, &node2, start).await });
    Ok(Json(json!({"job": job, "node": node, "rederived": true})))
}

/// Cancels a node and every node created below it, stopping their units (FS-238).
async fn cancel_node(
    State(d): State<Arc<Drome>>,
    ConnectInfo(peer): ConnectInfo<Peer>,
    Path((job, node)): Path<(String, String)>,
    _body: Bytes,
) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    d.db.node(&job, &node).map_err(ApiError::internal)?.ok_or_else(|| ApiError::not_found(format!("no node {node} in {job}")))?;
    let by = peer.uid.map(user_name).unwrap_or_else(|| "unknown".into());
    let cancelled = crate::growth::cancel(&d, &job, &node, &by).await.map_err(ApiError::internal)?;
    Ok(Json(json!({"job": job, "node": node, "cancelled": cancelled})))
}

// --- units (ARCHITECTURE.md, "Units")

/// Every unit drome started for the job, with its state as containerd reports it.
async fn units(State(d): State<Arc<Drome>>, Path(job): Path<String>) -> Result<Json<Value>> {
    job_row(&d, &job)?;
    let mine: Vec<crate::runner::UnitInfo> = d.units.lock().unwrap().iter().filter(|u| u.job == job).cloned().collect();
    let mut out = Vec::new();
    for u in mine {
        let state = d.ctrd.unit_state(&u.unit).await.map_err(ApiError::internal)?;
        out.push(json!({"unit": u.unit, "attempt": u.attempt, "role": u.role, "image": u.image, "state": state}));
    }
    Ok(Json(json!({"units": out})))
}

/// Kills a unit's task, as if it had died (FS-46, FS-119).
async fn kill_unit(State(d): State<Arc<Drome>>, Path(unit): Path<String>, _body: Bytes) -> Result<Json<Value>> {
    if !d.units.lock().unwrap().iter().any(|u| u.unit == unit) {
        return Err(ApiError::not_found(format!("no unit {unit}")));
    }
    // Killed from outside: its attempt stalls, it does not fail (FS-119).
    d.killed.lock().unwrap().insert(unit.clone());
    d.ctrd.kill(&unit).await.map_err(|e| ApiError::new(StatusCode::CONFLICT, "not-running", e))?;
    d.log(format!("unit {unit} killed through the API"));
    Ok(Json(json!({"unit": unit, "killed": true})))
}

// --- seams

#[cfg(feature = "test-seams")]
fn seam_routes(r: Router<Arc<Drome>>) -> Router<Arc<Drome>> {
    r.route("/v0/seams/crash-point", post(crash_point))
        .route("/v0/seams/refuse-appends", post(refuse_appends))
        .route("/v0/seams/runtime-profile", post(runtime_profile))
        .route("/v0/seams/unit-start", post(unit_start))
        .route("/v0/seams/hold-check", post(hold_check))
        .route("/v0/seams/hold-attempt", post(hold_attempt))
        .route("/v0/seams/hold-acceptance", post(hold_acceptance))
        .route("/v0/seams/set-clock", post(set_clock))
        .route("/v0/seams/stop-renewals", post(stop_renewals))
        .route("/v0/seams/host-unavailable", post(host_unavailable))
        .route("/v0/seams/redeliver", post(redeliver))
        .route("/v0/seams/hold-request", post(hold_request))
        .route("/v0/seams/hold-unit", post(hold_unit))
        .route("/v0/seams/host-oom-kill", post(host_oom_kill))
        .route("/v0/seams/unit-memory", post(unit_memory))
        .route("/v0/seams/claude-code-upstream", post(claude_code_upstream))
        .route("/v0/seams/delay-cleanup", post(delay_cleanup))
        .route("/v0/seams/delay-removal", post(delay_removal))
        .route("/v0/seams/task-delete-fails", post(task_delete_fails))
        .route("/v0/seams/{operation}", post(|Path(op): Path<String>| async move { ApiError::not_found(format!("no seam {op}")) }))
}

/// A release build refuses every seam, and appends nothing (FS-341).
#[cfg(not(feature = "test-seams"))]
fn seam_routes(r: Router<Arc<Drome>>) -> Router<Arc<Drome>> {
    r.route("/v0/seams/{operation}", post(seam_refused))
}

#[cfg(not(feature = "test-seams"))]
async fn seam_refused(Path(operation): Path<String>, _body: Bytes) -> Response {
    (StatusCode::FORBIDDEN, Json(json!({"error": "seam-refused", "operation": operation}))).into_response()
}

#[cfg(feature = "test-seams")]
async fn crash_point(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let text = |k: &str| b[k].as_str().map(str::to_string);
    // A stop during the unpack of the node's image for its unit (FS-560).
    if b["unpack"].as_bool() == Some(true) {
        let (Some(job), Some(node)) = (text("job"), text("node")) else {
            return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "crash_point with unpack needs job and node"));
        };
        // With `hold`, drome does not exit: the unpack stays there, and drome alive (FS-865).
        let point = if b["hold"].as_bool() == Some(true) { crate::seams::Point::UnpackHeld } else { crate::seams::Point::Unpack };
        let arm = crate::seams::Arm { job, node, target: String::new(), point, nth: 1, after_chunks: None };
        d.log(format!("seam: armed {arm:?}"));
        d.seams.arm(arm);
        return Ok(Json(json!({"armed": true})));
    }
    // A stop just after step n of publishing the node's output (ARCHITECTURE.md, "Publishing,
    // and stopping in the middle of it").
    if let Some(step) = b["publication_step"].as_u64() {
        let (Some(job), Some(node), 1..=3) = (text("job"), text("node"), step) else {
            return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "crash_point needs job, node and a publication_step 1 to 3"));
        };
        let arm = crate::seams::Arm { job, node, target: String::new(), point: crate::seams::Point::Publication(step as u8), nth: 1, after_chunks: None };
        d.log(format!("seam: armed {arm:?}"));
        d.seams.arm(arm);
        return Ok(Json(json!({"armed": true})));
    }
    let point = b["point"].as_str().and_then(crate::seams::Point::parse);
    let (Some(job), Some(node), Some(target), Some(point)) = (text("job"), text("node"), text("target"), point) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "crash_point needs job, node, target and a point P1 to P4, or a publication_step"));
    };
    let arm = crate::seams::Arm { job, node, target, point, nth: b["nth"].as_u64().unwrap_or(1), after_chunks: b["after_chunks"].as_u64() };
    d.log(format!("seam: armed {arm:?}"));
    d.seams.arm(arm);
    Ok(Json(json!({"armed": true})))
}

#[cfg(feature = "test-seams")]
async fn refuse_appends(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let job = b["job"].as_str().unwrap_or_default();
    job_row(&d, job)?;
    d.db.refuse_appends(job);
    d.log(format!("seam: the log of {job} refuses appends"));
    Ok(Json(json!({"refusing": true})))
}

/// The seam "Removals" (fixes-21, FS-977): from now on each attempt's clean-up waits `seconds`
/// before it does anything.
#[cfg(feature = "test-seams")]
async fn delay_cleanup(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(seconds) = b["seconds"].as_f64().filter(|s| *s >= 0.0) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "delay_cleanup needs seconds, 0 or more"));
    };
    d.seams.delay_cleanup(seconds);
    d.log(format!("seam: each attempt's clean-up is delayed by {seconds} s"));
    Ok(Json(json!({"seconds": seconds})))
}

/// The seam "Removals" (FS-979): from now on each removal of a unit, once begun, waits `seconds`
/// before it asks containerd for anything.
#[cfg(feature = "test-seams")]
async fn delay_removal(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(seconds) = b["seconds"].as_f64().filter(|s| *s >= 0.0) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "delay_removal needs seconds, 0 or more"));
    };
    d.seams.delay_removal(seconds);
    d.log(format!("seam: each unit's removal is delayed by {seconds} s"));
    Ok(Json(json!({"seconds": seconds})))
}

/// The seam "Removals" (FS-980): from now on the first `count` deletions of each unit's task fail
/// with `ttrpc: closed`, `when` `before` containerd is asked or `after` it has deleted the task.
#[cfg(feature = "test-seams")]
async fn task_delete_fails(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    use crate::containerd::DeleteFault;
    let when = match b["when"].as_str() {
        Some("before") => DeleteFault::Before,
        Some("after") => DeleteFault::After,
        _ => return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "task_delete_fails needs when, before or after")),
    };
    let Some(count) = b["count"].as_u64() else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "task_delete_fails needs count"));
    };
    d.seams.task_delete_fails(count, when);
    d.log(format!("seam: the first {count} deletions of each unit's task fail with ttrpc: closed, {when:?}"));
    Ok(Json(json!({"count": count, "when": b["when"]})))
}

/// Makes the next `count` units drome starts fail to start, as if the runtime had refused them
/// (FS-92).
#[cfg(feature = "test-seams")]
async fn unit_start(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let count = b["count"].as_u64().unwrap_or(1);
    d.seams.unit_start_fails(count);
    d.log(format!("seam: the next {count} units fail to start"));
    Ok(Json(json!({"failing": count})))
}

/// Holds the checking of a node's next output after publication step 1, or releases it
/// (FS-130). The job is named by its id.
#[cfg(feature = "test-seams")]
async fn hold_check(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let (Some(job), Some(node)) = (b["job"].as_str(), b["node"].as_str()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "hold_check needs job and node"));
    };
    job_row(&d, job)?;
    if b["release"].as_bool().unwrap_or(false) {
        d.seams.release_check(job, node);
        d.log(format!("seam: the checking of {job}/{node} is released"));
        return Ok(Json(json!({"held": false})));
    }
    d.seams.hold_check(job, node);
    d.log(format!("seam: the checking of the next output of {job}/{node} is held"));
    Ok(Json(json!({"held": true})))
}

/// Holds a node's attempts at their output, running, or releases them (FS-135). The job is named
/// by its id.
#[cfg(feature = "test-seams")]
async fn hold_attempt(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let (Some(job), Some(node)) = (b["job"].as_str(), b["node"].as_str()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "hold_attempt needs job and node"));
    };
    job_row(&d, job)?;
    // Only one branch's attempts, if it names one (3.1).
    let branch = b["branch"].as_u64();
    let which = branch.map(|b| format!(", branch {b},")).unwrap_or_default();
    if b["release"].as_bool().unwrap_or(false) {
        d.seams.release_attempt(job, node, branch);
        d.log(format!("seam: the attempts of {job}/{node}{which} are released at their output"));
        return Ok(Json(json!({"held": false})));
    }
    d.seams.hold_attempt(job, node, branch);
    d.log(format!("seam: the attempts of {job}/{node}{which} are held at their output"));
    Ok(Json(json!({"held": true})))
}

/// Holds the acceptance decision of every job of a manifest name, or releases it (ARCHITECTURE.md,
/// "Holding the contract's decision, a seam"). The hold is stored with drome's state, so it is
/// armed before the job is applied and kept across a restart, and a release lets what was held be
/// decided, in order.
#[cfg(feature = "test-seams")]
async fn hold_acceptance(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(name) = b["job"].as_str() else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "hold_acceptance needs job, a job's manifest name"));
    };
    if b["release"].as_bool().unwrap_or(false) {
        let held = d.db.release_acceptance(name).map_err(ApiError::internal)?;
        d.log(format!("seam: the acceptance decision of {name} is released"));
        let (d2, name2) = (d.clone(), name.to_string());
        tokio::spawn(async move { crate::acceptance::release(&d2, &name2).await });
        return Ok(Json(json!({"held": false, "was": held})));
    }
    d.db.hold_acceptance(name).map_err(ApiError::internal)?;
    d.log(format!("seam: the acceptance decision of {name} is held"));
    Ok(Json(json!({"held": true})))
}

/// Holds a node's running attempt before its `n`th step request is assembled, or releases it
/// (ARCHITECTURE.md, "The seam area 9.1 adds"). The job is named by its manifest name, so that the
/// hold is armed before the job is applied.
#[cfg(feature = "test-seams")]
async fn hold_request(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let (Some(job), Some(node), Some(n)) = (b["job"].as_str(), b["node"].as_str(), b["n"].as_u64().filter(|n| *n >= 1)) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "hold_request needs job, a manifest name, node and n, from 1"));
    };
    if b["release"].as_bool().unwrap_or(false) {
        d.seams.release_request(job, node, n);
        d.log(format!("seam: {job}/{node} goes on to its step request {n}"));
        return Ok(Json(json!({"held": false})));
    }
    d.seams.hold_request(job, node, n);
    d.log(format!("seam: {job}/{node} is held before its step request {n}"));
    Ok(Json(json!({"held": true})))
}

/// Puts `baseUrl` in place of Anthropic for Claude Code's wire, for this drome: the pass-through
/// forwards there, and a let-through tunnel goes to its host and port (1.11).
#[cfg(feature = "test-seams")]
async fn claude_code_upstream(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(base) = b["baseUrl"].as_str().filter(|u| u.starts_with("http://") || u.starts_with("https://")) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "claude_code_upstream needs baseUrl, an http or https URL"));
    };
    d.claude_code.set_upstream(Some(base.to_string()));
    d.log(format!("seam: Claude Code's wire forwards to {base} in place of Anthropic"));
    Ok(Json(json!({"baseUrl": base})))
}

/// Holds the unit that runs a Check on a node's next output between the creation of its task and
/// its start, until released or drome stops; or releases it (ARCHITECTURE.md, "The seam fixes-3
/// adds"). The job is named by its manifest name, so that the hold is armed before the job is
/// applied.
#[cfg(feature = "test-seams")]
async fn hold_unit(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let (Some(job), Some(node), Some(check)) = (b["job"].as_str(), b["node"].as_str(), b["check"].as_str()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "hold_unit needs job, a manifest name, node and check"));
    };
    if b["release"].as_bool().unwrap_or(false) {
        d.seams.release_unit(job, node, check);
        d.log(format!("seam: the unit of {check} on {job}/{node}'s output is released"));
        return Ok(Json(json!({"held": false})));
    }
    d.seams.hold_unit(job, node, check);
    d.log(format!("seam: the unit of {check} on {job}/{node}'s output is held between its creation and its start"));
    Ok(Json(json!({"held": true})))
}

/// Kills the first process of the unit `unit` and has drome read that unit's `memory.events` as
/// `oom 0`, `oom_kill 1`: a kill by the kernel in a host-wide out-of-memory (ARCHITECTURE.md,
/// "drome's API, from area 7.11"; FS-732).
#[cfg(feature = "test-seams")]
async fn host_oom_kill(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(unit) = b["unit"].as_str().filter(|u| !u.is_empty()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "host_oom_kill needs unit, a running unit's id"));
    };
    if !d.units.lock().unwrap().iter().any(|u| u.unit == unit) {
        return Err(ApiError::not_found(format!("no running unit {unit}")));
    }
    crate::resources::seam_host_oom(unit);
    d.log(format!("seam: a process of {unit} is killed as the kernel kills one in a host-wide out-of-memory"));
    d.ctrd.kill(unit).await.map_err(ApiError::not_found)?;
    Ok(Json(json!({"killed": unit})))
}

/// Has drome read the cgroup of the running unit `unit` as `reading`, `at-limit`, `file-cache` or
/// null for the cgroup as it is (ARCHITECTURE.md, "drome's API, from area 7.13"; FS-738 to
/// FS-741).
#[cfg(feature = "test-seams")]
async fn unit_memory(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(unit) = b["unit"].as_str().filter(|u| !u.is_empty()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "unit_memory needs unit, a running unit's id"));
    };
    if !d.units.lock().unwrap().iter().any(|u| u.unit == unit) {
        return Err(ApiError::not_found(format!("no running unit {unit}")));
    }
    let reading = match &b["reading"] {
        Value::Null => None,
        Value::String(r) => Some(r.as_str()),
        other => return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", format!("a reading is at-limit, file-cache or null, not {other}"))),
    };
    crate::unit_memory::seam(unit, reading).map_err(|e| ApiError::new(StatusCode::BAD_REQUEST, "malformed", e))?;
    d.log(format!("seam: the memory of {unit} is read as {}", reading.unwrap_or("it is")));
    Ok(Json(json!({"unit": unit, "reading": reading})))
}

/// Moves the durable clock by `advance` seconds (ARCHITECTURE.md, "The clock"): forward, or back
/// as a host's clock steps back, when drome's time holds until the clock passes it (FS-562).
#[cfg(feature = "test-seams")]
async fn set_clock(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(advance) = b["advance"].as_f64().filter(|a| a.is_finite()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "set_clock needs advance, a number of seconds"));
    };
    d.log(format!("seam: the clock moves {advance} s"));
    // Healthy leases are renewed at the new time before lapses are checked (4.1).
    crate::claims::advance_clock(&d, (advance * 1000.0).round() as i64).await;
    // Retention looks at its windows at once (ARCHITECTURE.md, "Retention"), and the question
    // router at the scheduling agent's turns (ARCHITECTURE.md, "The route").
    d.retention.notify_one();
    d.db.questions.notify_one();
    Ok(Json(json!({"now": crate::db::now()})))
}

/// Stops the renewals of the claim on a node's current attempt, and its runner's driving of it;
/// or, with `resume`, has that runner renew at once, answering the renewal's outcome (FS-207).
#[cfg(feature = "test-seams")]
async fn stop_renewals(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let (Some(job), Some(node)) = (b["job"].as_str(), b["node"].as_str()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "stop_renewals needs job and node"));
    };
    job_row(&d, job)?;
    if b["resume"].as_bool().unwrap_or(false) {
        let (renewed, why) = crate::claims::resume_renewals(&d, job, node).await.map_err(|e| ApiError::new(StatusCode::CONFLICT, "no-claim", e))?;
        d.log(format!("seam: the runner of {job}/{node} renews again: {}", if renewed { "renewed" } else { why }));
        return Ok(Json(if renewed { json!({"renewal": "renewed"}) } else { json!({"renewal": "refused", "error": why}) }));
    }
    let attempt = crate::claims::stop_renewals(&d, job, node).map_err(|e| ApiError::new(StatusCode::CONFLICT, "no-claim", e))?;
    Ok(Json(json!({"stopped": true, "attempt": attempt})))
}

/// Makes a host unavailable to drome, or available again, when what an erasure could not reach
/// on it is swept (FS-314).
#[cfg(feature = "test-seams")]
async fn host_unavailable(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let Some(host) = b["host"].as_str().filter(|h| !h.is_empty()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "host_unavailable needs host"));
    };
    let unavailable = b["unavailable"].as_bool().unwrap_or(true);
    d.seams.set_host_unavailable(host, unavailable);
    d.log(format!("seam: the host {host} is {}", if unavailable { "unavailable" } else { "available again" }));
    if !unavailable {
        crate::erasure::sweep(&d, host).map_err(ApiError::internal)?;
    }
    Ok(Json(json!({"host": host, "unavailable": unavailable})))
}

/// Hands a settled call of `drome_append` to drome's handling of an append again, under the same
/// call id, as a second delivery would; appends no record, and answers the call's settlement
/// result (FS-324). Anything but a settled append is refused `not-redeliverable`.
#[cfg(feature = "test-seams")]
async fn redeliver(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let (Some(job), Some(call)) = (b["job"].as_str(), b["call"].as_str()) else {
        return Err(ApiError::new(StatusCode::BAD_REQUEST, "malformed", "redeliver needs job and call"));
    };
    job_row(&d, job)?;
    match crate::appends::redeliver(&d, job, call).map_err(ApiError::internal)? {
        Some(result) => {
            d.log(format!("seam: {job}/{call} delivered again, answered {result}"));
            Ok(Json(result))
        }
        None => Err(ApiError::new(StatusCode::CONFLICT, "not-redeliverable", format!("{call} of {job} is not a settled call of {}", crate::appends::APPEND))),
    }
}

/// Starts every unit from now on without one isolation feature (FS-52, FS-53).
#[cfg(feature = "test-seams")]
async fn runtime_profile(State(d): State<Arc<Drome>>, Json(b): Json<Value>) -> Result<Json<Value>> {
    let without = b["without"].as_str().unwrap_or_default();
    if !crate::units::FEATURES.contains(&without) {
        return Err(ApiError::new(
            StatusCode::BAD_REQUEST,
            "malformed",
            format!("runtime_profile takes one of {}", crate::units::FEATURES.join(", ")),
        ));
    }
    d.seams.runtime_without(without.into());
    d.log(format!("seam: units start without {without}"));
    Ok(Json(json!({"without": without})))
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    use tokio::net::UnixStream;

    use super::*;

    #[test]
    fn a_posts_as_names_whose_post_it_is() {
        assert_eq!(poster(&Value::Null, "mcp"), Some("session"));
        assert_eq!(poster(&Value::Null, "cli"), Some("owner"));
        assert_eq!(poster(&Value::Null, "api"), Some("owner"));
        assert_eq!(poster(&json!("owner"), "mcp"), Some("owner"));
        assert_eq!(poster(&json!("session"), "api"), Some("session"));
        for bad in [json!("nobody"), json!(""), json!(1), json!({"as": "owner"})] {
            assert_eq!(poster(&bad, "mcp"), None, "{bad}");
        }
    }

    /// Routes under `read_whole_body`: one refuses without reading its body, one reads it all.
    fn app() -> Router {
        Router::new()
            .route("/refuse", post(|| async { ApiError::new(StatusCode::FORBIDDEN, "refused", "refused with its body unread") }))
            .route("/count", post(|body: Bytes| async move { body.len().to_string() }))
            .fallback(|| async { ApiError::not_found("no such operation") })
            .layer(axum::middleware::from_fn(read_whole_body))
    }

    async fn serve() -> (tempfile::TempDir, std::path::PathBuf) {
        let dir = tempfile::tempdir().unwrap();
        let socket = dir.path().join("api.sock");
        let listener = tokio::net::UnixListener::bind(&socket).unwrap();
        tokio::spawn(async move { axum::serve(listener, app()).await.unwrap() });
        (dir, socket)
    }

    fn head(path: &str, length: usize) -> String {
        format!("POST {path} HTTP/1.1\r\nHost: drome\r\nContent-Type: application/json\r\nContent-Length: {length}\r\nConnection: close\r\n\r\n")
    }

    /// A refusal, and an operation that does not exist, are answered only once the whole body has
    /// been read: the client writes all of it without a broken pipe, then reads the answer.
    #[tokio::test]
    async fn a_refusal_is_answered_once_the_whole_body_is_read() {
        let (_dir, socket) = serve().await;
        for (path, status) in [("/refuse", "403"), ("/v0/no-such-operation", "404")] {
            let chunk = vec![b' '; 64 << 10];
            let chunks = 64;
            let mut c = UnixStream::connect(&socket).await.unwrap();
            c.write_all(head(path, chunk.len() * chunks).as_bytes()).await.unwrap();
            c.write_all(&chunk).await.unwrap();
            let mut first = [0u8; 1];
            let early = tokio::time::timeout(Duration::from_millis(300), c.read(&mut first)).await;
            assert!(early.is_err(), "{path} answered before its body was read: {early:?}");
            for i in 1..chunks {
                c.write_all(&chunk).await.unwrap_or_else(|e| panic!("{path}: writing chunk {i} of {chunks} failed: {e}"));
            }
            let mut answer = String::new();
            c.read_to_string(&mut answer).await.unwrap();
            assert!(answer.starts_with(&format!("HTTP/1.1 {status}")), "{path} answered {answer:?}");
        }
    }

    /// The layer hands a handler the body whole.
    #[tokio::test]
    async fn a_handler_reads_the_whole_body_through_the_layer() {
        let (_dir, socket) = serve().await;
        let body = vec![b'x'; 300 << 10];
        let mut c = UnixStream::connect(&socket).await.unwrap();
        c.write_all(head("/count", body.len()).as_bytes()).await.unwrap();
        c.write_all(&body).await.unwrap();
        let mut answer = String::new();
        c.read_to_string(&mut answer).await.unwrap();
        assert!(answer.starts_with("HTTP/1.1 200"), "{answer:?}");
        assert!(answer.ends_with(&body.len().to_string()), "{answer:?}");
    }
}
