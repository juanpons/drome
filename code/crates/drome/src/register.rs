// SPDX-License-Identifier: Apache-2.0

//! The register of every unit drome made (ARCHITECTURE.md, "drome's API, for issue #134"): an
//! attempt's, a sandbox's, a Check's, and one made to take back a shim (OQ-20). A unit enters it
//! before its container is created and leaves it once its task, container and snapshot are gone.
//!
//! It also counts the creations and removals in progress, so that a clean stop can mark drome
//! stopping, wait for each of them to return, and then remove what the register still holds.
//!
//! And it guards each unit's removal (fixes-21, FS-979): one removal of a unit at a time, a
//! second one waiting for the first and given its result, and a unit this run has removed asking
//! containerd for nothing again. A unit given up (FS-980) gives that result to later removals,
//! but for the clean stop's, which tries it again.
use std::collections::{BTreeSet, HashMap, HashSet};
use std::sync::{Arc, Mutex};

use tokio::sync::watch;

type Outcome = Option<Result<(), String>>;

#[derive(Default)]
struct Inner {
    units: BTreeSet<String>,
    busy: usize,
    stopping: bool,
    /// The removals in progress, by unit: what each will come to.
    removals: HashMap<String, watch::Receiver<Outcome>>,
    /// The units this run has removed, until one of the same id is created again.
    gone: HashSet<String>,
    /// The units this run has given up, with why.
    given_up: HashMap<String, String>,
}

/// What a removal of a unit is to do.
pub enum Removal {
    /// This run has removed it already: nothing to ask.
    Gone,
    /// This run has given it up: nothing to ask, and this was why.
    GivenUp(String),
    /// Another removal of it is in progress: its result is this one's.
    Wait(watch::Receiver<Outcome>),
    /// This removal is the one: it says what it came to with `First::done`.
    First(First),
}

/// The one removal of a unit in progress. Dropped without `done`, as when its caller gave up
/// waiting, it lets the next removal of the unit be the one.
pub struct First {
    register: Arc<Register>,
    unit: String,
    tx: Option<watch::Sender<Outcome>>,
}

impl First {
    /// Its result: given to every removal that waited for it; and, removed, the unit leaves the
    /// register and is known gone.
    pub fn done(mut self, result: Result<(), String>) {
        {
            let mut i = self.register.inner.lock().unwrap();
            i.removals.remove(&self.unit);
            match &result {
                Ok(()) => {
                    i.units.remove(&self.unit);
                    i.given_up.remove(&self.unit);
                    i.gone.insert(self.unit.clone());
                }
                Err(e) => {
                    i.given_up.insert(self.unit.clone(), e.clone());
                }
            }
        }
        if let Some(tx) = self.tx.take() {
            let _ = tx.send(Some(result));
        }
    }
}

impl Drop for First {
    fn drop(&mut self) {
        if self.tx.is_some() {
            self.register.inner.lock().unwrap().removals.remove(&self.unit);
        }
    }
}

#[derive(Default)]
pub struct Register {
    inner: Mutex<Inner>,
    idle: tokio::sync::Notify,
    stop: tokio::sync::Notify,
}

/// A creation or removal in progress: counted until dropped.
pub struct Busy(Arc<Register>);

impl Drop for Busy {
    fn drop(&mut self) {
        let mut i = self.0.inner.lock().unwrap();
        i.busy -= 1;
        if i.busy == 0 {
            self.0.idle.notify_waiters();
        }
    }
}

impl Register {
    /// Enters `unit` before its container is created, and counts its creation until the guard
    /// is dropped. Refused once drome is stopping: nothing new is created then.
    pub fn creating(self: &Arc<Self>, unit: &str) -> Result<Busy, String> {
        let mut i = self.inner.lock().unwrap();
        if i.stopping {
            return Err(format!("drome is stopping: the unit {unit} is not created"));
        }
        i.units.insert(unit.into());
        i.gone.remove(unit);
        i.given_up.remove(unit);
        i.busy += 1;
        Ok(Busy(self.clone()))
    }

    /// Begins a removal of `unit`: the one, one to wait for, or none needed. `again`, as the
    /// clean stop asks, tries a unit this run has given up once more.
    pub fn begin_removal(self: &Arc<Self>, unit: &str, again: bool) -> Removal {
        let mut i = self.inner.lock().unwrap();
        if i.gone.contains(unit) {
            return Removal::Gone;
        }
        if let (false, Some(why)) = (again, i.given_up.get(unit)) {
            return Removal::GivenUp(why.clone());
        }
        if let Some(rx) = i.removals.get(unit) {
            return Removal::Wait(rx.clone());
        }
        let (tx, rx) = watch::channel(None);
        i.removals.insert(unit.into(), rx);
        Removal::First(First { register: self.clone(), unit: unit.into(), tx: Some(tx) })
    }

    /// Counts a removal until the guard is dropped. Never refused: a stop waits for it.
    pub fn removing(self: &Arc<Self>) -> Busy {
        self.inner.lock().unwrap().busy += 1;
        Busy(self.clone())
    }

    /// `unit`'s task, container and snapshot are gone.
    pub fn removed(&self, unit: &str) {
        self.inner.lock().unwrap().units.remove(unit);
    }

