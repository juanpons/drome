// SPDX-License-Identifier: Apache-2.0

//! Schedules: another way of submitting (ARCHITECTURE.md, "drome's API, from area 5.8";
//! FUNCTIONAL-SPECS.md, FS-289 to FS-296).
//!
//! - **A scheduler runs beside the stopper**, on the durable clock, and looks at every schedule at
//!   start and every 250 ms. Each time a trigger falls due it makes one **firing**, recorded in
//!   `schedule_firing` whether it ran or not (FS-293).
//! - **A firing's job** is admitted as the schedule's declarer, at the firing, so its references
//!   resolve to the versions current then (FS-289); its `admitted` record names the schedule.
//! - **The checks of a firing**, in this order: the schedule is not suspended (FS-296), a version
//!   its declarer is the scheduling agent's has been approved by a person (FS-295), the period's
//!   spend is under its cap (FS-294), and the previous job has ended or the overlap policy says
//!   what to do (FS-291).
//! - **A restart** (and any look that finds several due times at once) runs the latest due time
//!   within the missed-firing window once, and records every other as missed (FS-292).
//! - **A manual trigger** is fired by a person, and passes the same checks.
use std::sync::Arc;
use std::time::{Duration, SystemTime};

use axum::body::Bytes;
use axum::extract::{ConnectInfo, Json, Path, Query, State};
use axum::http::StatusCode;
use chrono::{DateTime, Utc};
use serde_json::{Value, json};

use crate::Drome;
use crate::api::{ApiError, Peer, apply_one_with, start_job, user_name};
use crate::cron::{self, Cron};
use crate::db::{self, FiringRow};
use crate::projects::DEFAULT as DEFAULT_PROJECT;
use crate::records::{Kind, Record};

/// How often the schedules are looked at, when nothing else wakes the scheduler.
const TICK: Duration = Duration::from_millis(250);

/// Held while a schedule is looked at or a manual trigger fires, so that a firing is decided once
/// and numbered once.
pub(crate) static LOCK: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());

fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// What refuses a Schedule's trigger, beside the schema: a cron that is not five fields, and a time
/// zone the compiled tz database does not know (FS-290). Each names its field.
pub fn trigger_reasons(spec: &Value) -> Vec<String> {
    let mut out = Vec::new();
    if let Some(c) = spec["trigger"]["cron"].as_str() {
        if let Err(e) = Cron::parse(c) {
            out.push(format!("/spec/trigger/cron: {e}"));
        }
    }
    if let Some(z) = spec["trigger"]["timeZone"].as_str() {
        if let Err(e) = cron::zone(z) {
            out.push(format!("/spec/trigger/timeZone: {e}"));
        }
    }
    out
}

fn parse_time(text: &str) -> Result<SystemTime, String> {
    humantime::parse_rfc3339(text).map_err(|e| format!("{text}: {e}"))
}

/// A schedule as it stands: its newest version.
struct Sched {
    name: String,
    version: u64,
    /// Who registered the newest version: the declarer its firings are admitted as.
    by: String,
    digest: String,
    spec: Value,
    first_at: SystemTime,
}

fn load(d: &Drome, name: &str) -> Result<Option<Sched>, String> {
    let versions = d.db.versions_of("Schedule", name).map_err(err)?;
    let (Some(first), Some(last)) = (versions.first(), versions.last()) else { return Ok(None) };
    let Some((version, manifest)) = d.db.resolve("Schedule", name, None).map_err(err)? else { return Ok(None) };
    Ok(Some(Sched {
        name: name.into(),
        version,
        by: last.1.clone(),
        digest: last.3.clone(),
        spec: manifest["spec"].clone(),
        first_at: parse_time(&first.2)?,
    }))
}

impl Sched {
    fn period_seconds(&self) -> u64 {
        self.spec["budget"]["periodSeconds"].as_u64().unwrap_or(1).max(1)
    }

    /// The period a time is charged to: its index, and its start and end (FS-294).
    fn period(&self, t: SystemTime) -> (i64, SystemTime, SystemTime) {
        let secs = self.period_seconds();
        let index = t.duration_since(self.first_at).unwrap_or_default().as_secs() / secs;
        let start = self.first_at + Duration::from_secs(index * secs);
        (index as i64, start, start + Duration::from_secs(secs))
    }

