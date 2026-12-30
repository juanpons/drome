# tools

The tools made for drome, each a folder with its own specs, tests and version, and drome's own
scripts beside them.

| Folder | What it is |
|---|---|
| [`academia/`](academia/) | A tool that fine-tunes and pretrains small models. |
| [`android-phone/`](android-phone/) | An Android app that puts a person holding a phone in reach of a job or an assistant. |
| [`jumping-sumo/`](jumping-sumo/) | A tool that pilots a Parrot Jumping Sumo mini-drone. |
| [`windows-pc/`](windows-pc/) | A tool that captures a Windows computer's screen, camera and microphone, and may use its mouse and keyboard. |
| [`ci/`](ci/), [`claude/`](claude/), [`python/`](python/) | drome's own: what its CI's machines need, the role sessions' briefs, and the scripts that check the specs and choose what CI runs. |

- **[`SUITES`](SUITES)** lists the tools. A change inside a tool's folder runs that tool's tests and
  not drome's; a release of drome runs them all.
- **[`academia.pin`](academia.pin)** names the release of academia that drome's tests use. They
  never use `academia/` itself.
- **A tool is named after the device it drives**, as a driver is. drome, dromos, agora and academia
  are the exceptions.
- **To add a tool**: its folder with a `tool.yaml`, a line in `SUITES`, and a job of its name in
  `.gitea/workflows/linux.yaml`, copied into `release.yaml` by
  `python tools/python/specs/regen_release.py`.