    pub fn is_stopping(&self) -> bool {
        self.inner.lock().unwrap().stopping
    }

    /// Returns once drome is stopping: what a hold waits on besides its release.
    pub async fn stopped(&self) {
        loop {
            let notified = self.stop.notified();
            if self.is_stopping() {
                return;
            }
            notified.await;
        }
    }

    /// Marks drome stopping, so that nothing new is created; waits for every creation and removal
    /// in progress to return; and answers the units the register still holds.
    pub async fn stop(&self) -> Vec<String> {
        self.inner.lock().unwrap().stopping = true;
        self.stop.notify_waiters();
        loop {
            let notified = self.idle.notified();
            {
                let i = self.inner.lock().unwrap();
                if i.busy == 0 {
                    return i.units.iter().cloned().collect();
                }
            }
            notified.await;
        }
    }

    /// Forgets that `units` were removed, once nothing will remove them again: an attempt's,
    /// after its clean-up. A unit given up stays given up.
    pub fn forget(&self, units: &[String]) {
        let mut i = self.inner.lock().unwrap();
        for u in units {
            i.gone.remove(u);
        }
    }

    /// The units held now.
    pub fn units(&self) -> Vec<String> {
        self.inner.lock().unwrap().units.iter().cloned().collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    #[tokio::test]
    async fn a_unit_is_held_from_its_creation_until_it_is_removed() {
        let r = Arc::new(Register::default());
        let busy = r.creating("j1-a1-u0001").unwrap();
        drop(busy);
        assert_eq!(r.units(), vec!["j1-a1-u0001".to_string()]);
        let busy = r.removing();
        r.removed("j1-a1-u0001");
        drop(busy);
        assert!(r.units().is_empty());
    }

    #[tokio::test]
    async fn nothing_is_created_once_drome_is_stopping() {
        let r = Arc::new(Register::default());
        assert!(r.stop().await.is_empty());
        assert!(r.creating("j1-a1-k0001").is_err());
        assert!(r.units().is_empty());
        // A removal is still counted, and never refused.
        drop(r.removing());
    }

    #[tokio::test]
    async fn a_stop_waits_for_a_creation_in_progress_and_answers_its_unit() {
        let r = Arc::new(Register::default());
        let busy = r.creating("j1-a1-k0001").unwrap();
        let stopping = tokio::spawn({
            let r = r.clone();
            async move { r.stop().await }
        });
        // The creation sees the stop, as a hold does, and returns.
        tokio::time::timeout(Duration::from_secs(1), r.stopped()).await.expect("the stop is seen");
        tokio::time::sleep(Duration::from_millis(50)).await;
        assert!(!stopping.is_finished(), "the stop waited for the creation");
        drop(busy);
        let left = tokio::time::timeout(Duration::from_secs(1), stopping).await.unwrap().unwrap();
        assert_eq!(left, vec!["j1-a1-k0001".to_string()]);
    }

    #[tokio::test]
    async fn a_stop_waits_for_a_removal_in_progress() {
        let r = Arc::new(Register::default());
        drop(r.creating("j1-a1-u0001").unwrap());
        let busy = r.removing();
        let stopping = tokio::spawn({
            let r = r.clone();
            async move { r.stop().await }
        });
        tokio::time::sleep(Duration::from_millis(50)).await;
        assert!(!stopping.is_finished());
        r.removed("j1-a1-u0001");
        drop(busy);
        let left = tokio::time::timeout(Duration::from_secs(1), stopping).await.unwrap().unwrap();
        assert!(left.is_empty());
    }

    #[tokio::test]
    async fn a_second_removal_waits_for_the_first_and_gets_its_result() {
        let r = Arc::new(Register::default());
        drop(r.creating("u1").unwrap());
        let Removal::First(first) = r.begin_removal("u1", false) else { panic!("the first removal is the one") };
        let Removal::Wait(mut rx) = r.begin_removal("u1", false) else { panic!("a second waits") };
        first.done(Err("given up".into()));
        let got = rx.wait_for(|o| o.is_some()).await.unwrap().clone();
        assert_eq!(got, Some(Err("given up".into())));
        // Given up, it stays in the register; a later removal is given that, and the stop's tries again.
        assert_eq!(r.units(), vec!["u1".to_string()]);
        assert!(matches!(r.begin_removal("u1", false), Removal::GivenUp(why) if why == "given up"));
        let Removal::First(first) = r.begin_removal("u1", true) else { panic!("tried again") };
        first.done(Ok(()));
        assert!(r.units().is_empty());
        assert!(matches!(r.begin_removal("u1", false), Removal::Gone));
        // A unit made again under the same id is removed again.
        drop(r.creating("u1").unwrap());
        assert!(matches!(r.begin_removal("u1", false), Removal::First(_)));
    }

    #[tokio::test]
    async fn a_removal_dropped_unfinished_lets_the_next_be_the_one() {
        let r = Arc::new(Register::default());
        let Removal::First(first) = r.begin_removal("u2", false) else { panic!() };
        let Removal::Wait(mut rx) = r.begin_removal("u2", false) else { panic!() };
        drop(first);
        assert!(rx.wait_for(|o| o.is_some()).await.is_err(), "its waiter sees it dropped");
        assert!(matches!(r.begin_removal("u2", false), Removal::First(_)));
    }
}