    /// A schedule its declarer being the scheduling agent fires only for a version a person
    /// approved (FS-295).
    fn approved(&self, d: &Drome) -> Result<bool, String> {
        if d.scheduling_agent.as_deref() != Some(self.by.as_str()) {
            return Ok(true);
        }
        let approvals = d.db.schedule_approvals(&self.name).map_err(err)?;
        Ok(approvals.iter().any(|(v, digest)| *v == self.version && *digest == self.digest))
    }

    fn overlap(&self) -> &str {
        self.spec["overlap"].as_str().unwrap_or("skip")
    }
}

/// The job of the schedule's latest run, if it has no outcome yet.
fn running_job(d: &Drome, name: &str) -> Result<Option<String>, String> {
    let firings = d.db.firings(name).map_err(err)?;
    let Some(job) = firings.iter().rev().find(|f| f.outcome == "ran").and_then(|f| f.job.clone()) else { return Ok(None) };
    Ok(d.db.job(&job).map_err(err)?.filter(|j| j.outcome.is_none()).map(|j| j.job_id))
}

enum Verdict {
    Run,
    Replace(String),
    Queue,
    Skip(&'static str),
}

fn check(d: &Drome, s: &Sched, state: &str, index: i64) -> Result<Verdict, String> {
    if state == "suspended" {
        return Ok(Verdict::Skip("suspended"));
    }
    if !s.approved(d)? {
        return Ok(Verdict::Skip("unapproved"));
    }
    let cap = s.spec["budget"]["perPeriodUsd"].as_f64().unwrap_or(f64::MAX);
    if d.db.period_spend(&s.name, index).map_err(err)? >= cap {
        return Ok(Verdict::Skip("budget"));
    }
    let Some(previous) = running_job(d, &s.name)? else { return Ok(Verdict::Run) };
    Ok(match s.overlap() {
        "queue" if d.db.firings(&s.name).map_err(err)?.iter().any(|f| f.outcome == "queued") => Verdict::Skip("overlap"),
        "queue" => Verdict::Queue,
        "replace" => Verdict::Replace(previous),
        _ => Verdict::Skip("overlap"),
    })
}

/// The Job a firing admits: the schedule's job, declared inline, under a name of its own so that it
/// is never taken for a re-application of the run before it.
fn job_manifest(s: &Sched, spec: &Value, firing: i64) -> Value {
    let suffix = format!("-{firing}");
    let keep = 62 - suffix.len();
    let base: String = s.name.chars().take(keep).collect();
    json!({
        "apiVersion": "drome/v0", "kind": "Job",
        "metadata": {"name": format!("{}{suffix}", base.trim_end_matches('-')), "version": 1},
        "spec": spec["job"].clone(),
    })
}

/// Admits the firing's job as the schedule's declarer, under that declarer's entry now in the
/// schedule's project, which the job is declared into (6.1).
fn admit(d: &Arc<Drome>, s: &Sched, spec: &Value, firing: i64, index: i64, version: u64) -> Result<String, Vec<String>> {
    let mut m = job_manifest(s, spec, firing);
    let project = d.db.project_holding("Schedule", &s.name, None).map_err(|e| vec![e.to_string()])?.unwrap_or_else(|| DEFAULT_PROJECT.into());
    m["metadata"]["project"] = json!(project);
    let by = json!({"name": s.name, "version": version, "firing": firing, "period": index});
    match apply_one_with(d, &m, &s.by, false, Some(&by)) {
        Ok(a) if a.outcome == "admitted" => Ok(a.job.unwrap_or_default()),
        Ok(a) => Err(a.reasons),
        Err(e) => Err(vec![e]),
    }
}

enum Mode {
    /// Falls due on time: the checks decide it.
    Timed,
    /// Fell due while drome was down, or outside the window, and is not run: the reason.
    Missed(&'static str),
}

/// Decides one firing due at `due`, and records it with how far the schedule is processed when
/// `processed` says.
async fn decide(d: &Arc<Drome>, s: &Sched, state: &str, due: SystemTime, mode: Mode, processed: Option<&str>) -> Result<FiringRow, String> {
    let number = d.db.next_firing_number(&s.name).map_err(err)?;
    let (index, start, end) = s.period(due);
    let mut row = FiringRow {
        schedule: s.name.clone(),
        firing: number,
        version: s.version,
        due: db::at(due),
        outcome: "skipped".into(),
        job: None,
        reason: None,
        detail: None,
        period_index: index,
        period_start: db::at(start),
        period_end: db::at(end),
        at: db::now(),
    };
    let mut to_start = None;
    match mode {
        Mode::Missed(why) => {
            row.outcome = "missed".into();
            row.reason = Some(why.into());
        }
        Mode::Timed => {
            let verdict = check(d, s, state, index)?;
            let go = |row: &mut FiringRow| -> Option<String> {
                match admit(d, s, &s.spec, number, index, s.version) {
                    Ok(job) => {
                        row.outcome = "ran".into();
                        row.job = Some(job.clone());
                        Some(job)
                    }
                    Err(reasons) => {
                        d.log(format!("schedule {}: firing {number} rejected: {}", s.name, reasons.join("; ")));
                        row.reason = Some("rejected".into());
                        row.detail = Some(json!({"reasons": reasons}));
                        None
                    }
                }
            };
            match verdict {
                Verdict::Skip(why) => row.reason = Some(why.into()),
                Verdict::Queue => row.outcome = "queued".into(),
                Verdict::Run => to_start = go(&mut row),
                Verdict::Replace(previous) => {
                    // As a deadline ends a job (area 5.4): `abandoned`, no new attempt, and what
                    // runs is cancelled by the stopper.
                    let rec = Record { kind: crate::records::Abandoned::KIND, body: json!({"reason": "replaced", "question": null, "firing": number}) };
                    d.db.stop_if_open(&previous, rec).map_err(err)?;
                    to_start = go(&mut row);
                }
            }
        }
    }
    row.at = db::now();
    d.db.record_firing(&row, processed).map_err(err)?;
    if let Some(job) = to_start {
        start_job(d, &job);
    }
    Ok(row)
}

/// The firing a previous run's end let go: it runs now.
fn release_queued(d: &Arc<Drome>, s: &Sched) -> Result<(), String> {
    let firings = d.db.firings(&s.name).map_err(err)?;
    let Some(queued) = firings.iter().find(|f| f.outcome == "queued") else { return Ok(()) };
    if running_job(d, &s.name)?.is_some() {
        return Ok(());
    }
    // The version the firing fell due at, as a run of it is.
    let (version, spec) = match d.db.resolve("Schedule", &s.name, Some(queued.version)).map_err(err)? {
        Some((v, m)) => (v, m["spec"].clone()),
        None => (s.version, s.spec.clone()),
    };
    match admit(d, s, &spec, queued.firing, queued.period_index, version) {
        Ok(job) => {
            d.db.decide_queued(&s.name, queued.firing, &job, &db::now()).map_err(err)?;
            start_job(d, &job);
        }
        Err(reasons) => d.db.reject_queued(&s.name, queued.firing, &json!({"reasons": reasons}), &db::now()).map_err(err)?,
    }
    Ok(())
}

fn at_utc(t: SystemTime) -> DateTime<Utc> {
    DateTime::<Utc>::from(t)
}

/// One look at one schedule: the firing a previous run's end released, and every due time since the
/// schedule was last processed.
async fn tick(d: &Arc<Drome>, name: &str, startup: bool) -> Result<(), String> {
    // A cancelled schedule is not looked at: none of its due times becomes a firing (FS-483).
    if d.db.schedule_cancelled(name).map_err(err)?.is_some() {
        return Ok(());
    }
    let Some(s) = load(d, name)? else { return Ok(()) };
    release_queued(d, &s)?;
    let Some(text) = s.spec["trigger"]["cron"].as_str() else { return Ok(()) };
    let (Ok(cron), Some(tz)) = (Cron::parse(text), s.spec["trigger"]["timeZone"].as_str().and_then(|z| cron::zone(z).ok())) else { return Ok(()) };
    let (state, processed) = d.db.schedule_state(name).map_err(err)?;
    let from = match processed {
        Some(p) => parse_time(&p)?,
        None => s.first_at,
    };
    let now = db::clock();
    let dues = cron.dues(tz, at_utc(from), at_utc(now));
    if dues.is_empty() {
        return Ok(());
    }
    let window = s.spec["missed"]["withinSeconds"].as_u64().unwrap_or(86_400);
    let run_latest = s.spec["missed"]["runLatest"].as_bool().unwrap_or(true);
    let within = |t: SystemTime| now.duration_since(t).map(|a| a.as_secs() <= window).unwrap_or(true);
    let dues: Vec<SystemTime> = dues.into_iter().map(SystemTime::from).collect();
    let several = startup || dues.len() > 1;
    let latest = *dues.last().expect("dues is not empty");
    // One due time that came while drome ran is on time; what a stop or a jump of the clock left
    // behind is decided as a batch: the latest within the window runs, once.
    let runs_latest = !several || (run_latest && within(latest));
    for due in &dues {
        let processed = db::at(*due);
        let mode = if *due == latest && runs_latest {
            Mode::Timed
        } else if runs_latest || within(*due) {
            Mode::Missed("down")
        } else {
            Mode::Missed("outside-window")
        };
        decide(d, &s, &state, *due, mode, Some(&processed)).await?;
    }
    d.db.set_processed(name, &db::at(now)).map_err(err)
}

/// One look at every schedule.
pub async fn sweep(d: &Arc<Drome>, startup: bool) {
    let _held = LOCK.lock().await;
    let names = match d.db.schedule_names() {
        Ok(n) => n,
        Err(e) => return d.log(format!("the schedules could not be read: {e}")),
    };
    for name in names {
        if let Err(e) = tick(d, &name, startup).await {
            d.log(format!("schedule {name}: {e}"));
        }
    }
}

/// Every Schedule not ended, a suspended one included, with its latest manifest (5.22: what still
/// reads a Dataset, FS-638).
pub fn live(d: &Drome) -> Result<Vec<(String, Value)>, String> {
    let mut out = Vec::new();
    for name in d.db.schedule_names().map_err(err)? {
        if d.db.schedule_cancelled(&name).map_err(err)?.is_some() {
            continue;
        }
        let Some(project) = d.db.project_holding("Schedule", &name, None).map_err(err)? else { continue };
        if let Some((_, manifest)) = d.db.resolve_in(&project, "Schedule", &name, None).map_err(err)? {
            out.push((name, manifest));
        }
    }
    Ok(out)
}

/// Starts the scheduler: it looks at the schedules at start, which decides what fell due while
/// drome was stopped, and then at every tick.
pub fn spawn(d: &Arc<Drome>) {
    let d = d.clone();
    tokio::spawn(async move {
        let mut startup = true;
        loop {
            sweep(&d, startup).await;
            startup = false;
            db::sleep_on_clock(TICK).await;
        }
    });
}

// --- the API

type ApiResult<T> = std::result::Result<T, ApiError>;

fn firing_json(f: &FiringRow) -> Value {
    json!({
        "firing": f.firing, "version": f.version, "due": f.due, "outcome": f.outcome,
        "job": f.job, "reason": f.reason, "detail": f.detail,
        "period": {"index": f.period_index, "start": f.period_start, "end": f.period_end},
        "at": f.at,
    })
}

fn not_registered(name: &str) -> ApiError {
    ApiError::not_found(format!("no Schedule {name} is registered"))
}

#[derive(serde::Deserialize)]
pub struct ReadQuery {
    after: Option<i64>,
    wait: Option<u64>,
}

/// The schedule as it stands, its firings only those numbered above `after`; None when it is not
/// registered.
fn answer(d: &Drome, name: &str, after: Option<i64>) -> Result<Option<Value>, String> {
    let versions = d.db.versions_of("Schedule", name).map_err(err)?;
    let Some(first) = versions.first() else { return Ok(None) };
    let (state, _) = d.db.schedule_state(name).map_err(err)?;
    let cancelled = d.db.schedule_cancelled(name).map_err(err)?;
    let approved = d.db.schedule_approvals(name).map_err(err)?;
    let approved = approved.iter().filter(|(v, digest)| versions.iter().any(|x| x.0 == *v && x.3 == *digest)).map(|(v, _)| *v).max();
    let firings: Vec<Value> = d.db.firings(name).map_err(err)?.iter().filter(|f| after.is_none_or(|a| f.firing > a)).map(firing_json).collect();
    let versions_json: Vec<Value> = versions.iter().map(|(v, by, at, digest)| json!({"version": v, "by": by, "at": at, "digest": digest})).collect();
    let (state, cancelled) = match cancelled {
        Some((by, at)) => ("cancelled".to_string(), json!({"by": by, "at": at})),
        None => (state, Value::Null),
    };
    Ok(Some(json!({
        "name": name, "versions": versions_json, "state": state, "cancelled": cancelled, "approved": approved,
        "firstAdmitted": first.2, "firings": firings,
    })))
}

/// The Schedule `name` of `project` as `views` lists it (5.28, FS-842): `{"kind": "Schedule",
/// "name", "project", "version", "state"}`, its state as `view` answers it, with `lastFiring`,
/// `{"number", "at"}`, where it has fired. None when it is not registered.
pub fn listed(d: &Drome, project: &str, name: &str) -> Result<Option<Value>, String> {
    let Some((version, _)) = d.db.resolve_in(project, "Schedule", name, None).map_err(err)? else { return Ok(None) };
    let (state, _) = d.db.schedule_state(name).map_err(err)?;
    let state = if d.db.schedule_cancelled(name).map_err(err)?.is_some() { "cancelled".to_string() } else { state };
    let mut out = json!({"kind": "Schedule", "name": name, "project": project, "version": version, "state": state});
    if let Some(f) = d.db.firings(name).map_err(err)?.last() {
        out["lastFiring"] = json!({"number": f.firing, "at": f.at});
    }
    Ok(Some(out))
}

/// `GET /v0/schedules/<name>?after=<firing>&wait=<seconds>`: its versions, whether it is suspended
/// or cancelled, the newest version a person approved, when it was first admitted, and every
/// firing, the newest last; with `after`, only those numbered above it. With `wait` and no such
/// firing, held until one is recorded or the seconds pass, at most 300, as the inbox's wait is
/// (FS-481).
pub async fn read(State(d): State<Arc<Drome>>, Path(name): Path<String>, Query(q): Query<ReadQuery>) -> ApiResult<Json<Value>> {
    let until = tokio::time::Instant::now() + Duration::from_secs(q.wait.unwrap_or(0).min(crate::inbox::MAX_WAIT));
    let mut recorded = d.db.firings.subscribe();
    loop {
        // Marked seen before the look, so that a firing recorded after it wakes the wait.
        recorded.borrow_and_update();
        let got = answer(&d, &name, q.after).map_err(ApiError::internal)?.ok_or_else(|| not_registered(&name))?;
        let none = got["firings"].as_array().is_none_or(|f| f.is_empty());
        if !none || tokio::time::Instant::now() >= until {
            return Ok(Json(got));
        }
        if tokio::time::timeout_at(until, recorded.changed()).await.is_err() {
            // The time has passed: one last look.
            let got = answer(&d, &name, q.after).map_err(ApiError::internal)?.ok_or_else(|| not_registered(&name))?;
            return Ok(Json(got));
        }
    }
}

/// A cancelled schedule's refusal of every operation after its cancellation (FS-483): 409.
fn not_cancelled(d: &Drome, name: &str) -> ApiResult<()> {
    match d.db.schedule_cancelled(name).map_err(ApiError::internal)? {
        Some((by, at)) => Err(ApiError::new(StatusCode::CONFLICT, "cancelled", format!("the schedule {name} was cancelled by {by} at {at}"))),
        None => Ok(()),
    }
}

/// Who may approve, suspend, resume or fire: a person, not the scheduling agent, whose entry in
/// the schedule's project lists `Schedule` (area 5.5's rule; FS-296).
fn person_of(d: &Drome, user: &str, name: &str) -> ApiResult<Sched> {
    let s = load(d, name).map_err(ApiError::internal)?.ok_or_else(|| not_registered(name))?;
    let refuse = |reason: String| ApiError::new(StatusCode::FORBIDDEN, "refused", reason);
    if d.scheduling_agent.as_deref() == Some(user) {
        return Err(refuse(format!("not-a-person: {user} is the scheduling agent, and only a person decides what a schedule does")));
    }
    let ours = d.db.project_holding("Schedule", name, None).map_err(ApiError::internal)?.unwrap_or_else(|| DEFAULT_PROJECT.into());
    match crate::projects::entry(&d.db, &ours, user).map_err(ApiError::internal)? {
        Some(e) if e.lists("Schedule") => Ok(s),
        Some(_) => Err(refuse(format!("not-a-person: {user} is no member of {ours} that may write a Schedule"))),
        None => {
            let theirs = crate::projects::project_of(&d.db, user);
            Err(refuse(format!("other-project: {user} is of the project {theirs}, and {name} is a schedule of the project {ours}")))
        }
    }
}

fn caller(peer: &Peer) -> String {
    peer.uid.map(user_name).unwrap_or_else(|| "unknown".into())
}

/// `POST /v0/schedules/<name>/approve` with `{"version": n}`, or `{}` for the latest version
/// (FS-487): `{"name", "version", "digest", "by", "at"}`, the approval as recorded.
pub async fn approve(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>, body: Bytes) -> ApiResult<Json<Value>> {
    let user = caller(&peer);
    person_of(&d, &user, &name)?;
    not_cancelled(&d, &name)?;
    let malformed = || ApiError::new(StatusCode::BAD_REQUEST, "malformed", "the body names the version to approve, or none for the latest: {\"version\": n}");
    let body: Value = if body.is_empty() { json!({}) } else { serde_json::from_slice(&body).map_err(|_| malformed())? };
    let versions = d.db.versions_of("Schedule", &name).map_err(ApiError::internal)?;
    let found = match &body["version"] {
        Value::Null => versions.last(),
        v => {
            let version = v.as_u64().ok_or_else(malformed)?;
            versions.iter().find(|x| x.0 == version)
        }
    };
    let Some(found) = found else { return Err(ApiError::not_found(format!("{name} has no version {}", body["version"]))) };
    d.db.approve_schedule(&name, found.0, &found.3, &user).map_err(ApiError::internal)?;
    // The approval as held: one given before is kept as it was.
    let held = d.db.all_schedule_approvals().map_err(ApiError::internal)?;
    let (_, version, digest, by, at) = held.into_iter().find(|a| a.0 == name && a.1 == found.0).ok_or_else(|| ApiError::internal("the approval was not recorded"))?;
    Ok(Json(json!({"name": name, "version": version, "digest": digest, "by": by, "at": at})))
}

async fn set_state(d: Arc<Drome>, peer: Peer, name: String, state: &str) -> ApiResult<Json<Value>> {
    person_of(&d, &caller(&peer), &name)?;
    // Held, so that a suspension is never overtaken by a look that began before it.
    let _held = LOCK.lock().await;
    not_cancelled(&d, &name)?;
    d.db.set_schedule_state(&name, state).map_err(ApiError::internal)?;
    Ok(Json(json!({"name": name, "state": state})))
}

/// `POST /v0/schedules/<name>/cancel`: ends the schedule for good (FS-483, FS-485). A firing it
/// holds queued is skipped for `cancelled` in the same transaction; a job already admitted runs
/// on. Refused 404, then 403 as a suspension is, then 409 `cancelled`.
pub async fn cancel(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>) -> ApiResult<Json<Value>> {
    let user = caller(&peer);
    person_of(&d, &user, &name)?;
    // Held, so that no look that began before it makes a firing after it.
    let _held = LOCK.lock().await;
    not_cancelled(&d, &name)?;
    let at = db::now();
    if !d.db.cancel_schedule(&name, &user, &at).map_err(ApiError::internal)? {
        return not_cancelled(&d, &name).map(|_| Json(Value::Null));
    }
    Ok(Json(json!({"name": name, "state": "cancelled", "by": user, "at": at})))
}

/// Every person's approval of a schedule's version, as `GET /v0/approvals` lists it beside the
/// outside approvals (FS-487): `{"kind": "Schedule", "name", "version", "digest", "project", "by",
/// "at"}`, oldest first.
pub fn approvals(d: &Drome) -> Result<Vec<Value>, String> {
    let mut out = Vec::new();
    for (name, version, digest, by, at) in d.db.all_schedule_approvals().map_err(err)? {
        let project = d.db.project_holding("Schedule", &name, None).map_err(err)?.unwrap_or_else(|| DEFAULT_PROJECT.into());
        out.push(json!({"kind": "Schedule", "name": name, "version": version, "digest": digest, "project": project, "by": by, "at": at}));
    }
    Ok(out)
}

/// Why a Schedule cannot be registered under its name in `project`: a cancelled schedule of that
/// project has it (FS-484), until that Schedule is deleted, which frees its name (FS-851).
pub fn name_reasons(d: &Drome, project: &str, name: &str) -> Result<Vec<String>, String> {
    if d.db.schedule_cancelled(name).map_err(err)?.is_none() {
        return Ok(vec![]);
    }
    let holding = d.db.project_holding("Schedule", name, Some(project)).map_err(err)?;
    if holding.as_deref() != Some(project) {
        return Ok(vec![]);
    }
    if d.db.object_deleted(project, "Schedule", name).map_err(err)?.is_some() {
        return Ok(vec![]);
    }
    Ok(vec![format!("cancelled: /metadata/name: the schedule {name} was cancelled, and its name is free once it is deleted")])
}

/// After a Schedule's version is registered: one applied under the name of a Schedule cancelled
/// and then deleted is active, and its due times count from now (FS-851). Its firings' numbers go
/// on from the deleted one's last, since its firings stay.
pub fn registered(d: &Drome, name: &str) -> Result<(), String> {
    if d.db.schedule_cancelled(name).map_err(err)?.is_some() {
        d.db.reopen_schedule(name).map_err(err)?;
    }
    Ok(())
}

/// `POST /v0/schedules/<name>/suspend`: a firing due after it is skipped.
pub async fn suspend(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>) -> ApiResult<Json<Value>> {
    set_state(d, peer, name, "suspended").await
}

/// `POST /v0/schedules/<name>/resume`: the next due time fires.
pub async fn resume(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>) -> ApiResult<Json<Value>> {
    set_state(d, peer, name, "active").await
}

/// `POST /v0/schedules/<name>/fire`: a manual trigger's firing, due now, which passes every check
/// a timed one does.
pub async fn fire(State(d): State<Arc<Drome>>, ConnectInfo(peer): ConnectInfo<Peer>, Path(name): Path<String>) -> ApiResult<Json<Value>> {
    let s = person_of(&d, &caller(&peer), &name)?;
    not_cancelled(&d, &name)?;
    if s.spec["trigger"]["manual"].as_bool() != Some(true) {
        return Err(ApiError::new(StatusCode::CONFLICT, "not-manual", format!("{name} has no manual trigger")));
    }
    let _held = LOCK.lock().await;
    not_cancelled(&d, &name)?;
    let (state, _) = d.db.schedule_state(&name).map_err(ApiError::internal)?;
    let row = decide(&d, &s, &state, db::clock(), Mode::Timed, None).await.map_err(ApiError::internal)?;
    Ok(Json(firing_json(&row)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_trigger_with_an_unknown_zone_or_a_bad_cron_is_refused_naming_its_field() {
        let r = trigger_reasons(&json!({"trigger": {"cron": "0 7 * * 1", "timeZone": "Mars/Olympus"}}));
        assert_eq!(r.len(), 1);
        assert!(r[0].starts_with("/spec/trigger/timeZone"));
        let r = trigger_reasons(&json!({"trigger": {"cron": "0 7 * *", "timeZone": "UTC"}}));
        assert!(r[0].starts_with("/spec/trigger/cron"));
        assert!(trigger_reasons(&json!({"trigger": {"cron": "0 7 * * 1", "timeZone": "Europe/Madrid"}})).is_empty());
        assert!(trigger_reasons(&json!({"trigger": {"manual": true}})).is_empty());
    }

    fn sched(first: u64, period: u64) -> Sched {
        Sched {
            name: "s1".into(),
            version: 1,
            by: "owner".into(),
            digest: String::new(),
            spec: json!({"budget": {"perPeriodUsd": 1.0, "periodSeconds": period}}),
            first_at: SystemTime::UNIX_EPOCH + Duration::from_secs(first),
        }
    }

    #[test]
    fn a_period_is_counted_from_the_first_admission_in_fixed_lengths() {
        let s = sched(1000, 100);
        let at = |t: u64| SystemTime::UNIX_EPOCH + Duration::from_secs(t);
        assert_eq!(s.period(at(1000)).0, 0);
        assert_eq!(s.period(at(1099)).0, 0);
        let (i, start, end) = s.period(at(1100));
        assert_eq!((i, start, end), (1, at(1100), at(1200)));
    }

    #[test]
    fn a_firings_job_has_a_name_of_its_own_within_the_name_pattern() {
        let s = sched(0, 1);
        let m = job_manifest(&s, &json!({"job": {"nodes": []}}), 12);
        assert_eq!(m["metadata"]["name"], "s1-12");
        let long = Sched { name: "a".repeat(62), ..sched(0, 1) };
        let name = job_manifest(&long, &json!({"job": {}}), 1234)["metadata"]["name"].as_str().unwrap().to_string();
        assert_eq!(name.len(), 62);
        assert!(name.ends_with("-1234"));
    }

    fn row(schedule: &str, due: &str, outcome: &str) -> FiringRow {
        FiringRow {
            schedule: schedule.into(),
            firing: 0,
            version: 1,
            due: due.into(),
            outcome: outcome.into(),
            job: None,
            reason: Some("down".into()),
            detail: None,
            period_index: 0,
            period_start: "2026-10-05T08:00:00.000Z".into(),
            period_end: "2026-10-27T08:00:00.000Z".into(),
            at: "2026-10-12T09:00:00.000Z".into(),
        }
    }

    #[test]
    fn what_was_decided_of_a_schedule_survives_a_restart() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("drome.db");
        {
            let db = db::Db::open(&path).unwrap();
            db.set_schedule_state("s1", "suspended").unwrap();
            db.approve_schedule("s1", 2, "sha256:abc", "person-1").unwrap();
            assert_eq!(db.record_firing(&row("s1", "2026-10-12T07:00:00.000Z", "missed"), Some("2026-10-12T07:00:00.000Z")).unwrap(), 1);
            assert_eq!(db.record_firing(&row("s1", "2026-10-19T07:00:00.000Z", "queued"), None).unwrap(), 2);
            assert_eq!(db.record_firing(&row("s2", "2026-10-19T07:00:00.000Z", "missed"), None).unwrap(), 1);
            db.decide_queued("s1", 2, "job-1", "2026-10-19T08:00:00.000Z").unwrap();
        }
        let db = db::Db::open(&path).unwrap();
        assert_eq!(db.schedule_state("s1").unwrap(), ("suspended".to_string(), Some("2026-10-12T07:00:00.000Z".to_string())));
        assert_eq!(db.schedule_state("unknown").unwrap(), ("active".to_string(), None));
        assert_eq!(db.schedule_approvals("s1").unwrap(), [(2, "sha256:abc".to_string())]);
        let firings = db.firings("s1").unwrap();
        assert_eq!(firings.iter().map(|f| (f.firing, f.outcome.as_str())).collect::<Vec<_>>(), [(1, "missed"), (2, "ran")]);
        assert_eq!(firings[1].job.as_deref(), Some("job-1"));
        assert_eq!(db.next_firing_number("s1").unwrap(), 3);
    }
}
