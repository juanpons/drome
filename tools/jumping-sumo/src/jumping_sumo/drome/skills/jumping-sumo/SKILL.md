---
name: jumping-sumo
description: Pilot a Parrot Jumping Sumo, a small two-wheeled ground robot with a camera and a spring, through jumping-sumo, with drome's calls or jumping-sumo's own status, look, record, drive, steer, turn, jump, posture, animate and stop. Use when the person wants the drone to move, jump, turn, explore, show or film what its camera sees or report its battery, and when jumping-sumo says no drone is connected.
---

# Piloting the Jumping Sumo

The drone drives on the floor on two wheels, turns on the spot, jumps with a spring, and sees through
one front camera. It senses no obstacle and no edge: you are its only caution.

Through drome, make each call with drome's `call`, such as
`{"call": "jumping-sumo.drive", "arguments": {"speed": 20, "seconds": 1}}`. The Tool may be installed under
another name: use the references drome's `calls` gives. With jumping-sumo's own tools, call them as they are.

## Before the first move

1. Call `status`. With `connected: false`, tell the person what `why` says; you cannot join the
   drone's Wi-Fi for them. With `simulated: true`, say so: no real drone will move.
2. Ask the person whether the drone is on the floor with a clear metre around it, away from stairs,
   people and pets. Two clear metres before a jump. Wait for their answer. Their request to move is
   not that answer.
3. Under 15 percent `batteryPercent`, say so and do not jump.

## Moving

- Work in small steps: `look`, one move, `look` again. Begin with `speed` 20 for 1 second, and learn
  from it how far the drone goes on this floor.
- `drive` takes `speed` (-100 to 100, negative backwards), `seconds` (10 at most) and `turn` (positive
  right). The drone stands still when it ends.
- `steer` drives without stopping between calls. It takes `speed`, `turn` and `seconds`, 5 at most,
  and answers at once with a picture taken on the way. Look at it, then call `steer` again with a
  corrected `turn` before the seconds pass, and the drone goes on without a halt. If no `steer`
  comes in time it stops by itself. Give `seconds` a little more than you take to look and answer,
  and keep `speed` low, 20 or so: the drone goes on unwatched for that long. To end, call `stop`.
  A `turn` is a correction held half a second, then the drone goes straight: on a real drone 10 turned
  it about 40 degrees, so 2 to 5 is a small correction. Drive straight when you can; to change
  direction much, `stop` and `turn` on the spot.
  The picture comes as a steer begins, so near a wall or a door keep `seconds` at 3 or less. If a
  `stop` fails to reach jumping-sumo, call it again: until it arrives the drone goes on for its seconds.
- `turn` takes `degrees`, positive right. It is not exact: check with `look`.
- `posture` changes how it stands; `kicker` puts the spring in front. Between `jumper` and `kicker`
  the drone flips round, half a turn: `look` again after. `steer` lifts it out of `jumper` itself
  and turns it back, so it drives the way it faced.
- `jump` and `animate` only when the person asked for them.
- An answer with `done: true` says the time of the move passed, not that the drone got where you
  meant: it reports no position. An answer with `done: false` was stopped.

## Stopping

- Call `stop` at once when the person says stop, or a picture shows a person, a pet, stairs or an edge
  close ahead. It works during a move.
- Never repeat a failed move without `status` and `look` first: it may have moved.
- If `stop` itself fails, tell the person to pick the drone up.

## Pictures

`look` answers the picture as an image, and as the artifact `picture`. Through drome, read it with
drome's `artifact` by its digest. It may show people and their home: post it nowhere the person did
not ask for.

`record` films the camera for `seconds`, 30 at most, and answers the clip as the artifact `clip`, an
AVI. It moves nothing, so it needs no clear floor of its own; to film a move, call `record` and the
move at the same time, `record` a second or two longer. A clip shows what a picture does: the same
care.
