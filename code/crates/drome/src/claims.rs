// SPDX-License-Identifier: Apache-2.0

//! Runners, claims and leases (ARCHITECTURE.md, "drome's API, from area 4.1"; FS-205 to FS-208,
//! FS-352).
//!
//! - **Runners are workers of drome's one service.** `drome serve --runners <n>` starts `n` of
//!   them, `runner-1` to `runner-<n>`, which claim the attempts of every job no runners are
//!   reserved for. `start_runners(job, count)` reserves more for the next job admitted under a
//!   manifest name; they claim nothing until `release_runners` lets them all try at once, and
//!   then claim that job's attempts alone.
//! - **An attempt is claimed before its unit starts.** Each runner that may claim it tries, each
//!   in a task of its own, and the claim is taken in one `BEGIN IMMEDIATE` transaction that
//!   writes the claim row only if no live claim holds the attempt (`Db::claim`): exactly one
//!   wins, and only the winner starts the unit (FS-205). A runner that loses appends nothing.
//! - **An attempt waits for its GPUs**, unclaimed, recorded once as `waiting`, and is offered
//!   again whenever a claim ends (FS-337). A lapsed claim holds none (FS-352).
//! - **The winner renews every quarter of the lease**, on the durable clock (FS-206), each renewal
//!   due a quarter lease after the one before was due, not after it ran: one late renewal does
//!   not make the next late, and one so late that the next is already due is followed by the next
//!   a quarter lease after it, never by a burst (OQ-21). A renewal of
//!   a claim that is no longer held, or whose lease has ended, appends nothing (FS-207); one whose
//!   lease has ended applies the lapse at once. A runner whose renewal is refused stops its unit.
//! - **A lapse ends the attempt `stalled`** in the append that records it, with an empty `claim`,
//!   and what follows is area 1.5's (FS-119 to FS-123). Its token is refused from then on, so the
//!   attempt can neither act nor publish (FS-352). A runner that lost touch does not notice: its
//!   unit runs on, reaching nothing through its socket, until the runner comes back and is refused.
//! - **Lapses are checked** every 250 ms and at once after the clock seam, which first renews at
//!   the new time every live claim whose renewals are not stopped. Renewals, lapses and the clock
//!   seam take one lock, so a healthy lease never lapses because the clock moved.
use std::collections::{HashMap, HashSet};
use std::sync::Arc;
use std::sync::atomic::Ordering;
use std::time::{Duration, SystemTime};

use crate::Drome;
use crate::db::{Claimed, Renewal};
use crate::records::{Answer, Kind, Lease, Names, NodeState, Question, Record, Waiting};
use crate::runner::{self, Attempt, Ending};

/// The lease a policy that declares none holds (SCHEMA.yaml, `leaseSeconds`).
pub const DEFAULT_LEASE_SECONDS: u64 = 30;

/// How often lapses are looked for, and attempts waiting on their resources offered again.
const LAPSE_CHECK: Duration = Duration::from_millis(250);

/// Runners reserved for the next job admitted under a manifest name (`start_runners`).
struct Group {
    name: String,
    job: Option<String>,
    runners: Vec<String>,
    released: bool,
}

/// drome's runners, and the attempts they hold or have yet to claim.
#[derive(Default)]
pub struct Runners {
    /// The last runner id given out.
    last: u64,
    /// The runners `drome serve` started, for every job no runners are reserved for.
    ordinary: Vec<String>,
    groups: Vec<Group>,
    /// Attempts ready to claim whose job's reserved runners are not released yet.
    parked: Vec<Arc<Attempt>>,
    /// Attempts waiting for their resources (FS-337).
    waiting: Vec<Arc<Attempt>>,
    /// The order the waiting attempts began to wait in, by id: they are served in it (7.3).
    order: HashMap<String, u64>,
    last_wait: u64,
    /// Attempts a runner of this run of drome has claimed, by id: what renewals, lapses and
    /// runner control act on.
    claimed: HashMap<String, Arc<Attempt>>,
    /// Claims whose lapse could not be recorded, as the job's log refuses appends: not tried
    /// again (FS-13).
    unrecordable: HashSet<(String, String)>,
    /// The host's memory as the last placement read it, and when: what a waiting attempt's next
    /// try is decided on until a unit ends or `MEMORY_RETRY` has passed (7.11, FS-729).
    memory_seen: Option<(std::time::Instant, Option<crate::resources::MemoryNow>)>,
}

