// SPDX-License-Identifier: Apache-2.0

//! The host's load while an attempt with a run-time limit runs (FS-561): the machine's CPU use from
//! `/proc/stat`, and the use of drome's own units from their cgroups' `cpu.stat`, sampled once a
//! second. An attempt stopped at its limit records the summary as `hostLoad`, so the person its
//! node then asks can tell a slow program from a busy host.

use serde_json::{json, Value};
use std::collections::HashMap;
use std::time::Instant;

/// The machine's CPU time from `/proc/stat`'s `cpu` line, in ticks: all of it, and the busy part
/// (all but idle and iowait); and how many CPUs it counts.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Ticks {
    pub total: u64,
    pub busy: u64,
    pub cpus: u64,
}

pub fn parse_stat(text: &str) -> Option<Ticks> {
    let mut lines = text.lines();
    let first = lines.next()?;
    let mut f = first.split_whitespace();
    if f.next()? != "cpu" {
        return None;
    }
    // user nice system idle iowait irq softirq steal; guest time is already in user and nice.
    let v: Vec<u64> = f.take(8).filter_map(|x| x.parse().ok()).collect();
    if v.len() < 4 {
        return None;
    }
    let total: u64 = v.iter().sum();
    let idle = v[3] + v.get(4).copied().unwrap_or(0);
    let cpus = text.lines().filter(|l| l.starts_with("cpu") && l.as_bytes().get(3).is_some_and(u8::is_ascii_digit)).count() as u64;
    Some(Ticks { total, busy: total - idle, cpus: cpus.max(1) })
}

fn ticks() -> Option<Ticks> {
    parse_stat(&std::fs::read_to_string("/proc/stat").ok()?)
}

/// A unit's CPU time so far, in microseconds: its cgroup's `usage_usec`.
fn usage_usec(unit: &str) -> Option<u64> {
    let text = std::fs::read_to_string(format!("/sys/fs/cgroup/drome/{unit}/cpu.stat")).ok()?;
    usage_in(&text)
}

pub fn usage_in(cpu_stat: &str) -> Option<u64> {
    cpu_stat.lines().find_map(|l| l.strip_prefix("usage_usec ")).and_then(|v| v.trim().parse().ok())
}

/// The shares of all the machine's CPUs busy between two readings, from 0 to 1.
fn share(from: Ticks, to: Ticks) -> Option<f64> {
    let total = to.total.checked_sub(from.total)?;
    let busy = to.busy.checked_sub(from.busy)?;
    (total > 0).then(|| (busy as f64 / total as f64).clamp(0.0, 1.0))
}

/// The samples of one attempt's run.
pub struct Sampler {
    started: Instant,
    first: Option<Ticks>,
    last: Option<Ticks>,
    last_at: Instant,
    peak: f64,
    /// Each unit of drome's last reading, and the CPU time its units used since the start.
    units: HashMap<String, u64>,
    drome_usec: u64,
}

impl Sampler {
    /// Starts sampling, with the units of drome running now: what they used before is not
    /// counted.
    pub fn start(units: &[String]) -> Sampler {
        let now = Instant::now();
        let t = ticks();
        Sampler {
            started: now,
            first: t,
            last: t,
            last_at: now,
            peak: 0.0,
            units: units.iter().filter_map(|u| Some((u.clone(), usage_usec(u)?))).collect(),
            drome_usec: 0,
        }
    }

    /// Whether a second has passed since the last sample.
    pub fn due(&self) -> bool {
        self.last_at.elapsed().as_millis() >= 1000
    }

    /// Takes a sample, with the units of drome running now.
    pub fn sample(&mut self, units: &[String]) {
        let t = ticks();
        if let (Some(from), Some(to)) = (self.last, t) {
            if let Some(s) = share(from, to) {
                self.peak = self.peak.max(s);
            }
        }
        if t.is_some() {
            self.last = t;
        }
        self.last_at = Instant::now();
        for u in units {
            let Some(now) = usage_usec(u) else { continue };
            let before = self.units.insert(u.clone(), now).unwrap_or(0);
            self.drome_usec += now.saturating_sub(before);
        }
    }

    /// `{"cpus", "busy", "busyPeak", "drome"}`: the machine's CPUs, the mean and the highest
    /// per-second share of them busy, and the mean share drome's units took. None when the host's
    /// CPU use cannot be read.
    pub fn summary(&self) -> Option<Value> {
        let (first, last) = (self.first?, self.last?);
        let busy = share(first, last).unwrap_or(0.0);
        let cpus = last.cpus.max(1);
        let wall = self.started.elapsed().as_micros() as f64;
        let drome = if wall > 0.0 { (self.drome_usec as f64 / (wall * cpus as f64)).clamp(0.0, 1.0) } else { 0.0 };
        Some(json!({
            "cpus": cpus,
            "busy": round(busy),
            "busyPeak": round(self.peak.max(busy)),
            "drome": round(drome),
        }))
    }
}

fn round(x: f64) -> f64 {
    (x * 1000.0).round() / 1000.0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn proc_stat_gives_the_busy_ticks_and_the_cpus() {
        let text = "cpu  100 5 50 800 20 3 2 0 0 0\ncpu0 50 2 25 400 10 1 1 0 0 0\ncpu1 50 3 25 400 10 2 1 0 0 0\nintr 1\n";
        let t = parse_stat(text).unwrap();
        assert_eq!(t, Ticks { total: 980, busy: 160, cpus: 2 });
        assert!(parse_stat("intr 1\n").is_none());
    }

    #[test]
    fn a_share_is_of_the_ticks_between_two_readings() {
        let a = Ticks { total: 1000, busy: 100, cpus: 4 };
        let b = Ticks { total: 2000, busy: 600, cpus: 4 };
        assert_eq!(share(a, b), Some(0.5));
        assert_eq!(share(a, a), None);
        assert_eq!(share(b, a), None);
    }

    #[test]
    fn cpu_stat_gives_the_usage() {
        assert_eq!(usage_in("usage_usec 1234\nuser_usec 1000\n"), Some(1234));
        assert_eq!(usage_in("user_usec 1000\n"), None);
    }

    #[test]
    fn the_summary_is_shares_from_0_to_1_the_peak_no_lower_than_the_mean() {
        let mut s = Sampler::start(&[]);
        std::thread::sleep(std::time::Duration::from_millis(20));
        s.sample(&[]);
        if let Some(v) = s.summary() {
            for k in ["busy", "busyPeak", "drome"] {
                let x = v[k].as_f64().unwrap();
                assert!((0.0..=1.0).contains(&x), "{k} {x}");
            }
            assert!(v["busyPeak"].as_f64() >= v["busy"].as_f64());
            assert!(v["cpus"].as_u64().unwrap() >= 1);
        }
    }
}
