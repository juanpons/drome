// SPDX-License-Identifier: Apache-2.0

//! How many calls a Model takes at once (ARCHITECTURE.md, "drome's API, from area 3.5";
//! FUNCTIONAL-SPECS.md, 3.5, FS-701 to FS-703).
//!
//! - **One queue per server**: keyed by the pair (`endpoint`, `model`), across every project and
//!   version, its limit the smallest `concurrency` any registered Model version naming the pair
//!   declares (`limit`), read again at each request, so a Model applied since counts.
//! - **A slot is taken before a request is sent**, and given back when the request settles,
//!   however it settles: dropping the `Slot` gives it back. Requests wait in the order they asked
//!   (`take`), whatever their job; one that stops waiting, its attempt ended, leaves the queue.
use std::collections::{HashMap, VecDeque};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};

use serde_json::Value;

use crate::Drome;

type Key = (String, String);

struct Waiter {
    granted: AtomicBool,
    notify: tokio::sync::Notify,
}

#[derive(Default)]
struct Queue {
    open: usize,
    limit: usize,
    waiting: VecDeque<Arc<Waiter>>,
}

impl Queue {
    /// Lets in the first waiters while there is room.
    fn grant(&mut self) {
        while self.open < self.limit {
            let Some(w) = self.waiting.pop_front() else { break };
            self.open += 1;
            w.granted.store(true, Ordering::SeqCst);
            w.notify.notify_one();
        }
    }
}

static QUEUES: Mutex<Option<HashMap<Key, Queue>>> = Mutex::new(None);

fn with<T>(key: &Key, f: impl FnOnce(&mut Queue) -> T) -> T {
    let mut all = QUEUES.lock().unwrap();
    f(all.get_or_insert_with(HashMap::new).entry(key.clone()).or_default())
}

/// The attempts with a request waiting for a slot, each with the Model it asked (5.27, FS-760):
/// what `view` shows as a node's `waitingFor`.
static WAITING_FOR: Mutex<Option<HashMap<String, String>>> = Mutex::new(None);

/// While held, `attempt` is shown waiting for `model`; no longer once dropped.
pub struct Marked {
    attempt: String,
}

impl Drop for Marked {
    fn drop(&mut self) {
        if let Some(m) = WAITING_FOR.lock().unwrap().as_mut() {
            m.remove(&self.attempt);
        }
    }
}

/// Marks `attempt` as waiting for a slot of `model` until the mark is dropped.
pub fn mark(attempt: &str, model: &str) -> Marked {
    WAITING_FOR.lock().unwrap().get_or_insert_with(HashMap::new).insert(attempt.to_string(), model.to_string());
    Marked { attempt: attempt.to_string() }
}

/// The Model `attempt` has a request waiting for, if any.
pub fn waiting_for(attempt: &str) -> Option<String> {
    WAITING_FOR.lock().unwrap().as_ref().and_then(|m| m.get(attempt).cloned())
}

/// The server a Model's requests go to: its `endpoint` and `model`.
pub fn key(spec: &Value) -> Key {
    (spec["endpoint"].as_str().unwrap_or_default().trim_end_matches('/').to_string(), spec["model"].as_str().unwrap_or_default().to_string())
}

/// The limit on requests in flight to `key`'s server: the smallest `concurrency` among the
/// registered Model versions naming it, in any project (FS-702); None when none declares one.
pub fn limit(d: &Drome, key: &Key) -> Option<usize> {
    let models = d.db.manifests("Model").ok()?;
    models.iter().filter(|m| self::key(&m["spec"]) == *key).filter_map(|m| m["spec"]["concurrency"].as_u64()).min().map(|n| n.max(1) as usize)
}

/// A request's place among those in flight to its server: given back when dropped.
pub struct Slot {
    key: Key,
}

impl Drop for Slot {
    fn drop(&mut self) {
        with(&self.key, |q| {
            q.open = q.open.saturating_sub(1);
            q.grant();
        });
    }
}

/// A place in the queue not yet granted: leaves it when dropped, or gives back the slot it was
/// granted meanwhile.
struct Waiting {
    key: Key,
    waiter: Arc<Waiter>,
    done: bool,
}

impl Drop for Waiting {
    fn drop(&mut self) {
        if self.done {
            return;
        }
        with(&self.key, |q| {
            if self.waiter.granted.load(Ordering::SeqCst) {
                q.open = q.open.saturating_sub(1);
                q.grant();
            } else {
                q.waiting.retain(|w| !Arc::ptr_eq(w, &self.waiter));
            }
        });
    }
}

/// A slot for a request to `key`'s server under `limit`, once one is free and every request that
/// asked before has had its own: first in, first out (FS-701).
pub async fn take(key: Key, limit: usize) -> Slot {
    let waiter = with(&key, |q| {
        q.limit = limit;
        if q.open < q.limit && q.waiting.is_empty() {
            q.open += 1;
            return None;
        }
        let w = Arc::new(Waiter { granted: AtomicBool::new(false), notify: tokio::sync::Notify::new() });
        q.waiting.push_back(w.clone());
        // A limit raised since lets the first in at once.
        q.grant();
        Some(w)
    });
    let Some(waiter) = waiter else { return Slot { key } };
    let mut place = Waiting { key: key.clone(), waiter: waiter.clone(), done: false };
    while !waiter.granted.load(Ordering::SeqCst) {
        waiter.notify.notified().await;
    }
    place.done = true;
    Slot { key }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn k(n: &str) -> Key {
        ("http://q".into(), n.into())
    }

    #[tokio::test]
    async fn requests_wait_in_order_and_a_slot_is_given_back_when_dropped() {
        let key = k("fifo");
        let first = take(key.clone(), 1).await;
        let order = Arc::new(Mutex::new(Vec::new()));
        let mut handles = Vec::new();
        for i in 0..3 {
            let (key, order) = (key.clone(), order.clone());
            handles.push(tokio::spawn(async move {
                let _s = take(key, 1).await;
                order.lock().unwrap().push(i);
                tokio::time::sleep(std::time::Duration::from_millis(10)).await;
            }));
            tokio::time::sleep(std::time::Duration::from_millis(10)).await;
        }
        drop(first);
        for h in handles {
            h.await.unwrap();
        }
        assert_eq!(*order.lock().unwrap(), vec![0, 1, 2]);
        assert_eq!(with(&key, |q| q.open), 0);
    }

    #[tokio::test]
    async fn a_waiter_that_stops_waiting_leaves_the_queue() {
        let key = k("cancel");
        let first = take(key.clone(), 1).await;
        let waiting = tokio::time::timeout(std::time::Duration::from_millis(20), take(key.clone(), 1)).await;
        assert!(waiting.is_err());
        assert_eq!(with(&key, |q| q.waiting.len()), 0);
        drop(first);
        let _again = take(key.clone(), 1).await;
        assert_eq!(with(&key, |q| q.open), 1);
    }
}
