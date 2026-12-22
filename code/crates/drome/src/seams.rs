// SPDX-License-Identifier: Apache-2.0

//! The seams of areas 1.1 to 3.1 (ARCHITECTURE.md, "Seams", "The seams area 1.2 adds",
//! "Publishing, and stopping in the middle of it", "The seam area 1.5 adds", "The seam area 2.1
//! adds", "The seam area 2.2 adds"): crash points, at a call or at a step of publishing, a log
//! that refuses appends, runtime profiles that start units without one isolation feature, or fail
//! to start them, a hold on the checking of an output, a hold on an attempt at its output, and,
//! from area 9.1, a hold on an attempt before a given step request, and, from fixes-3, a hold on a
//! Check's unit between its creation and its start. Their code exists only under the feature `test-seams`; a release build has
//! nothing to arm and nothing that stops, and its API refuses every seam operation (FS-341).
//!
//! A crash point is P1 to P4 of one call (FUNCTIONAL-SPECS.md, "Terms"). drome passes each call
//! through `at` at every point, with the call's ordinal among its node's calls to that target;
//! an armed stop that matches exits at once, with status 3 and no clean-up.

/// The four points of one call, and the three steps of publishing an output (1.4).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Point {
    P1,
    P2,
    P3,
    P4,
    /// Just after step n of publishing: 1 the output stored, 2 the checks recorded, 3 the
    /// publication appended (FS-87).
    Publication(u8),
    /// During the unpack of a node's image for its unit: its first layer's extraction written,
    /// not committed (FS-560).
    Unpack,
    /// At the same moment, held: drome does not exit, and that unpack stays where it is, its
    /// extraction uncommitted and drome alive and serving, until drome is stopped (FS-865).
    UnpackHeld,
}

impl Point {
    pub fn parse(text: &str) -> Option<Point> {
        match text {
            "P1" => Some(Point::P1),
            "P2" => Some(Point::P2),
            "P3" => Some(Point::P3),
            "P4" => Some(Point::P4),
            _ => None,
        }
    }
}

/// Which call a point is at: the job (by id and by manifest name), the node, the target — a
/// tool or a model, by name — and which of the node's calls to that target it is, from 1.
#[derive(Clone, Debug)]
pub struct At<'a> {
    pub job_id: &'a str,
    pub job_name: &'a str,
    pub node: &'a str,
    pub target: &'a str,
    pub nth: u64,
}

#[cfg(feature = "test-seams")]
mod armed {
    use super::*;
    use std::sync::Mutex;

    #[derive(Clone, Debug)]
    pub struct Arm {
        pub job: String,
        pub node: String,
        pub target: String,
        pub point: Point,
        pub nth: u64,
        pub after_chunks: Option<u64>,
    }

    impl Arm {
        pub fn matches(&self, at: &At) -> bool {
            (self.job == at.job_name || self.job == at.job_id)
                && self.node == at.node
                && self.target == at.target
                && self.nth == at.nth
        }
    }

    #[derive(Default)]
    pub struct Seams {
        arms: Mutex<Vec<Arm>>,
        without: Mutex<Option<String>>,
        unit_start: Mutex<u64>,
        /// Nodes, by job id and name, the checking of whose next output is held (FS-130).
        holds: Mutex<std::collections::HashSet<(String, String)>>,
        /// Nodes, by job id and name, whose attempts are held at their output (FS-135): all of
        /// them, or, with a branch, only that branch's (3.1).
        outputs: Mutex<std::collections::HashSet<(String, String, Option<u64>)>>,
        /// Hosts made unavailable: drome can neither read nor delete the detail they hold (6.5).
        unavailable: Mutex<std::collections::HashSet<String>>,
        /// Nodes, by the job's manifest name or id, whose running attempt is held before its nth
        /// step request is assembled (9.1).
        requests: Mutex<std::collections::HashSet<(String, String, u64)>>,
        /// Checks, by the job's manifest name or id, the node and the Check's name, whose unit is
        /// held created and not started (fixes-3, issue #134).
        units: Mutex<std::collections::HashSet<(String, String, String)>>,
        /// The seam "Removals" (fixes-21): how long each attempt's clean-up, and each unit's
        /// removal once begun, waits first; and how the first deletions of each unit's task fail,
        /// with how many each unit has asked.
        cleanup_delay: Mutex<Option<std::time::Duration>>,
        removal_delay: Mutex<Option<std::time::Duration>>,
        task_deletes: Mutex<Option<(u64, crate::containerd::DeleteFault)>>,
        deletions: Mutex<std::collections::HashMap<String, u64>>,
    }

