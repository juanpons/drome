// SPDX-License-Identifier: Apache-2.0

//! What unit tests share: a drome on a state directory of their own, which serves no API and
//! reaches no containerd, so a test drives its parts directly.
use std::path::Path;
use std::sync::{Arc, Mutex};

use serde_json::{Value, json};

use crate::{Drome, admission, containerd, db, detail, store};

/// The user a test applies manifests as: the owner.
pub const OWNER: &str = "owner";

/// A drome on `state`, whose owner is `OWNER`, with a base policy's channel `ch` and question
/// deadline, so that a job under any policy is admitted (FS-354, FS-225).
pub fn drome(state: &Path) -> Arc<Drome> {
    drome_on(state, Default::default())
}

/// `drome`, on a host offering `inventory` (7.3).
pub fn drome_on(state: &Path, inventory: crate::resources::Inventory) -> Arc<Drome> {
    let d = Arc::new(Drome {
        instance: "test-instance".into(),
        state: state.to_path_buf(),
        db: db::Db::open(&state.join("drome.db")).unwrap(),
        store: store::Store::open(&state.join("store")).unwrap(),
        details: detail::Details::open(state).unwrap(),
        host: "test-host".into(),
        ctrd: containerd::Containerd::unconnected(&state.join("no-containerd.sock")),
        agent_image: containerd::Image { name: String::new(), digest: String::new(), chain_id: String::new(), config: Value::Null },
        loop_path: state.join("drome-loop"),
        http: reqwest::Client::builder().no_proxy().build().unwrap(),
        admission: admission::Admission::new(),
        seams: Default::default(),
        attempts: Mutex::new(Default::default()),
        units: Mutex::new(Default::default()),
        tokens: Mutex::new(Default::default()),
        killed: Mutex::new(Default::default()),
        made: Default::default(),
        stopping: Default::default(),
        starting: Mutex::new(()),
        deferred: Mutex::new(Default::default()),
        staleness: Mutex::new(()),
        complaints: Mutex::new(()),
        retention: Default::default(),
        agora: None,
        runners: Mutex::new(crate::claims::Runners::new(1)),
        inventory,
        ledger: Mutex::new(Default::default()),
        waking: Default::default(),
        leases: Default::default(),
        scheduling_agent: None,
        owner: Some(OWNER.into()),
        notify: Some("ch".into()),
        insecure_registries: vec![],
        questions: Some(json!({"deadlineSeconds": 86400, "onExpiry": "fail"})),
        routing: Default::default(),
        claude_code: Default::default(),
        gpu_probe_seconds: crate::gpu_probes::DEFAULT_SECONDS,
        probing: Default::default(),
        admission_images: Default::default(),
        started: crate::db::now(),
    });
    d.db.hold_texts(store::Store::open(&state.join("store")).unwrap());
    d
}

/// Applies `m` as the owner, and answers what admission said of it.
pub fn apply(d: &Arc<Drome>, m: Value) -> admission::Answer {
    crate::api::apply_one_with(d, &m, OWNER, false, None).unwrap()
}
