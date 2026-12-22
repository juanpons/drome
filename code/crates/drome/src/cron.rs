// SPDX-License-Identifier: Apache-2.0

//! A five-field cron expression and the due times it gives in a time zone (ARCHITECTURE.md,
//! "drome's API, from area 5.8", "A schedule's time"; FS-289, FS-290).
//!
//! Minute, hour, day of month, month and day of week, each `*`, a number, a list, a range or a step
//! (`*/15`, `1-5`, `1,3`); day of week 0 or 7 is Sunday. When both the day of month and the day of
//! week are restricted, a time matches if either does, as cron has it. The zone is an IANA name
//! read from the tz database compiled in: a time a clock change skips is the first minute after
//! the gap, and a time it repeats is its first occurrence.
use std::collections::BTreeSet;

use chrono::{DateTime, Datelike, Duration, LocalResult, NaiveDate, TimeZone, Utc};
use chrono_tz::Tz;

#[derive(Clone, Debug, PartialEq)]
pub struct Cron {
    minutes: BTreeSet<u32>,
    hours: BTreeSet<u32>,
    days: BTreeSet<u32>,
    months: BTreeSet<u32>,
    weekdays: BTreeSet<u32>,
    days_star: bool,
    weekdays_star: bool,
}

/// The most days of history a search for due times looks through.
const MAX_DAYS: i64 = 366 * 20;

/// The most due times one search gives: the latest of them.
pub const MAX_DUES: usize = 10_000;

pub fn zone(name: &str) -> Result<Tz, String> {
    name.parse::<Tz>().map_err(|_| format!("{name} is not an IANA time zone name"))
}

fn field(text: &str, lo: u32, hi: u32, what: &str) -> Result<(BTreeSet<u32>, bool), String> {
    let bad = |why: &str| format!("{what} {text:?}: {why}");
    let mut out = BTreeSet::new();
    for part in text.split(',') {
        let (range, step) = match part.split_once('/') {
            Some((r, s)) => (r, s.parse::<u32>().map_err(|_| bad("a step is a number"))?),
            None => (part, 1),
        };
        if step == 0 {
            return Err(bad("a step is at least 1"));
        }
        let number = |s: &str| s.parse::<u32>().map_err(|_| bad("not a number, a range, a list or a step"));
        let (from, to) = if range == "*" {
            (lo, hi)
        } else if let Some((a, b)) = range.split_once('-') {
            (number(a)?, number(b)?)
        } else {
            let n = number(range)?;
            (n, if part.contains('/') { hi } else { n })
        };
        if from < lo || to > hi || from > to {
            return Err(bad(&format!("outside {lo} to {hi}")));
        }
        out.extend((from..=to).step_by(step as usize));
    }
    Ok((out, text.starts_with('*')))
}

impl Cron {
    pub fn parse(text: &str) -> Result<Cron, String> {
        let fields: Vec<&str> = text.split_whitespace().collect();
        if fields.len() != 5 {
            return Err(format!("{text:?} has {} fields, not the five of minute, hour, day of month, month and day of week", fields.len()));
        }
        let (minutes, _) = field(fields[0], 0, 59, "the minute")?;
        let (hours, _) = field(fields[1], 0, 23, "the hour")?;
        let (days, days_star) = field(fields[2], 1, 31, "the day of month")?;
        let (months, _) = field(fields[3], 1, 12, "the month")?;
        let (weekdays, weekdays_star) = field(fields[4], 0, 7, "the day of week")?;
        let weekdays = weekdays.into_iter().map(|d| d % 7).collect();
        Ok(Cron { minutes, hours, days, months, weekdays, days_star, weekdays_star })
    }

    fn day_matches(&self, date: NaiveDate) -> bool {
        if !self.months.contains(&date.month()) {
            return false;
        }
        let day = self.days.contains(&date.day());
        let weekday = self.weekdays.contains(&date.weekday().num_days_from_sunday());
        match (self.days_star, self.weekdays_star) {
            (false, false) => day || weekday,
            _ => day && weekday,
        }
    }