    impl Seams {
        /// Holds the unit that runs `check` on `node`'s output between the creation of its task
        /// and its start, until released or drome stops.
        pub fn hold_unit(&self, job: &str, node: &str, check: &str) {
            self.units.lock().unwrap().insert((job.into(), node.into(), check.into()));
        }

        pub fn release_unit(&self, job: &str, node: &str, check: &str) {
            self.units.lock().unwrap().remove(&(job.to_string(), node.to_string(), check.to_string()));
        }

        /// Waits while the unit of `check` on `node`'s output, of the job `job_id` named
        /// `job_name`, is held, or until `stopped` returns.
        pub async fn creating_unit(&self, job_id: &str, job_name: &str, node: &str, check: &str, stopped: impl std::future::Future<Output = ()>) {
            let held = || {
                let u = self.units.lock().unwrap();
                [job_name, job_id].iter().any(|j| u.contains(&(j.to_string(), node.to_string(), check.to_string())))
            };
            if !held() {
                return;
            }
            let released = async {
                while held() {
                    tokio::time::sleep(std::time::Duration::from_millis(50)).await;
                }
            };
            tokio::select! { _ = released => {}, _ = stopped => {} }
        }

        /// Holds `node`'s running attempt before its `n`th step request, until released.
        pub fn hold_request(&self, job: &str, node: &str, n: u64) {
            self.requests.lock().unwrap().insert((job.into(), node.into(), n));
        }

        pub fn release_request(&self, job: &str, node: &str, n: u64) {
            self.requests.lock().unwrap().remove(&(job.to_string(), node.to_string(), n));
        }

        /// Waits while the attempt of `node` of the job `job_id`, named `job_name`, is held before
        /// its `n`th step request, or until `ended` says it ended in the meantime.
        pub async fn before_request(&self, job_id: &str, job_name: &str, node: &str, n: u64, ended: impl Fn() -> bool) {
            let held = || {
                let r = self.requests.lock().unwrap();
                [job_name, job_id].iter().any(|j| r.contains(&(j.to_string(), node.to_string(), n)))
            };
            while !ended() && held() {
                tokio::time::sleep(std::time::Duration::from_millis(50)).await;
            }
        }

        /// Makes `host` unavailable to drome, or available again.
        pub fn set_host_unavailable(&self, host: &str, unavailable: bool) {
            let mut hosts = self.unavailable.lock().unwrap();
            if unavailable {
                hosts.insert(host.into());
            } else {
                hosts.remove(host);
            }
        }

        /// Whether `host` is unavailable to drome.
        pub fn host_unavailable(&self, host: &str) -> bool {
            self.unavailable.lock().unwrap().contains(host)
        }

        /// Holds `node`'s attempts at their output, or only those of `branch`, running, until
        /// released: an attempt's `POST /v1/output` is not answered, and nothing is stored,
        /// meanwhile.
        pub fn hold_attempt(&self, job: &str, node: &str, branch: Option<u64>) {
            self.outputs.lock().unwrap().insert((job.into(), node.into(), branch));
        }

        pub fn release_attempt(&self, job: &str, node: &str, branch: Option<u64>) {
            self.outputs.lock().unwrap().remove(&(job.to_string(), node.to_string(), branch));
        }

