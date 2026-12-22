---
name: drome-schedule-job
description: Schedule a drome job, the workflow engine this session drives, to run at a time a person says in plain words, and follow, fire, pause, resume or end that Schedule when they ask. Use when the person wants a job run every day, every Monday or at any set time, or run by hand from a Schedule, or asks about a Schedule they have. Schedules only a job that has already run once to an outcome the person accepted, making and running it first with drome-create-job when there is none; asks their time zone, writes the cron and says it back in words with the next three due times, shows each job's cap and the cap per period, applies the Schedule only on the person's yes, follows its first firing and that job to its outcome with the person's words alone, and cancels it only on their explicit yes.
---

# Scheduling a job on drome

A drome Schedule is a manifest that admits a new job each time its trigger fires: at the times
of a cron in a time zone, or only when a person fires it by hand. Each firing's job runs with its
own budget, and the Schedule caps what all its firings spend in a period. A Schedule spends when
nobody is watching, so this skill schedules only a job that has already run while someone was,
says its time and spend back in words the person can check, and watches its first firing, where
a wrong time or zone shows. Work through the steps in order, through drome's MCP tools. Ask rather
than guess: every time, zone and number in the Schedule comes from the person or from what drome
says the project holds.

Give the person a task only once they have agreed to it: say what it asks of them, and wait for their yes.

## Where the files go

Every manifest you write is a file under `drome/` in the folder this session works in, unless the
person asks for another path: one file for each object, named after it, `<name>.yaml`, in the
folder for its kind, `drome/jobs/`, `drome/schedules/`, `drome/datasets/`, `drome/models/`,
`drome/checks/`, `drome/tools/` or `drome/policies/`. A name is unique only within its kind. To
change an object, change its file and apply that file alone.

## 1. Find the job it runs

The job comes from a file under `drome/jobs/` that has run once to an outcome the person
accepted. Ask the person which job they want scheduled, and read its file.

- **There is none**, or it has never run: make it and run it first by following the skill
  `drome-create-job`, and come back here once the person accepts its outcome. No job runs
  unwatched before it has run watched.
- **It names a Model or Check**, read it with `object` (`kind`, `name`, and `project` when the
  person named one) to know its price and whether it is `outside: true`. `objects` with no
  arguments lists what the project holds. If it is refused `project-required`, ask the person
  which of their projects the Schedule is for, and pass it as `project` from then on, and in the
  manifest's `metadata.project`.

The Schedule's `job` is that file's `spec`, as it is: its nodes, `result` and `budget`. It must
hold a `budget` (`costCapUsd`, `deadlineSeconds`) when the Schedule is applied; drome's defaults
complete the rest at each firing, as they do for a job.

## 2. Ask when it runs

Ask the person when the job should run, in their own words: "every weekday at 7 in the
morning", "on the first of each month", "only when I say so".

- **Their time zone**: ask it, and never assume it, even when the time seems obvious. Write it
  as an IANA zone, such as `Europe/Madrid` or `America/New_York`; `UTC` only when they say UTC.
- **A time**: write a five-field cron, minute hour day-of-month month day-of-week, as
  `trigger: { cron: "0 7 * * 1-5", timeZone: Europe/Madrid }`. The cron is read in that zone.
- **Only by hand**: write `trigger: { manual: true }`. Such a Schedule fires only with `fire`.

## 3. Ask what it may spend

Each firing's job spends up to its own `costCapUsd`. The Schedule's `budget` caps all of its
firings together in a period: `perPeriodUsd`, in US dollars, per `periodSeconds`. A firing due
once the period's spend has reached the cap is skipped, and recorded skipped for budget.

Count the firings that fall in one period, and propose a cap that fits them and no more: a job of
`costCapUsd` 0.02 run each weekday, over a period of a week (`periodSeconds` 604800), takes five
firings, so `perPeriodUsd` 0.10. A job on free models (price 0 and 0) needs only a small cap.

Two fields have defaults the person rarely needs to change. Write them only where the person wants
something else, each with a YAML comment saying why:

- `overlap`: what a firing does when the previous job is still running. `skip`, the default,
  skips it; `queue` runs it once the previous one ends; `replace` cancels the previous one.
- `missed`: what drome does about firings that fell due while it was down. By default it runs the
  latest one within 86,400 seconds; `missed: { runLatest: false }` runs none,
  `withinSeconds` changes the window.

A Schedule looks like this:

```yaml
apiVersion: drome/v0
kind: Schedule
metadata: { name: weekday-summary, version: 1 }
spec:
  trigger: { cron: "0 7 * * 1-5", timeZone: Europe/Madrid }
  budget: { perPeriodUsd: 0.10, periodSeconds: 604800 }
  job:
    nodes:
      - name: summary
        executes: agent
        model: qwen35-4b-homelab
        task: Summarise the text you are given in five lines.
    result: summary
    budget: { costCapUsd: 0.02, deadlineSeconds: 600 }
```

## Before it is applied

1. **Keep the manifest in a file**: write it under `drome/schedules/`, as
   `drome/schedules/<name>.yaml` where `<name>` is the Schedule's `metadata.name`, unless the
   person chooses another path, beside the job file under `drome/jobs/` it schedules, the one
   `drome-create-job` kept when the job first ran. The person can read it, change it and apply it
   again. A changed Schedule takes the next `metadata.version`.
