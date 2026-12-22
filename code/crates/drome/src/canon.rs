// SPDX-License-Identifier: Apache-2.0

//! Canonical JSON and digests. A record's body is canonical JSON — keys sorted, no insignificant
//! space — so the same record is always the same bytes (ARCHITECTURE.md, "The log is one table"),
//! and a digest is 64 lowercase hex characters of SHA-256 (FS-124).
use serde_json::Value;
use sha2::{Digest, Sha256};

pub fn to_string(value: &Value) -> String {
    let mut out = String::new();
    write(value, &mut out);
    out
}

pub fn to_vec(value: &Value) -> Vec<u8> {
    to_string(value).into_bytes()
}

fn write(value: &Value, out: &mut String) {
    match value {
        Value::Object(map) => {
            let mut keys: Vec<&String> = map.keys().collect();
            keys.sort();
            out.push('{');
            for (i, key) in keys.into_iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                out.push_str(&serde_json::to_string(key).expect("a string serialises"));
                out.push(':');
                write(&map[key], out);
            }
            out.push('}');
        }
        Value::Array(items) => {
            out.push('[');
            for (i, item) in items.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                write(item, out);
            }
            out.push(']');
        }
        other => out.push_str(&serde_json::to_string(other).expect("a scalar serialises")),
    }
}

pub fn sha256(data: &[u8]) -> String {
    hex::encode(Sha256::digest(data))
}

pub fn is_digest(text: &str) -> bool {
    text.len() == 64 && text.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// The digest a read by digest names (FS-996): its 64 hexadecimal characters, given alone or
/// after `sha256:`, which is how `call` and a tool's result name an artifact. Any other form is
/// returned as it came, and is no digest: the read answers it as one drome does not hold.
pub fn read_digest(text: &str) -> &str {
    match text.strip_prefix("sha256:") {
        Some(hex) if is_digest(hex) => hex,
        _ => text,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;
    use serde_json::json;

    #[test]
    fn a_read_takes_the_digest_with_or_without_its_prefix() {
        let hex = sha256(b"x");
        assert_eq!(read_digest(&hex), hex);
        assert_eq!(read_digest(&format!("sha256:{hex}")), hex);
        for other in [format!("sha512:{hex}"), format!("sha256:sha256:{hex}"), format!("SHA256:{hex}"), "sha256:ab".to_string()] {
            assert_eq!(read_digest(&other), other);
            assert!(!is_digest(read_digest(&other)));
        }
    }

    #[test]
    fn keys_are_sorted_and_space_is_gone() {
        let v = json!({"b": [1, {"z": null, "a": "x"}], "a": true});
        assert_eq!(to_string(&v), r#"{"a":true,"b":[1,{"a":"x","z":null}]}"#);
    }

    #[test]
    fn a_digest_is_lowercase_hex() {
        assert_eq!(sha256(b""), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        assert!(is_digest(&sha256(b"x")));
        assert!(!is_digest("E3B0"));
    }

    fn json_value() -> impl Strategy<Value = Value> {
        let leaf = prop_oneof![
            Just(Value::Null),
            any::<bool>().prop_map(Value::from),
            any::<i64>().prop_map(Value::from),
            "[a-z\"\\\\ é]{0,8}".prop_map(Value::from),
        ];
        leaf.prop_recursive(4, 32, 6, |inner| {
            prop_oneof![
                prop::collection::vec(inner.clone(), 0..6).prop_map(Value::from),
                prop::collection::btree_map("[a-z]{0,4}", inner, 0..6)
                    .prop_map(|m| Value::Object(m.into_iter().collect())),
            ]
        })
    }

    proptest! {
        #[test]
        fn canonical_text_reads_back_as_the_same_value(v in json_value()) {
            let text = to_string(&v);
            let back: Value = serde_json::from_str(&text).unwrap();
            prop_assert_eq!(&back, &v);
            prop_assert_eq!(to_string(&back), text);
        }
    }
}