        /// Waits while the attempts of `node`, or those of its branch `branch`, are held at their
        /// output, or until `ended` says the attempt ended in the meantime.
        pub async fn handing_over(&self, job: &str, node: &str, branch: u64, ended: impl Fn() -> bool) {
            let held = |b: Option<u64>| self.outputs.lock().unwrap().contains(&(job.to_string(), node.to_string(), b));
            while !ended() && (held(None) || held(Some(branch))) {
                tokio::time::sleep(std::time::Duration::from_millis(50)).await;
            }
        }

        /// Holds the checking of the next output of `node` after publication step 1, until it is
        /// released.
        pub fn hold_check(&self, job: &str, node: &str) {
            self.holds.lock().unwrap().insert((job.into(), node.into()));
        }

        pub fn release_check(&self, job: &str, node: &str) {
            self.holds.lock().unwrap().remove(&(job.to_string(), node.to_string()));
        }

        /// Waits while the checking of `node`'s output is held.
        pub async fn checking(&self, job: &str, node: &str) {
            let key = (job.to_string(), node.to_string());
            while self.holds.lock().unwrap().contains(&key) {
                tokio::time::sleep(std::time::Duration::from_millis(50)).await;
            }
        }

        /// From now on, each attempt's clean-up waits `seconds` before it does anything.
        pub fn delay_cleanup(&self, seconds: f64) {
            *self.cleanup_delay.lock().unwrap() = Some(std::time::Duration::from_secs_f64(seconds));
        }

        /// From now on, each removal of a unit, once begun, waits `seconds` before it asks
        /// containerd for anything.
        pub fn delay_removal(&self, seconds: f64) {
            *self.removal_delay.lock().unwrap() = Some(std::time::Duration::from_secs_f64(seconds));
        }

        /// From now on, the first `count` deletions of each unit's task fail as `when` says.
        pub fn task_delete_fails(&self, count: u64, when: crate::containerd::DeleteFault) {
            *self.task_deletes.lock().unwrap() = Some((count, when));
            self.deletions.lock().unwrap().clear();
        }

        pub async fn cleaning_up(&self) {
            let delay = *self.cleanup_delay.lock().unwrap();
            if let Some(delay) = delay {
                tokio::time::sleep(delay).await;
            }
        }

        pub async fn removing(&self) {
            let delay = *self.removal_delay.lock().unwrap();
            if let Some(delay) = delay {
                tokio::time::sleep(delay).await;
            }
        }

        /// Whether this deletion of `unit`'s task is to fail, and how; counts it.
        pub fn task_delete_fault(&self, unit: &str) -> Option<crate::containerd::DeleteFault> {
            let (count, when) = (*self.task_deletes.lock().unwrap())?;
            let mut asked = self.deletions.lock().unwrap();
            let n = asked.entry(unit.to_string()).or_default();
            *n += 1;
            (*n <= count).then_some(when)
        }

        /// Makes the next `count` units drome starts fail to start, as if the runtime had
        /// refused them (FS-92).
        pub fn unit_start_fails(&self, count: u64) {
            *self.unit_start.lock().unwrap() = count;
        }

        /// Whether the unit about to start is to fail to start; counts it if so.
        pub fn unit_start_fail(&self) -> bool {
            let mut n = self.unit_start.lock().unwrap();
            if *n == 0 {
                return false;
            }
            *n -= 1;
            true
        }

        /// Starts every unit from now on without `feature`.
        pub fn runtime_without(&self, feature: String) {
            *self.without.lock().unwrap() = Some(feature);
        }

        /// What units start with now.
        pub fn profile(&self) -> crate::units::Profile {
            crate::units::Profile { without: self.without.lock().unwrap().clone() }
        }

        pub fn arm(&self, arm: Arm) {
            self.arms.lock().unwrap().push(arm);
        }

