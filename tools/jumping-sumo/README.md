# <img src="jumping-sumo-title.png" alt="jumping-sumo" width="803">

**jumping-sumo** is the tool [drome](https://github.com/juanpons/drome) installs to pilot a Parrot Jumping
Sumo. A job or a session drives it, turns it, makes it jump, and sees through its camera.

It is an MCP server that speaks the drone's own Wi-Fi protocol. It knows nothing of drome, so Claude
Code or any other MCP client can call it too.

<p><br><img src="jumping-sumo-j.png" alt="" width="16"><br><br></p>

## Status

**Alpha.** Tested against a simulated drone, which comes with it, and `drome tool check`. On a real
Jumping Sumo (software 1.0.101) every call works: `status`, `look`, `drive`, `turn`, `jump` (high),
`posture` and `animate` (spin) driven through drome, and `stop`, which ends a drive at once. A turn of
90 degrees is a quarter turn to the right. `steer` drove it through two doors and down a corridor to
the room at its end and back, without a halt between calls, at speed 20 with 4 seconds a call. A turn
held for a whole steer swung it far off course, so a steer's turn is now a half-second correction;
on the real drone a turn of 10 for that half second is about 40 degrees.
In jumper the spring drags on the floor as it drives, so a steering lifts it into kicker first.
Going between jumper and kicker flips the drone round, half a turn, so the steering turns it back.

## Install

On a computer with two network connections, one of them Wi-Fi for the drone, and Python 3.12 or later:

```powershell
git clone https://github.com/juanpons/drome.git
cd drome/tools/jumping-sumo
uv venv .venv
uv pip install --python .venv\Scripts\python.exe .
```

The last `.` is this folder: it installs jumping-sumo from the code just fetched. Run the rest from here too.

## Quick start

1. Switch the drone on, and join its Wi-Fi, `JumpingSumo-...`, with one adapter. The other stays on
   your network. The drone's network is open and on 2.4 GHz. On Windows, choose the adapter in the
   network list, or save the network with `connectionMode` manual (`netsh wlan add profile`) so that
   Windows joins it only when asked.
2. Start jumping-sumo, and its tunnel to drome's host:

   ```powershell
   .\start.ps1 -DromeHost homelab      # add -Simulate to pilot a simulated drone
   ```

3. On drome's host, once:

   ```bash
   drome install mcp://127.0.0.1:8790/mcp
   ```

Then ask in your session: *What does the drone see?* or *Drive forward a little.*

Without drome, any MCP client on the same computer reaches it at `http://127.0.0.1:8790/mcp`. On any
other address `jumping-sumo serve --http` wants a token its clients send as a bearer, in `JUMPING_SUMO_TOKEN`.

## Tools

| Call | What it does |
|---|---|
| `status` | Battery, posture, alerts, and whether the drone is reached |
| `look` | One picture from the camera |
| `record` | A clip from the camera, for 30 seconds at most, as an AVI |
| `drive` | Drives at a speed, for 10 seconds at most, straight or in a curve |
| `steer` | Drives on without a halt: each call sets the speed, turns briefly to correct, and answers a picture, and the drone stops by itself when no call comes in time |
| `turn` | Turns on the spot by an angle |
| `jump` | Jumps, long or high |
| `posture` | Standing, jumper or kicker |
| `animate` | Plays one of the drone's animations |
| `stop` | Ends any move at once |

The drone senses no obstacle and no edge: give it clear floor. Every drive has an end that jumping-sumo keeps
by itself, and a move stops when its caller goes away. If jumping-sumo or the Wi-Fi fails during a move, what
the drone does is up to the drone: stay near it.

If `status` says no datagrams arrive, let Python through Windows Firewall on the drone's network.

## Live view

While jumping-sumo runs, open `http://127.0.0.1:8790/video` in a browser on the same computer to watch the
drone's camera live. The drone streams only while a page, a `look` or a `record` wants it, and stops
when the last page closes. drome's sessions don't see the stream: they see the stills `look` answers,
and the clips `record` makes, Motion JPEG in AVI, which VLC and Windows' players play. The view
is not served to other computers: on another address than 127.0.0.1, `jumping-sumo serve` wants a token a
browser cannot send.

## Development

To change jumping-sumo, install it so that it runs from this folder's code (`-e`), with what its tests need (`[test]`):

```powershell
uv pip install --python .venv\Scripts\python.exe -e ".[test]"
```

`.venv\Scripts\python -m pytest -n auto tests` runs the tests.
`tools/artwork.py` draws the images. The manifest and the skill drome installs are in
[`src/jumping_sumo/drome/`](src/jumping_sumo/drome/).

## Community

- **Ask** a question or share an idea in [Discussions](https://github.com/juanpons/drome/discussions).
- **Report** a bug with an issue: what you did and what jumping-sumo did.
- **Report a security problem** [privately](https://github.com/juanpons/drome/security/advisories/new), not
  in an issue.

## Credits

jumping-sumo is not affiliated with Parrot. Its protocol was written from Parrot's published ARSDK sources;
none of their code is included.

## License

[Apache License 2.0](LICENSE).