2. **Say the time back**: the `cron` and `timeZone` in plain words ("every weekday at 07:00,
   Madrid time"), and the next three due times, as dates and times in the person's zone. drome
   gives no due times before a Schedule fires: work them out yourself from the cron and the
   zone, minding a change of daylight saving time between them. For a manual trigger, say that
   it runs only when fired.
3. **Show the spend**: each job's `costCapUsd`, how many firings fall in a period, and the period
   cap, `perPeriodUsd` per `periodSeconds` in words ("at most $0.10 a week"). Name every outside
   Model the job uses. If the owner has not approved one for the project, drome refuses the
   Schedule's job; the approval is the owner's, as `drome-add-model` has it done.
4. **Ask**: call `apply` with the file's text only after the person says yes, and not before.
   Anything else is a no: change the file as they say and show it again.
5. **A refusal**: `apply` answers each object `admitted` or `refused`, with every reason. Tell the
   person each reason in plain words, correct the file with them, show it again, and apply it
   only on a new yes. The name of a cancelled Schedule is refused until the owner has deleted
   that Schedule with `delete`: until then a new Schedule takes a new name.

The person may also apply the file themselves with `drome apply <file>...`.

## After it is applied

Read in turn until the first firing's job has an outcome, each read held by its `wait`, so no
sleep is needed between them:

1. **The Schedule**: `view` with `schedule`, its name, `after`, the number of the last firing
   you have seen (0 at first), and `wait`, up to 300 seconds, until a firing is recorded. The
   answer holds its `state` (`active`, `suspended` or `cancelled`) and its `firings`, each with
   its `firing` number, when it was `due`, its `outcome` and, when it ran, its `job`. Tell the
   person when the first is due, and keep reading with a new `wait` until it comes.
2. **A manual Schedule** is fired once with `fire` and the Schedule's name, only on the person's
   yes; its answer is the firing. A Schedule without `manual: true` cannot be fired by hand: wait
   for its due time.
3. **A firing that did not run**: its `outcome` is `skipped` or `missed`, with its `reason`. Tell
   the person both in plain words: the period cap reached, the previous job still running, the
   Schedule suspended, or drome down at the due time.
4. **The firing's job**, named `<schedule>-<n>` and given as the firing's `job`: follow it as
   `drome-create-job` follows a job, until its `outcome` is no longer null.
   - `view` with `job`, `show` `status` and `wait: true`: held until a node's state changes, the
     job has its outcome or 30 seconds pass, then its state, its nodes, its spend, its open
     questions. Call it again as soon as it answers.
   - `requests` with `after`, the `seq` of the last entry seen, and `wait`, a few seconds, also
     while you wait on the person: a request to the session has the policy's
     `questions.agentSeconds`, 600 seconds in the base policy, before it passes to the owner. An entry
     offered to the person is their question: relay it with what is `needed`, `why` and its
     `options`, and respond with `response`, giving `job`, `question`, the person's own answer
     as `response`, and `as` `owner`, only once they have given it. An entry offered to the
     session is met from the person's project, as `drome-create-job` says, with `as` left out.
   - `messages` of each conversation a node joins, with `after` and `wait`, each relayed to the
     person as `[<tag>] <text>`.
   - At its outcome, `view` with `show` `result`, and `artifact` with the digest it gives: tell
     the person what it delivered, or why it failed.

Never answer for the person, never choose an option yourself, and never post as the owner to
steer the job. Join or post with `as` `owner` only when the owner asks, in their own words.

Use as owner only when the owner has said so in chat.
With as owner, post only the owner's own words, unchanged.

A Schedule this session applies is the owner's, and fires without an approval. Later firings are
followed the same way when the person asks about them.

## Pausing and ending it

On the person's words alone:

- **Pause**: `suspend` with `schedule`. A suspended Schedule fires no job; each firing due while
  it is suspended is recorded skipped. A job already running runs on. This is the pause that can
  be undone: offer it whenever the person wants to stop the Schedule for a while.
- **Restart**: `resume` with `schedule`. It fires again at its next due time; firings skipped
  while suspended are not run.
- **End it**: `cancel` with `schedule` ends the Schedule for good. Before you call it, tell the
  person that it cannot be undone, that its name is not used again, and that a job it already
  started runs on until it ends or is cancelled by its own id.
  Call `cancel` only on the person's explicit yes; anything else is a no.
  A Schedule with the same job later needs a new name, unless the owner deletes the cancelled
  one first: `delete` with the kind `Schedule` frees its name again, and is the owner's alone.

`views` lists the project's Schedules that are not cancelled, each with its `state` and its last
firing, and the jobs that run; with `all`, the cancelled ones and the finished jobs too, and with
`schedule` the jobs one Schedule's firings admitted.

`view` with `schedule` shows its `state` after each.

## What this skill uses

- `objects`: what the project holds, its Models, Checks, Tools and Conversations
- `object`: one Model's or Check's spec, its price and whether it is outside
- `apply`: the Schedule, from its file, only on the person's yes
- `view`: the Schedule with `schedule`, `after` and `wait`, and its firing's job with `job` and `show`
- `views`: the project's Schedules and the jobs that run, to find one by its name
- `fire`: a manual Schedule's firing, only on the person's yes
- `suspend`: the Schedule paused, on the person's words
- `resume`: the Schedule restarted, on the person's words
- `cancel`: the Schedule ended for good, only on the person's explicit yes
- `requests`: the questions offered to the person, and the requests offered to the session
- `response`: a question answered with the person's own answer, or a request of the session's met
- `messages`: what is posted in a conversation a node of the firing's job joins
- `artifact`: the text of what the firing's job delivered, by the digest its `result` gives
- `drome apply <file>...`: run by the person, to apply the file themselves
- `drome view <name> --schedule`: run by the person, to read the Schedule themselves
