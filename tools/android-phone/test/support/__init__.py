"""What the steps of part 1 share: the service under test, and the test's own clients of it.

Everything here reaches android-phone from outside (BEHAVIOUR-SPECS.md, "How a scenario is written"):
MCP over HTTP, the artifact routes, the person's side, the `android-phone` commands, and the state
directory's files read as files. Nothing opens the service's database.
"""