        /// Stops drome if a stop is armed for this call at this point.
        pub fn at(&self, at: &At, point: Point) {
            let arms = self.arms.lock().unwrap();
            if let Some(a) = arms.iter().find(|a| a.point == point && a.after_chunks.is_none() && a.matches(at)) {
                stop(&format!("{point:?} of call {} of {} to {}", a.nth, a.node, a.target));
            }
        }

        /// Stops drome just after step `step` of publishing the output of `node`, if armed so.
        pub fn published(&self, job_id: &str, job_name: &str, node: &str, step: u8) {
            let at = At { job_id, job_name, node, target: "", nth: 1 };
            let arms = self.arms.lock().unwrap();
            if arms.iter().any(|a| a.point == Point::Publication(step) && a.matches(&at)) {
                stop(&format!("step {step} of publishing the output of {node}"));
            }
        }

        /// Whether a stop is armed during the unpack of `node`'s image.
        pub fn unpack_armed(&self, job_id: &str, job_name: &str, node: &str) -> bool {
            let at = At { job_id, job_name, node, target: "", nth: 1 };
            self.arms.lock().unwrap().iter().any(|a| matches!(a.point, Point::Unpack | Point::UnpackHeld) && a.matches(&at))
        }

        /// Stops drome during the unpack of `node`'s image, its first extraction written, if
        /// armed so (FS-560); or, armed with `hold`, keeps that unpack there for as long as
        /// drome runs, which goes on serving (FS-865).
        pub fn unpacking(&self, job_id: &str, job_name: &str, node: &str) {
            let at = At { job_id, job_name, node, target: "", nth: 1 };
            let held = self.arms.lock().unwrap().iter().any(|a| a.point == Point::UnpackHeld && a.matches(&at));
            if held {
                eprintln!("drome: crash point: holding the unpack of the image of {node}, its first layer extracted");
                // The unpack's own thread waits for good; what else it would have run goes to
                // the runtime's other threads.
                tokio::task::block_in_place(|| {
                    loop {
                        std::thread::park();
                    }
                });
            }
            if self.unpack_armed(job_id, job_name, node) {
                stop(&format!("the unpack of the image of {node}, its first layer extracted"));
            }
        }

        /// Stops drome once `chunks` chunks of a model response have arrived, if armed so.
        pub fn chunks(&self, at: &At, chunks: u64) {
            let arms = self.arms.lock().unwrap();
            if let Some(a) = arms
                .iter()
                .find(|a| a.point == Point::P3 && a.after_chunks.is_some_and(|k| chunks >= k) && a.matches(at))
            {
                stop(&format!("P3 of call {} of {} to {}, after {chunks} chunks", a.nth, a.node, a.target));
            }
        }
    }

    fn stop(what: &str) -> ! {
        eprintln!("drome: crash point: stopping at {what}");
        // At once and with no clean-up: no destructor, no flush, no unit stopped.
        unsafe { libc::_exit(3) }
    }
}

#[cfg(feature = "test-seams")]
pub use armed::{Arm, Seams};

#[cfg(not(feature = "test-seams"))]
#[derive(Default)]
pub struct Seams;

