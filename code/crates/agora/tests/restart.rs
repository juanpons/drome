// SPDX-License-Identifier: Apache-2.0

//! What the agora holds survives its stop and start, whatever was done to it (FS-814, FS-817,
//! FS-822): after any run of posts, repeats of a key, joins, leaves and erasures, with the
//! state closed and opened again between any two of them, every conversation holds what a
//! plain model of it holds, numbered from 1 with no gap.
use agora::store::{Error, Participant, Store};
use proptest::prelude::*;

#[derive(Clone, Debug)]
enum Op {
    /// A post by ana or ben to c1 or c2, with a key or none.
    Post { ben: bool, c2: bool, text: String, key: Option<u8> },
    Join { ben: bool, c2: bool, join: bool },
    Erase { c2: bool, seq: u64 },
    /// The service stopped and started on the same state.
    Restart,
}

fn op() -> impl Strategy<Value = Op> {
    prop_oneof![
        6 => (any::<bool>(), any::<bool>(), "[a-z]{0,12}", proptest::option::of(0u8..4)).prop_map(|(ben, c2, text, key)| Op::Post { ben, c2, text, key }),
        2 => (any::<bool>(), any::<bool>(), any::<bool>()).prop_map(|(ben, c2, join)| Op::Join { ben, c2, join }),
        1 => (any::<bool>(), 1u64..8).prop_map(|(c2, seq)| Op::Erase { c2, seq }),
        1 => Just(Op::Restart),
    ]
}

/// A conversation as a model holds it: each message's poster and its text, None once erased;
/// who has joined; and the number each key took.
#[derive(Default)]
struct Model {
    messages: Vec<(String, Option<String>)>,
    joined: std::collections::BTreeSet<String>,
    keys: std::collections::BTreeMap<String, u64>,
}

proptest! {
    #![proptest_config(ProptestConfig::with_cases(48))]

    #[test]
    fn what_it_holds_is_there_after_any_stop_and_start(ops in proptest::collection::vec(op(), 1..40)) {
        let dir = tempfile::tempdir().unwrap();
        let mut store = Store::open(dir.path()).unwrap();
        let mut tokens = Vec::new();
        for (name, admin) in [("root", true), ("ana", false), ("ben", false)] {
            tokens.push(store.add_participant(name, admin, false).unwrap());
        }
        let who = |store: &Store, i: usize| -> Participant { store.participant_of(&tokens[i]).unwrap().unwrap() };
        let root = who(&store, 0);
        let mut models = [Model::default(), Model::default()];
        for c in ["c1", "c2"] {
            store.create(&root, c, Some(8)).unwrap();
        }
        for op in ops {
            match op {
                Op::Restart => {
                    drop(store);
                    store = Store::open(dir.path()).unwrap();
                }
                Op::Join { ben, c2, join } => {
                    let p = who(&store, 1 + ben as usize);
                    let (name, m) = (if c2 { "c2" } else { "c1" }, &mut models[c2 as usize]);
                    let changed = store.join(&p, name, join).unwrap();
                    let was = m.joined.contains(&p.name);
                    prop_assert_eq!(changed, was != join);
                    if join { m.joined.insert(p.name.clone()); } else { m.joined.remove(&p.name); }
                }
                Op::Post { ben, c2, text, key } => {
                    let p = who(&store, 1 + ben as usize);
                    let (name, m) = (if c2 { "c2" } else { "c1" }, &mut models[c2 as usize]);
                    let key = key.map(|k| format!("k{k}"));
                    let got = store.post(&p, name, &text, None, key.as_deref());
                    if !m.joined.contains(&p.name) {
                        prop_assert!(matches!(got, Err(Error::Refused(ref r)) if r.word() == "not-joined"), "{:?}", got);
                    } else if let Some(taken) = key.as_ref().and_then(|k| m.keys.get(k)) {
                        // A key the conversation has taken: that message's number, nothing added.
                        prop_assert_eq!(got.unwrap(), (*taken, false));
                    } else if text.len() > 8 {
                        prop_assert!(matches!(got, Err(Error::Refused(ref r)) if r.word() == "message-too-long"), "{:?}", got);
                    } else {
                        m.messages.push((p.name.clone(), Some(text)));
                        let seq = m.messages.len() as u64;
                        prop_assert_eq!(got.unwrap(), (seq, true));
                        if let Some(k) = key {
                            m.keys.insert(k, seq);
                        }
                    }
                }
                Op::Erase { c2, seq } => {
                    let (name, m) = (if c2 { "c2" } else { "c1" }, &mut models[c2 as usize]);
                    let got = store.erase(&root, name, seq);
                    match m.messages.get_mut(seq as usize - 1) {
                        Some(held) => {
                            prop_assert!(got.is_ok());
                            held.1 = None;
                        }
                        None => prop_assert!(matches!(got, Err(Error::Refused(ref r)) if r.word() == "not-found"), "{:?}", got),
                    }
                }
            }
        }
        // Stopped and started once more, it holds what the model holds.
        drop(store);
        let store = Store::open(dir.path()).unwrap();
        let reader = who(&store, 1);
        for (name, m) in ["c1", "c2"].into_iter().zip(&models) {
            let members: Vec<String> = m.joined.iter().cloned().collect();
            prop_assert_eq!(store.members(name).unwrap(), members);
            store.join(&reader, name, true).unwrap();
            let got = store.messages(&reader, name, 0).unwrap();
            let numbers: Vec<u64> = got.iter().map(|x| x.seq).collect();
            prop_assert_eq!(numbers, (1..=m.messages.len() as u64).collect::<Vec<_>>());
            let held: Vec<(String, Option<String>)> = got.iter().map(|x| (x.participant.clone(), x.text.clone())).collect();
            prop_assert_eq!(&held, &m.messages);
            prop_assert!(got.iter().all(|x| x.erased == x.text.is_none()));
        }
    }
}
