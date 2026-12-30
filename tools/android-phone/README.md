# <img src="android-phone-title.png" alt="android-phone" width="877">

**android-phone** lets a [drome](https://github.com/juanpons/drome) job reach a person holding a phone.
drome installs it as a tool: a job posts a question or a picture to the phone, and reads back the
photos, speech and texts the person sends.

It puts programs in reach of a person holding a phone, as a messaging app does for people. Each
program the person lets in is a connection, with a conversation of its own: the person sends
photos, what they say (as a transcript) and texts; the connection reads them and posts texts and
images back, which the phone shows and reads aloud. A connection is any MCP client: drome, or
Claude Code directly. Only the person starts the camera or the microphone, and android-phone calls no
one.

<p><br><img src="android-phone-a.png" alt="" width="16"><br><br></p>

## Status

**Alpha.** The current release is `android-phone-v0.1.0`. The service and the Android app are built,
and so are the template and the skill that drome installs android-phone with. The service is covered
by the behaviour tests. The app was tried by hand on one phone, on Android 13. The released app is
a debug build. Speech is recognised on the phone, in English only.

## Install

android-phone needs a phone on Android 13 or later, and a computer with `adb` to install the app over
USB. Download the app and its sums, check the app, turn on USB debugging on the phone, and
install it:

```bash
curl -fLO https://github.com/juanpons/drome/releases/download/android-phone-v0.1.0/panorama-0.1.0.apk
curl -fLO https://github.com/juanpons/drome/releases/download/android-phone-v0.1.0/SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS
adb install -r panorama-0.1.0.apk
```

`sha256sum` must answer `panorama-0.1.0.apk: OK`. If it doesn't, don't install the file.

The app in this release is from before its new name: it, its Tool and its skill are called `panorama`.

Open the app on the phone and switch **Serving** on. The main screen shows the address
connections reach, on port 8770: `http://<phone>:8770/mcp`.
[Installation](https://github.com/juanpons/drome/wiki/Android-phone#install-the-app) has every step, and the
permissions the app asks for.

## Quick start

First let a program in. On the phone, touch **Add connection** and give it a name. android-phone shows
the connection's token, once. The phone and the program's computer must reach each other: the
same Wi-Fi, or a VPN both are on.

### With drome

On drome's machine, keep the token as a secret, and install android-phone as a tool:

```bash
drome secret set android-phone-token --stdin      # paste the token
drome install mcp://<phone>:8770/mcp --credential android-phone-token
```

drome reads the tool's two calls, `android-phone.post` and `android-phone.messages`, and its skill,
`android-phone`, from the phone itself. Add `--outside` when the phone is someone else's: you then
approve the tool for each project. Start a session with your assistant, say *"Install drome's
skills"*, and then ask in plain words:

- *Ask me on my phone for a photo of the router's label, and tell me its model.*
- *When the job is done, tell me on my phone.*

### Without drome

Any MCP client can be a connection. It sends the token as `Authorization: Bearer <token>`. For
Claude Code:

<!-- unverified: Claude Code's own command, copied from this project's wiki (Connections); not part of this repository -->
```bash
claude mcp add --transport http android-phone http://<phone>:8770/mcp --header "Authorization: Bearer $ANDROID_PHONE_TOKEN"
```

The session then has two tools:

- **`post`**: show the person a text, an image, or both.
- **`messages`**: read the conversation above a number, and wait for the next entry with `wait`.

Ask it, for example, to post *"Show me the back of the router"* and wait for your photo.

**With no phone**, the same service runs on a computer, which is how it is tested. It needs a
JDK, 17 or later:

```bash
./gradlew :core:installDist
core/build/install/android-phone/bin/android-phone connection add ana --state ./state
core/build/install/android-phone/bin/android-phone serve --http 127.0.0.1:8080 --state ./state
```

`connection add` writes the connection's token once. The MCP endpoint is then
`http://127.0.0.1:8080/mcp`. With `--person <host>:<port>` the service also answers a second
address that stands in for the phone's screens, which is how the tests add the person's entries.

## Documentation

The [user guide](https://github.com/juanpons/drome/wiki/Android-phone) is one page of drome's wiki:

| Section | Content |
|---|---|
| [Installation](https://github.com/juanpons/drome/wiki/Android-phone#install-the-app) | Install the app, the permissions it asks for, serving, updating. |
| [Using the app](https://github.com/juanpons/drome/wiki/Android-phone#using-the-app) | The main screen, a conversation's screen, sharing a picture, Messages and Settings. |
| [Connections](https://github.com/juanpons/drome/wiki/Android-phone#connections) | Add a connection, and connect Claude Code, Claude's chat or drome to it. |
| [Tools](https://github.com/juanpons/drome/wiki/Android-phone#calls) | `post`, `messages` and the artifact routes, with their arguments and errors. |
| [Troubleshooting](https://github.com/juanpons/drome/wiki/Android-phone#troubleshooting) | When speech, reading aloud, serving or the icon don't behave. |

## Project structure

| Path | What it is |
|---|---|
| [`DESIGN.md`](DESIGN.md) | What android-phone is, what was decided and why, and "As built". |
| [`METHOD.md`](METHOD.md) | How it is built: specs, then tests, then code, and the gate. |
| [`specs/`](specs/) | What it must do ([`FUNCTIONAL-SPECS.md`](specs/FUNCTIONAL-SPECS.md)) and the scenarios ([`BEHAVIOUR-SPECS.md`](specs/BEHAVIOUR-SPECS.md), Gherkin). [`specs/drome/`](specs/drome/) is what android-phone serves for drome: its tool template and the skill `android-phone`. |
| [`core/`](core/) | The service, in Kotlin on the plain JVM. |
| [`app/`](app/) | The Android app around it. |
| [`test/`](test/) | Part 1's scenarios in `behave`; [`GATE`](test/GATE), the scenarios that must stay green; [`runs/`](test/runs/README.md), the notes of each run on the phone. |
| [`tools/`](tools/README.md) | The spec checks, the lock, and the pin of the drome that checks android-phone as a tool. |

### Testing

```bash
python -m venv .venv
.venv/bin/pip install -r tools/specs/requirements.txt
.venv/bin/behave test --tags=@part-1
```

BS-1 also needs drome's binary, named in `DROME_BIN`: it runs `drome tool check` against the
service. CI uses the build pinned in `tools/drome.pin`. `./gradlew test` runs the unit tests.

## The drome family

| Project | What it is |
|---|---|
| [drome](../../) | Runs agentic work as a graph of models and programs, under budgets, checks and policies. |
| [agora](../../code/crates/agora) | Holds the conversations between agents, and with you. It ships with drome. |
| [academia](../academia) | A tool that fine-tunes and pretrains small models. drome installs it to train models. |
| [windows-pc](../windows-pc) | A tool that captures a Windows computer's screen, camera and microphone. drome installs it to let a job or an assistant take photos and recordings, and talk with the person there. |
| **android-phone** (this folder) | An Android app that lets a person holding a phone exchange photos, speech and texts with a job or an assistant. |
| [jumping-sumo](../jumping-sumo) | A tool that pilots a Parrot Jumping Sumo mini-drone. drome installs it to let a job or an assistant drive the drone and see through its camera. |
| [dromos](https://github.com/juanpons/dromos) | A research operating system for agents, on which drome's parts will run as separate services. |

**agora**, **academia**, **windows-pc**, **android-phone** and **jumping-sumo** are MCP servers. Each can also run on
its own, outside **drome**, connected directly to your harness (Claude Code, Codex or any other MCP
client).

## Community

Issues and pull requests are welcome.

- **Ask** a question or share an idea in [Discussions](https://github.com/juanpons/drome/discussions).
- **Report** with an issue. Say whether it is a bug, a defect in the specs or an enhancement, what
  you did, what android-phone did, and what the specs say.
- **Report a security problem** [privately](https://github.com/juanpons/drome/security/advisories/new), not
  in an issue.
- **Change** the specs before the code. This project is spec-driven: an enhancement starts as a
  question, in an issue, then becomes functional and behaviour specs in [`specs/`](specs/), then
  tests, then code. [METHOD.md](METHOD.md) describes the flow.
- **Check** before a pull request: the spec checks in [`tools/`](tools/README.md), the unit tests
  and the behaviour tests in `test/` must pass.

Contributions are accepted under the project's license.

## License

[Apache License 2.0](LICENSE). Third-party material this repository carries is listed in [NOTICE](NOTICE).