#[cfg(not(feature = "test-seams"))]
impl Seams {
    #[inline(always)]
    pub fn at(&self, _at: &At, _point: Point) {}
    #[inline(always)]
    pub fn chunks(&self, _at: &At, _chunks: u64) {}
    #[inline(always)]
    pub fn published(&self, _job_id: &str, _job_name: &str, _node: &str, _step: u8) {}
    #[inline(always)]
    pub fn unpack_armed(&self, _job_id: &str, _job_name: &str, _node: &str) -> bool {
        false
    }
    #[inline(always)]
    pub fn unpacking(&self, _job_id: &str, _job_name: &str, _node: &str) {}
    /// A release build holds nothing.
    #[inline(always)]
    pub async fn checking(&self, _job: &str, _node: &str) {}
    #[inline(always)]
    pub async fn handing_over(&self, _job: &str, _node: &str, _branch: u64, _ended: impl Fn() -> bool) {}
    #[inline(always)]
    pub async fn before_request(&self, _job_id: &str, _job_name: &str, _node: &str, _n: u64, _ended: impl Fn() -> bool) {}
    #[inline(always)]
    pub async fn creating_unit(&self, _job_id: &str, _job_name: &str, _node: &str, _check: &str, _stopped: impl std::future::Future<Output = ()>) {}
    /// A release build delays no clean-up or removal, and fails no deletion.
    #[inline(always)]
    pub async fn cleaning_up(&self) {}
    #[inline(always)]
    pub async fn removing(&self) {}
    #[inline(always)]
    pub fn task_delete_fault(&self, _unit: &str) -> Option<crate::containerd::DeleteFault> {
        None
    }
    /// A release build starts every unit it can.
    #[inline(always)]
    pub fn unit_start_fail(&self) -> bool {
        false
    }
    /// A release build starts every unit with every isolation feature.
    pub fn profile(&self) -> crate::units::Profile {
        crate::units::Profile::default()
    }
    /// A release build has no host control: every host it holds detail on is available.
    #[inline(always)]
    pub fn host_unavailable(&self, _host: &str) -> bool {
        false
    }
}

/// Whether this build holds the seams.
pub const BUILT: bool = cfg!(feature = "test-seams");

#[cfg(all(test, feature = "test-seams"))]
mod tests {
    use super::*;

    #[test]
    fn an_arm_matches_its_call_by_name_or_id() {
        let arm = Arm { job: "j1".into(), node: "n1".into(), target: "t".into(), point: Point::P2, nth: 2, after_chunks: None };
        let at = |job_id, job_name, nth| At { job_id, job_name, node: "n1", target: "t", nth };
        assert!(arm.matches(&at("jx", "j1", 2)));
        let by_id = Arm { job: "jx".into(), ..arm.clone() };
        assert!(by_id.matches(&at("jx", "j1", 2)));
        assert!(!arm.matches(&at("jx", "j1", 1)));
        assert!(!arm.matches(&at("jx", "j2", 2)));
    }

    #[test]
    fn a_unit_start_failure_is_counted_down() {
        let s = Seams::default();
        assert!(!s.unit_start_fail());
        s.unit_start_fails(2);
        assert!(s.unit_start_fail());
        assert!(s.unit_start_fail());
        assert!(!s.unit_start_fail());
    }

    #[test]
    fn the_first_deletions_of_each_units_task_fail() {
        use crate::containerd::DeleteFault;
        let s = Seams::default();
        assert_eq!(s.task_delete_fault("u1"), None);
        s.task_delete_fails(2, DeleteFault::Before);
        assert_eq!(s.task_delete_fault("u1"), Some(DeleteFault::Before));
        assert_eq!(s.task_delete_fault("u2"), Some(DeleteFault::Before));
        assert_eq!(s.task_delete_fault("u1"), Some(DeleteFault::Before));
        assert_eq!(s.task_delete_fault("u1"), None);
        assert_eq!(s.task_delete_fault("u2"), Some(DeleteFault::Before));
        assert_eq!(s.task_delete_fault("u2"), None);
    }

    #[test]
    fn a_publication_step_is_not_a_call_point() {
        let s = Seams::default();
        s.arm(Arm { job: "j1".into(), node: "n1".into(), target: String::new(), point: Point::Publication(2), nth: 1, after_chunks: None });
        // Neither another step, nor a call's point, nor another node stops drome.
        s.published("jx", "j1", "n1", 1);
        s.published("jx", "j1", "n2", 2);
        s.at(&At { job_id: "jx", job_name: "j1", node: "n1", target: "", nth: 1 }, Point::P2);
    }
}