/// How often an attempt waiting on memory is tried against the host's memory read anew: memory
/// outside drome is freed without drome seeing it (FS-729).
const MEMORY_RETRY: Duration = Duration::from_secs(10);

/// The host's memory as it is now (FS-729, FS-730): what is available, and what the running units
/// use, of what they were given and in all. None when the host's memory cannot be read.
pub fn read_memory(d: &Drome) -> Option<crate::resources::MemoryNow> {
    let host = crate::resources::host_memory().ok()?;
    let units: Vec<(String, Option<String>, &'static str)> = d.units.lock().unwrap().iter().map(|u| (u.unit.clone(), u.attempt.clone(), u.role)).collect();
    let (mut given_used, mut units_used) = (0u64, 0u64);
    for (unit, attempt, role) in units {
        let Some(used) = crate::resources::unit_memory(&unit) else { continue };
        units_used += used;
        // What it was given: a Check's, from the ledger; an attempt's own unit's, its claim's. A
        // sandbox unit is given none.
        let given = match role {
            "check" => d.ledger.lock().unwrap().get(&unit).and_then(|g| g.memory_mib),
            "sandbox" => None,
            _ => attempt.and_then(|id| d.attempts.lock().unwrap().get(&id).and_then(|a| a.given.as_ref().and_then(|g| g.memory_mib))),
        };
        if let Some(mib) = given {
            given_used += used.min(mib << 20);
        }
    }
    Some(crate::resources::MemoryNow { available_mib: host.available_mib, given_used_mib: given_used >> 20, units_used_mib: units_used >> 20 })
}

/// The host's memory for a placement: read now if `fresh`, a first try; for a waiting attempt's
/// next try, as last read, unless a unit has ended since or `MEMORY_RETRY` has passed (FS-729).
fn memory_for(d: &Drome, fresh: bool) -> Option<crate::resources::MemoryNow> {
    if !fresh {
        if let Some((at, seen)) = d.runners.lock().unwrap().memory_seen {
            if at.elapsed() < MEMORY_RETRY {
                return seen;
            }
        }
    }
    let now = read_memory(d);
    d.runners.lock().unwrap().memory_seen = Some((std::time::Instant::now(), now));
    now
}

impl Runners {
    /// The attempts of `job` held here: before a claim, parked for their job's reserved runners or
    /// waiting for their resources; and claimed by a runner of this run, their unit started or not.
    pub fn queued(&self, job: &str) -> Vec<Arc<Attempt>> {
        self.parked.iter().chain(self.waiting.iter()).chain(self.claimed.values()).filter(|a| a.job == job).cloned().collect()
    }

    /// `count` ordinary runners, `runner-1` to `runner-<count>`.
    pub fn new(count: u64) -> Runners {
        let mut r = Runners::default();
        r.ordinary = (0..count.max(1)).map(|_| r.next_id()).collect();
        r
    }

    fn next_id(&mut self) -> String {
        self.last += 1;
        format!("runner-{}", self.last)
    }

    /// Reserves `count` new runners for the next job admitted under `name` that has none.
    pub fn reserve(&mut self, name: &str, count: u64) -> Vec<String> {
        let runners: Vec<String> = (0..count).map(|_| self.next_id()).collect();
        self.groups.push(Group { name: name.into(), job: None, runners: runners.clone(), released: false });
        runners
    }

    /// Gives the job just admitted under `name` the runners reserved first for that name, if
    /// any are waiting for one.
    pub fn bind(&mut self, name: &str, job: &str) {
        if let Some(g) = self.groups.iter_mut().find(|g| g.name == name && g.job.is_none()) {
            g.job = Some(job.into());
        }
    }

    /// The runners that may claim an attempt of `job` now: its reserved runners once released,
    /// none before, and the ordinary runners for a job with none reserved.
    fn eligible(&self, job: &str) -> Option<Vec<String>> {
        match self.groups.iter().find(|g| g.job.as_deref() == Some(job)) {
            Some(g) if g.released => Some(g.runners.clone()),
            Some(_) => None,
            None => Some(self.ordinary.clone()),
        }
    }
}

/// The lease an attempt's claim holds: its policy's `leaseSeconds`, 30 when it declares none.
pub fn lease_of(a: &Attempt) -> Duration {
    Duration::from_secs(a.policy.spec["leaseSeconds"].as_u64().unwrap_or(DEFAULT_LEASE_SECONDS).max(1))
}

/// What an attempt waits for: what its node declares, without its wait (7.3).
fn wanted_of(a: &Attempt) -> serde_json::Value {
    crate::resources::wanted(&a.decl["resources"])
}

/// Offers an attempt ready to claim to the runners that may claim it; the one that wins starts
/// its unit. With none released yet, it waits for them; with its resources busy, for them.
pub async fn offer(d: &Arc<Drome>, a: Arc<Attempt>) {
    if let Some(a) = decide(d, a, true).await {
        runner::launch_claimed(d, a).await;
    }
}

/// The claim of an attempt ready to claim, by the runners that may claim it: the attempt if one
/// won, its unit yet to start.
async fn decide(d: &Arc<Drome>, a: Arc<Attempt>, fresh: bool) -> Option<Arc<Attempt>> {
    if a.is_ended() {
        return None;
    }
    let runners = {
        let mut r = d.runners.lock().unwrap();
        match r.eligible(&a.job) {
            Some(runners) => runners,
            None => {
                d.log(format!("{}: ready to claim, waiting for the runners reserved for its job", a.id));
                r.parked.push(a);
                return None;
            }
        }
    };
    try_claim(d, a, runners, fresh).await
}

/// Every runner in `runners` tries to claim the attempt at once, each in a task of its own.
/// Returns the attempt if one won: its unit is the caller's to start.
async fn try_claim(d: &Arc<Drome>, a: Arc<Attempt>, runners: Vec<String>, fresh: bool) -> Option<Arc<Attempt>> {
    // Past its wait, with its node blocked on the question that asks about it, it keeps its place
    // and is not claimed until that question is answered (7.3).
    if a.given.is_some() && asking(d, &a).is_some() {
        d.runners.lock().unwrap().waiting.push(a);
        return None;
    }
    let lease = lease_of(&a);
    // An attempt that declares memory starts only with memory the host has available (FS-729).
    let memory = if a.given.as_ref().is_some_and(|g| g.memory_mib.is_some()) { memory_for(d, fresh) } else { None };
    let tries = runners.into_iter().map(|runner| {
        let (d, a) = (d.clone(), a.clone());
        tokio::task::spawn_blocking(move || {
            // The Checks running hold what no claim records; the ledger's lock keeps a claim and a
            // Check from taking the same.
            let ledger = d.ledger.lock().unwrap();
            let also: Vec<crate::resources::Given> = ledger.values().cloned().collect();
            let wanted = wanted_of(&a);
            let want = a.given.as_ref().map(|given| crate::db::Want { given, wanted: &wanted, inventory: &d.inventory, also: &also, memory });
            let got = d.db.claim(&a.job, &a.id, &runner, lease, want.as_ref());
            drop(ledger);
            (runner, got)
        })
    });
    let mut won = None;
    let mut waiting = false;
    for t in futures_util::future::join_all(tries).await {
        match t {
            Ok((runner, Ok(Claimed::Won(generation)))) => won = Some((runner, generation)),
            Ok((_, Ok(Claimed::Waiting))) => waiting = true,
            Ok((_, Ok(Claimed::Lost))) => {}
            Ok((runner, Err(e))) => d.log(format!("{}: {runner} could not try to claim it: {e}", a.id)),
            Err(e) => d.log(format!("{}: a runner's try at claiming it failed: {e}", a.id)),
        }
    }
    if let Some((runner, generation)) = won {
        d.log(format!("{}: claimed by {runner}, generation {generation}, lease {} s", a.id, lease.as_secs()));
        *a.claim.lock().unwrap() = Some((runner, generation));
        d.runners.lock().unwrap().claimed.insert(a.id.clone(), a.clone());
        spawn_renewals(d, &a, generation);
        return Some(a);
    } else if waiting {
        d.log(format!("{}: waiting for {}", a.id, wanted_of(&a)));
        d.runners.lock().unwrap().waiting.push(a);
    }
    None
}

/// Releases the runners reserved for `job`: each tries to claim every attempt of the job ready to
/// claim, at once. Returns how many runners were released.
pub fn release(d: &Arc<Drome>, job: &str) -> usize {
    let (count, ready) = {
        let mut r = d.runners.lock().unwrap();
        let Some(g) = r.groups.iter_mut().find(|g| g.job.as_deref() == Some(job)) else { return 0 };
        g.released = true;
        let count = g.runners.len();
        let (ready, rest): (Vec<_>, Vec<_>) = std::mem::take(&mut r.parked).into_iter().partition(|a| a.job == job);
        r.parked = rest;
        (count, ready)
    };
    for a in ready {
        let d = d.clone();
        tokio::spawn(async move { offer(&d, a).await });
    }
    count
}

/// Offers again every attempt waiting for its resources: a claim has ended, and freed what it
/// held. They are offered one at a time, in the order they began to wait, so that one waiting
/// longer is claimed first (7.3); each one claimed starts its unit in a task of its own.
pub fn wake(d: &Arc<Drome>) {
    // What a unit that ended used is free: the next try reads the host's memory anew (FS-729).
    d.runners.lock().unwrap().memory_seen = None;
    wake_waiting(d);
}

/// `wake`, with nothing known to have been freed: the tries drome makes of itself, each decided
/// on the host's memory as last read, which is read anew every `MEMORY_RETRY` (FS-729).
fn wake_waiting(d: &Arc<Drome>) {
    let d = d.clone();
    tokio::spawn(async move {
        let _waking = d.waking.lock().await;
        let mut waiting = {
            let mut r = d.runners.lock().unwrap();
            let mut list = std::mem::take(&mut r.waiting);
            for a in &list {
                if !r.order.contains_key(&a.id) {
                    r.last_wait += 1;
                    let n = r.last_wait;
                    r.order.insert(a.id.clone(), n);
                }
            }
            list.sort_by_key(|a| r.order[&a.id]);
            list.dedup_by(|x, y| x.id == y.id);
            list
        };
        for a in waiting.drain(..) {
            if a.is_ended() {
                d.runners.lock().unwrap().order.remove(&a.id);
                continue;
            }
            if let Some(a) = decide(&d, a, false).await {
                d.runners.lock().unwrap().order.remove(&a.id);
                let d = d.clone();
                tokio::spawn(async move { runner::launch_claimed(&d, a).await });
            }
        }
    });
}

/// What a new attempt's resources are planned against (7.3): what the live claims and the Checks
/// running hold, and what the attempts waiting were given, so that two attempts are not given the
/// same GPU while another is free.
pub fn planned_against(d: &Drome) -> Vec<crate::resources::Given> {
    let mut held = d.db.held_resources().unwrap_or_default();
    held.extend(d.ledger.lock().unwrap().values().cloned());
    held.extend(d.runners.lock().unwrap().waiting.iter().filter_map(|a| a.given.clone()));
    held
}

/// The open question that asks about `a` past its resource wait, if there is one (7.3).
fn asking(d: &Drome, a: &Attempt) -> Option<String> {
    let asked = d.db.records_where(&a.job, Question::KIND, "attempt", &a.id).ok()?;
    asked
        .iter()
        .rev()
        .filter(|(_, _, b)| b["raisedBy"] == crate::resources::RAISED_BY)
        .filter_map(|(_, _, b)| b["question"].as_str())
        .find(|q| d.db.question(&a.job, q).ok().flatten().is_some_and(|r| r.open))
        .map(str::to_string)
}

fn moment(at: &str) -> Option<SystemTime> {
    humantime::parse_rfc3339(at).ok()
}

/// When `a`'s current wait began, on the durable clock: its `waiting` record, or the last answer
/// `keep-waiting` to a question past its wait. None until it is recorded waiting.
fn wait_began(d: &Drome, a: &Attempt) -> Option<SystemTime> {
    let first = d.db.records_where(&a.job, Waiting::KIND, "attempt", &a.id).ok()?.first().and_then(|(_, at, _)| moment(at))?;
    let asked = d.db.records_where(&a.job, Question::KIND, "attempt", &a.id).ok()?;
    let answers = asked
        .iter()
        .filter(|(_, _, b)| b["raisedBy"] == crate::resources::RAISED_BY)
        .filter_map(|(_, _, b)| b["question"].as_str())
        .flat_map(|q| d.db.records_where(&a.job, Answer::KIND, "question", q).unwrap_or_default())
        .filter_map(|(_, at, _)| moment(&at));
    Some(answers.fold(first, |a, b| a.max(b)))
}

/// Blocks the node of every waiting attempt whose wait has run out on the durable clock, with one
/// question for a person naming what it waits for and what is free (FS-337): `keep-waiting`, for
/// another wait of the same length, or `fail`. The attempt keeps its place meanwhile. A waiting
/// attempt whose node has since ended, by an expiry or a cancellation, is cancelled with it.
async fn check_waits(d: &Arc<Drome>) {
    let waiting: Vec<Arc<Attempt>> = d.runners.lock().unwrap().waiting.clone();
    for a in waiting {
        if a.is_ended() || a.given.is_none() {
            continue;
        }
        let state = d.db.node(&a.job, &a.node).ok().flatten().map(|n| n.state).unwrap_or_default();
        if matches!(state.as_str(), "failed" | "cancelled" | "success") {
            d.log(format!("{}: its node is {state} while it waited for its resources", a.id));
            runner::end(d, &a, runner::Ending::cancelled_only(format!("its node is {state}"))).await;
            continue;
        }
        if asking(d, &a).is_some() {
            continue;
        }
        let Some(wait) = crate::resources::wait_of(&a.decl["resources"], &a.policy.spec) else { continue };
        let Some(began) = wait_began(d, &a) else { continue };
        if crate::db::clock() < began + Duration::from_secs(wait) {
            continue;
        }
        if let Err(e) = block_waiting(d, &a, wait) {
            d.log(format!("{}: its node could not be blocked past its resource wait: {e}", a.id));
        }
    }
}

/// The node's state, `blocked`, and the question past `a`'s wait, in one append.
fn block_waiting(d: &Arc<Drome>, a: &Attempt, wait: u64) -> Result<(), String> {
    let asked = d.db.records_where(&a.job, Question::KIND, "attempt", &a.id).map_err(|e| e.to_string())?;
    let n = asked.iter().filter(|(_, _, b)| b["raisedBy"] == crate::resources::RAISED_BY).count() + 1;
    let wanted = wanted_of(a);
    let mut held = d.db.held_resources().map_err(|e| e.to_string())?;
    held.extend(d.ledger.lock().unwrap().values().cloned());
    let free = crate::resources::free_now(&d.inventory, &held, read_memory(d).as_ref());
    let mut q = runner::block_question(a, "person", crate::resources::RAISED_BY, "");
    q.question = if n == 1 { format!("{}-resources", a.id) } else { format!("{}-resources-{n}", a.id) };
    q.needed = format!("whether {} waits another {wait} s for its resources, or its attempt {} fails", a.node, a.id);
    q.why = format!("{} has waited {wait} s for {wanted}, and {free} is free", a.id);
    q.options = vec!["keep-waiting".into(), "fail".into()];
    q.names = Some(Names { resources: Some(wanted), free: Some(free), ..Names::of("", None, None) });
    crate::questions::finish(d, &a.job, &mut q);
    // What a host offers is a person's to weigh: never a resolver's, whatever the node declares.
    q.addressed_to = "person".into();
    q.route = vec!["person".into()];
    let mut state = NodeState::new(&a.node, "blocked", None);
    state.reason = Some(q.why.clone());
    d.log(format!("{}: past its resource wait of {wait} s: {} asks a person", a.id, q.question));
    d.db.append(&a.job, "", &[state.record(), q.record()]).map_err(|e| e.to_string())?;
    Ok(())
}

/// Acts on the answer to a question past a resource wait, recorded in `recs`: `keep-waiting`
/// waits another wait of the same length, from the answer, in the attempt's place; anything else
/// fails the attempt, `budget`, and its node then blocks as a budget failure's does (7.3).
pub async fn wait_answered(d: &Arc<Drome>, job: &str, q: &crate::db::QuestionRow, mut recs: Vec<Record>) -> Result<(), String> {
    let text = recs.last().and_then(|a| a.body["answer"].as_str()).unwrap_or_default().to_string();
    let attempt = q.attempt.clone().unwrap_or_default();
    let found = d.runners.lock().unwrap().waiting.iter().find(|a| a.id == attempt).cloned();
    let a = match found {
        Some(a) => a,
        None => match runner::attempt_of(d, job, &q.node, &attempt) {
            Ok(a) => a,
            Err(e) => {
                d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
                return Err(format!("the attempt {attempt} the question names: {e}"));
            }
        },
    };
    let ended = d.db.attempts(job, &q.node).map_err(|e| e.to_string())?.into_iter().any(|x| x.attempt == attempt && x.outcome.is_some());
    if ended || a.is_ended() {
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        return Ok(());
    }
    if text == "keep-waiting" {
        recs.push(NodeState::new(&q.node, "running", None).record());
        d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
        d.log(format!("{attempt}: answered keep-waiting: it waits again, in its place"));
        wake(d);
        return Ok(());
    }
    // The answer is the fact the failure rests on (FS-91).
    let seqs = d.db.append(job, "", &recs).map_err(|e| e.to_string())?;
    let reason = format!("{} was answered {text}, not keep-waiting: the attempt fails past its resource wait", q.question);
    let ending = runner::Ending::fail("budget", "structural", &reason, seqs.last().map(|s| runner::Ev::Seq(*s)).into_iter().collect());
    runner::end(d, &a, ending).await;
    Ok(())
}

/// Renews the attempt's claim every quarter of its lease, on the durable clock, until the
/// attempt ends, its claim is refused, or its renewals are stopped: each renewal due as
/// `next_due` says (OQ-21).
fn spawn_renewals(d: &Arc<Drome>, a: &Arc<Attempt>, generation: u64) {
    let (d, a) = (d.clone(), a.clone());
    let every = lease_of(&a) / 4;
    tokio::spawn(async move {
        let mut due = crate::db::clock() + every;
        loop {
            crate::db::sleep_until_clock(due).await;
            let _leases = d.leases.lock().await;
            if a.is_ended() || a.renewals_stopped.load(Ordering::SeqCst) || claim_of(&a) != Some(generation) {
                break;
            }
            if renew(&d, &a, generation, None).await != Renewal::Renewed {
                break;
            }
            due = next_due(due, every, crate::db::clock());
        }
        if !a.renewals_stopped.load(Ordering::SeqCst) {
            d.runners.lock().unwrap().claimed.remove(&a.id);
        }
    });
}

/// When the renewal after the one due at `due`, which ran at `ran`, is due: `every` after `due`,
/// so that a late renewal does not delay the next; or, if that time has passed already, `every`
/// after `ran`, so that a renewal late by more than `every` is not followed by a burst (OQ-21).
pub fn next_due(due: SystemTime, every: Duration, ran: SystemTime) -> SystemTime {
    let next = due + every;
    if next <= ran { ran + every } else { next }
}

fn claim_of(a: &Attempt) -> Option<u64> {
    a.claim.lock().unwrap().as_ref().map(|(_, g)| *g)
}

/// Renews the claim of `generation`, with the lease lock held. One whose lease has ended is
/// lapsed at once; a runner whose renewal is refused stops its unit.
async fn renew(d: &Arc<Drome>, a: &Arc<Attempt>, generation: u64, live_at: Option<SystemTime>) -> Renewal {
    let got = match d.db.renew(&a.job, &a.id, generation, lease_of(a), live_at) {
        Ok(r) => r,
        Err(e) => {
            d.log(format!("{}: its claim could not be renewed: {e}", a.id));
            return Renewal::Refused;
        }
    };
    if got == Renewal::Expired {
        lapse(d, a).await;
    }
    // A cancelled job's attempt is ended by the cancellation, which closes its model request and
    // stops its unit (issue #139).
    if got == Renewal::Refused && crate::cancellation::job_cancelled(d, &a.job) {
        d.log(format!("{}: the renewal of its claim, generation {generation}, is refused: its job is cancelled", a.id));
        return got;
    }
    if got != Renewal::Renewed {
        d.log(format!("{}: the renewal of its claim, generation {generation}, is refused; its runner stops its unit", a.id));
        a.end.notify_one();
    }
    got
}

/// Records the lapse of the attempt's claim, with the lease lock held: the `lease` record with
/// `op` `lapse` and the attempt's end, `stalled`, in one append (FS-207). A runner that lost touch
/// does not notice, so its unit runs on; one still renewing stops it when refused.
async fn lapse(d: &Arc<Drome>, a: &Arc<Attempt>) {
    let row = match d.db.claim_of(&a.job, &a.id) {
        Ok(Some(row)) if row.state == "held" => row,
        Ok(_) => return,
        Err(e) => return d.log(format!("{}: its claim could not be read: {e}", a.id)),
    };
    let rec = Lease { attempt: a.id.clone(), runner: row.runner.clone(), generation: row.generation, op: "lapse".into(), until: None, gpus: None, resources: None };
    d.log(format!("{}: the lease of {}'s claim, generation {}, lapsed at {}", a.id, row.runner, row.generation, row.until.unwrap_or_default()));
    if a.is_ended() {
        // Ended, and its release not recorded: the end's append was refused (FS-13).
        if let Err(e) = d.db.append(&a.job, "", &[rec.record()]) {
            d.log(format!("{}: its lapse could not be recorded: {e}", a.id));
            d.runners.lock().unwrap().unrecordable.insert((a.job.clone(), a.id.clone()));
        }
        return;
    }
    let keep_unit = a.renewals_stopped.load(Ordering::SeqCst);
    runner::end(d, a, Ending::lapsed(rec.record(), keep_unit)).await;
    if d.db.claim_of(&a.job, &a.id).ok().flatten().is_some_and(|c| c.state == "held") {
        d.runners.lock().unwrap().unrecordable.insert((a.job.clone(), a.id.clone()));
    }
}

/// Lapses every held claim whose lease has ended, with the lease lock held.
async fn check_lapses(d: &Arc<Drome>) {
    let ended = match d.db.claims_ended_by(crate::db::clock()) {
        Ok(rows) => rows,
        Err(e) => return d.log(format!("the claims could not be read: {e}")),
    };
    for row in ended {
        let key = (row.job.clone(), row.attempt.clone());
        let a = {
            let r = d.runners.lock().unwrap();
            if r.unrecordable.contains(&key) {
                continue;
            }
            r.claimed.get(&row.attempt).cloned()
        };
        let a = match a {
            Some(a) => a,
            None => match runner::attempt_of(d, &row.job, &node_of(d, &row.job, &row.attempt), &row.attempt) {
                Ok(a) => a,
                Err(e) => {
                    d.log(format!("{}: its lapsed claim names no attempt drome can build: {e}", row.attempt));
                    d.runners.lock().unwrap().unrecordable.insert(key);
                    continue;
                }
            },
        };
        lapse(d, &a).await;
    }
}

fn node_of(d: &Drome, job: &str, attempt: &str) -> String {
    d.db.records_where(job, crate::records::AttemptStarted::KIND, "attempt", attempt)
        .ok()
        .and_then(|r| r.last().and_then(|(_, _, b)| b["node"].as_str().map(str::to_string)))
        .unwrap_or_default()
}

/// Looks for lapses every 250 ms, and offers again the attempts waiting for resources.
pub fn spawn(d: &Arc<Drome>) {
    let d = d.clone();
    tokio::spawn(async move {
        loop {
            tokio::time::sleep(LAPSE_CHECK).await;
            {
                let _leases = d.leases.lock().await;
                check_lapses(&d).await;
            }
            check_waits(&d).await;
            wake_waiting(&d);
        }
    });
}

/// The clock seam moved the clock on, from `before`: every claim live then whose renewals are not
/// stopped is renewed at the new time, and then lapses are checked, so an advance lapses exactly
/// the leases of runners that stopped renewing (ARCHITECTURE.md, "The clock moves").
#[cfg(feature = "test-seams")]
pub async fn clock_moved(d: &Arc<Drome>, before: SystemTime) {
    let live = d.db.claims_live_at(before).unwrap_or_default();
    for row in live {
        let a = d.runners.lock().unwrap().claimed.get(&row.attempt).cloned();
        let Some(a) = a.filter(|a| a.job == row.job && !a.renewals_stopped.load(Ordering::SeqCst)) else { continue };
        renew(d, &a, row.generation, Some(before)).await;
    }
    check_lapses(d).await;
}

/// The clock seam, with the lease lock held for all of it: the clock moves, the live claims are
/// renewed and lapses are checked, with no renewal or lapse check between.
#[cfg(feature = "test-seams")]
pub async fn advance_clock(d: &Arc<Drome>, ms: i64) {
    {
        let _leases = d.leases.lock().await;
        let before = crate::db::clock();
        if let Err(e) = d.db.advance_clock(ms) {
            d.log(format!("the clock's advance could not be stored: {e}"));
        }
        clock_moved(d, before).await;
    }
    wake(d);
}

/// The attempt of `node` a runner holds a claim on now: its latest one.
#[cfg(feature = "test-seams")]
fn current(d: &Drome, job: &str, node: &str) -> Result<Arc<Attempt>, String> {
    let last = d.db.attempts(job, node).map_err(|e| e.to_string())?.pop().ok_or_else(|| format!("{node} has no attempt"))?;
    d.runners.lock().unwrap().claimed.get(&last.attempt).cloned().ok_or_else(|| format!("{} is held by no runner of this drome", last.attempt))
}

/// Stops the renewals of the claim on `node`'s current attempt, and its runner's driving of it,
/// as if the runner were lost; its unit keeps running (FS-207). Returns the attempt.
#[cfg(feature = "test-seams")]
pub fn stop_renewals(d: &Drome, job: &str, node: &str) -> Result<String, String> {
    let a = current(d, job, node)?;
    a.renewals_stopped.store(true, Ordering::SeqCst);
    d.log(format!("{}: its runner stops renewing its claim, and stops driving it", a.id));
    Ok(a.id.clone())
}

/// The runner whose renewals were stopped comes back and renews its claim at once: renewed, it
/// goes on as before; refused, it stops its unit and appends nothing more. Returns the renewal's
/// outcome and, when refused, why.
#[cfg(feature = "test-seams")]
pub async fn resume_renewals(d: &Arc<Drome>, job: &str, node: &str) -> Result<(bool, &'static str), String> {
    // The runner that stopped: its claim may have lapsed, and a later attempt of the node started.
    let stopped = d.runners.lock().unwrap().claimed.values().find(|a| a.job == job && a.node == node && a.renewals_stopped.load(Ordering::SeqCst)).cloned();
    let a = match stopped {
        Some(a) => a,
        None => current(d, job, node)?,
    };
    let generation = claim_of(&a).ok_or_else(|| format!("{} holds no claim", a.id))?;
    let got = {
        let _leases = d.leases.lock().await;
        a.renewals_stopped.store(false, Ordering::SeqCst);
        renew(d, &a, generation, None).await
    };
    if got == Renewal::Renewed {
        spawn_renewals(d, &a, generation);
        return Ok((true, ""));
    }
    let lapsed = d.db.claim_of(&a.job, &a.id).ok().flatten().is_some_and(|c| c.state == "lapsed" && c.generation == generation);
    Ok((false, if lapsed || got == Renewal::Expired { "lease-lapsed" } else { "claim-released" }))
}

/// Ends every claim the previous run of drome held on the job's attempts, before any lapse is
/// checked: a restart is not a lapse (ARCHITECTURE.md, "A restart is not a lapse").
pub fn release_after_restart(d: &Drome, job: &str) -> Result<(), String> {
    let held = d.db.held_claims(job).map_err(|e| e.to_string())?;
    if held.is_empty() {
        return Ok(());
    }
    let recs: Vec<_> = held
        .iter()
        .map(|c| Lease { attempt: c.attempt.clone(), runner: c.runner.clone(), generation: c.generation, op: "release".into(), until: None, gpus: None, resources: None }.record())
        .collect();
    d.db.append(job, "", &recs).map_err(|e| format!("releasing the claims of {job}: {e}"))?;
    d.log(format!("{job}: {} claims of the previous run released", recs.len()));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// OQ-21: with a 10 s lease, renewals are due every 2.5 s from the claim; one late by 1.7 s,
    /// as on a loaded drome-ci, leaves the next due where it was, so no gap reaches half a lease;
    /// and one so late that the next was due already is followed 2.5 s after it, not at once.
    #[test]
    fn renewals_are_due_a_quarter_lease_after_the_last_was_due() {
        let t0 = SystemTime::UNIX_EPOCH + Duration::from_secs(1_000);
        let every = Duration::from_secs(10) / 4;
        let ms = |n: u64| Duration::from_millis(n);
        let first = t0 + every;
        // On time: the next is a quarter lease on.
        assert_eq!(next_due(first, every, first + ms(5)), first + every);
        // Late by 1.7 s: the next stays due at 5 s, 0.8 s after the late one ran.
        let late = next_due(first, every, first + ms(1_700));
        assert_eq!(late, t0 + ms(5_000));
        // The gap from the claim to the second renewal is 5 s at most, and between the late one
        // and the next 0.8 s: no gap reaches half the lease when each runs late by under 2.5 s.
        assert!(late.duration_since(t0).unwrap() <= Duration::from_secs(5));
        // Late by 3 s: the next would be due already, so it is due 2.5 s after the late one ran.
        let ran = first + ms(3_000);
        assert_eq!(next_due(first, every, ran), ran + every);
        // A run of renewals each on time keeps to the grid from the claim.
        let mut due = first;
        for k in 2..10u32 {
            due = next_due(due, every, due + ms(40));
            assert_eq!(due, t0 + every * k);
        }
    }

    #[test]
    fn reserved_runners_serve_the_next_job_of_their_name_once_released() {
        let mut r = Runners::new(1);
        assert_eq!(r.ordinary, vec!["runner-1"]);
        let first = r.reserve("j1", 2);
        let second = r.reserve("j1", 2);
        assert_eq!(first, vec!["runner-2", "runner-3"]);
        assert_eq!(second, vec!["runner-4", "runner-5"]);
        r.bind("j1", "job-a");
        r.bind("j1", "job-b");
        r.bind("j1", "job-c");
        assert_eq!(r.eligible("job-a"), None);
        assert_eq!(r.eligible("job-c"), Some(vec!["runner-1".to_string()]));
        r.groups[0].released = true;
        assert_eq!(r.eligible("job-a"), Some(first));
        assert_eq!(r.eligible("job-b"), None);
    }
}