    /// Every due time in `(after, upto]` in `tz`, oldest first, the latest `MAX_DUES` of them.
    pub fn dues(&self, tz: Tz, after: DateTime<Utc>, upto: DateTime<Utc>) -> Vec<DateTime<Utc>> {
        if upto <= after {
            return vec![];
        }
        let last = upto.with_timezone(&tz).date_naive() + Duration::days(1);
        let first = (after.with_timezone(&tz).date_naive() - Duration::days(1)).max(last - Duration::days(MAX_DAYS));
        let mut out = BTreeSet::new();
        let mut date = first;
        while date <= last {
            if self.day_matches(date) {
                for h in &self.hours {
                    for m in &self.minutes {
                        let Some(local) = date.and_hms_opt(*h, *m, 0) else { continue };
                        let mut at = local;
                        // A gap: the next minute that exists.
                        let t = loop {
                            match tz.from_local_datetime(&at) {
                                LocalResult::Single(t) => break Some(t),
                                LocalResult::Ambiguous(a, b) => break Some(a.min(b)),
                                LocalResult::None => {
                                    at += Duration::minutes(1);
                                    if at - local > Duration::hours(24) {
                                        break None;
                                    }
                                }
                            }
                        };
                        if let Some(t) = t {
                            let t = t.with_timezone(&Utc);
                            if t > after && t <= upto {
                                out.insert(t);
                            }
                        }
                    }
                }
            }
            date += Duration::days(1);
        }
        let all: Vec<_> = out.into_iter().collect();
        let skip = all.len().saturating_sub(MAX_DUES);
        all[skip..].to_vec()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn utc(s: &str) -> DateTime<Utc> {
        DateTime::parse_from_rfc3339(s).unwrap().with_timezone(&Utc)
    }

    fn dues(expr: &str, zone_name: &str, a: &str, b: &str) -> Vec<String> {
        Cron::parse(expr).unwrap().dues(zone(zone_name).unwrap(), utc(a), utc(b)).iter().map(|t| t.to_rfc3339()).collect()
    }

    #[test]
    fn mondays_at_seven_in_utc() {
        // 2026-10-05 is a Monday.
        let got = dues("0 7 * * 1", "UTC", "2026-10-05T07:00:00Z", "2026-10-20T00:00:00Z");
        assert_eq!(got, ["2026-10-12T07:00:00+00:00", "2026-10-19T07:00:00+00:00"]);
    }

    #[test]
    fn a_zone_moves_the_time() {
        let got = dues("0 7 * * 1", "Europe/Madrid", "2026-10-05T00:00:00Z", "2026-10-06T00:00:00Z");
        assert_eq!(got, ["2026-10-05T05:00:00+00:00"]); // CEST, UTC+2
    }

    #[test]
    fn steps_ranges_and_lists() {
        let got = dues("*/20 9-10 * * *", "UTC", "2026-10-05T08:00:00Z", "2026-10-05T10:30:00Z");
        assert_eq!(got.len(), 5);
        assert_eq!(dues("0 0 1,15 * *", "UTC", "2026-10-01T00:00:00Z", "2026-11-02T00:00:00Z").len(), 2);
    }

    #[test]
    fn sunday_is_zero_or_seven() {
        let a = dues("0 7 * * 0", "UTC", "2026-10-05T00:00:00Z", "2026-10-12T00:00:00Z");
        let b = dues("0 7 * * 7", "UTC", "2026-10-05T00:00:00Z", "2026-10-12T00:00:00Z");
        assert_eq!(a, b);
        assert_eq!(a, ["2026-10-11T07:00:00+00:00"]);
    }

    #[test]
    fn day_of_month_or_day_of_week_when_both_are_given() {
        // The 13th, or a Friday: October 2026 has 5 Fridays, and the 13th is a Tuesday.
        let got = dues("0 0 13 * 5", "UTC", "2026-09-30T00:00:00Z", "2026-11-01T00:00:00Z");
        assert_eq!(got.len(), 6);
    }

    #[test]
    fn a_time_a_clock_change_skips_fires_after_the_gap_and_one_it_repeats_fires_once() {
        // Madrid, 2026-03-29: 02:00 CET jumps to 03:00 CEST. 02:30 does not exist.
        let got = dues("30 2 * * *", "Europe/Madrid", "2026-03-28T12:00:00Z", "2026-03-29T12:00:00Z");
        assert_eq!(got, ["2026-03-29T01:00:00+00:00"]); // 03:00 CEST
        // 2026-10-25: 03:00 CEST falls back to 02:00 CET, so 02:30 happens twice; once, the first.
        let got = dues("30 2 * * *", "Europe/Madrid", "2026-10-24T12:00:00Z", "2026-10-25T12:00:00Z");
        assert_eq!(got, ["2026-10-25T00:30:00+00:00"]);
    }

    #[test]
    fn what_is_not_a_cron_or_a_zone_is_refused() {
        for bad in ["", "* * * *", "61 * * * *", "* 24 * * *", "*/0 * * * *", "a * * * *", "5-1 * * * *", "* * 0 * *", "* * * 13 *"] {
            assert!(Cron::parse(bad).is_err(), "{bad}");
        }
        assert!(zone("Mars/Olympus").is_err());
        assert!(zone("UTC").is_ok());
    }

    proptest::proptest! {
        /// Whatever the expression and the span, the due times are ascending, distinct and inside it.
        #[test]
        fn dues_are_ascending_distinct_and_inside_the_span(
            minute in 0u32..60, hour in 0u32..24, start in 1_700_000_000i64..1_900_000_000, span in 1i64..3_000_000,
            zone_name in proptest::sample::select(vec!["UTC", "Europe/Madrid", "America/New_York", "Asia/Kolkata"]),
        ) {
            let cron = Cron::parse(&format!("{minute} {hour} * * *")).unwrap();
            let after = DateTime::from_timestamp(start, 0).unwrap();
            let upto = DateTime::from_timestamp(start + span, 0).unwrap();
            let got = cron.dues(zone(zone_name).unwrap(), after, upto);
            proptest::prop_assert!(got.windows(2).all(|w| w[0] < w[1]));
            proptest::prop_assert!(got.iter().all(|t| *t > after && *t <= upto));
        }
    }
}
