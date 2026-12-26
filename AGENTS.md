AGENTS.md - rules for anyone working on Jeeves

Read DESIGN.txt first. It is the design. This file is the law for
future agents and contributors. If this file and DESIGN.txt disagree,
stop and ask before changing either.

What Jeeves is

One agent. One directory. Self-hosted. Linux only. No sign-ups.
A general-purpose agent with read, write, and shell tools. The
default job is a plain-text wiki: ingest raw/ sources, compound
knowledge into wiki/, answer from wiki/, log every change. Given
a task, Jeeves does the task instead. The core is hackable, not
extensible: one readable Python file, small functions, no plugin
system, no framework.

Wiki schema (Jeeves loads this file at runtime)

When a workspace contains AGENTS.md (or AGENTS.txt), Jeeves
appends it to the system prompt. It is the schema for the wiki,
written in plain text and editable by hand.

  workspace/
    raw/          immutable source material: read, never edit
    wiki/         agent-owned plain .txt pages, index.txt, log.txt
    AGENTS.md     this schema, if present

Rules for the wiki:

1. raw/ is immutable. The agent reads it, never edits it.
2. wiki/ is the agent's own, plain text only: no markdown, no
   headings, no bold, no code fences. Pages are short and factual.
3. Ingest every new raw/ file: read it, write a wiki page, add
   it to wiki/index.txt, log the change in wiki/log.txt.
4. Every agent action ends in a log entry in wiki/log.txt.
5. Learning happens only through the wiki. No hidden memory, no
   vector database, no skills, no plugins. A human can read,
   edit, or delete any learned fact.

Design philosophy

Grug-brained: concrete and obvious. Plain text files over a database.
A CLI over a service. No clever abstractions, no magic.

Worse-is-better: prefer the rough, practical, hackable version that
works over the elegant version that does not exist yet.

Boring technology: Python standard library, the Linux kernel, and
an existing local model server. No new frameworks, no new
languages, no novel
architecture for its own sake.

Additions, one at a time

Do not add features, tools, dependencies, services, or config files
because they might be useful someday. A concrete need, proven first.
One thing at a time. Agree on it before building it, build it, test
it, then move on. Delete before adding whenever possible.

Explicitly not in v1, do not add without agreement and a proven need:

A sandbox of any kind (Landlock, unshare, cgroups, seccomp,
bubblewrap), busybox, python, a custom rootfs, a config file, a
state database, a .jeeves directory, a mail server, Forgejo or
any git hosting, Docker or Podman, cloud LLMs, telemetry,
accounts, internet access beyond the model endpoint, and
macOS or Windows support. macOS and Windows are untested but
presumed to work with a system python3; do not add
platform-specific code without agreement.

Hard rules

1. Python, standard library only. No pip dependencies, no venv.
   If a feature seems to need one, stop and ask.

2. One script, jeeves.py, no build step. Host prerequisites stay
   minimal: a Linux OS, a shell, and Python 3. Nothing else. The
   model server runs on the Mac Studio.

3. Headless, always-on via systemd. Two modes: run does one job
   and exits. daemon stays up, polls raw/ every 30 seconds, ingests,
   and logs every change. No daemon framework, no IPC server, no message
   queue, no in-memory state beyond the loop. State lives in the
   workspace: raw/, wiki/, index.txt, log.txt. The daemon runs
   as the dedicated jeeves user under a systemd unit, never as root.

4. The workspace is a plain folder, not a git repo. No git, no
   commits, no --email or --name flags, no identity configuration.
   History lives in wiki/log.txt. The Jeeves project repo on GitHub
   is code versioning only and is separate from the workspace.

5. No sandbox in v1. The security boundary is the dedicated
   jeeves user, created without sudo and never as root. Tools run
   with the filesystem access that user has, nothing more. The
   user must not be in the sudo group and must have no sudoers
   entry. Host Jeeves on a dedicated box, never bare on a shared
   host. Do not reintroduce Landlock, unshare, cgroups, or seccomp
   without agreement and a proven need.

6. Plain text only. Files are .txt, not .md. No markdown anywhere:
   no headings, no tables, no bold, no code fences. This includes
   this file and DESIGN.txt. Terminal readable, always.

7. raw/ is immutable. The agent reads it, never edits it. wiki/ is
   the agent's own, plain text, with index.txt and log.txt. Every
   agent action ends in a log entry in wiki/log.txt.

8. Learning happens only through the wiki. No hidden memory, no
   vector database, no skills, no plugins, no learned state outside
   git. If the agent learns something, it writes it to wiki/ and
   log.txt and logs it. A human can read, edit, or delete any
   learned fact.

9. No config files, no state database. Settings come from CLI flags
   only: --endpoint, --model, --api-key.

Testing, mandatory

Minimum 80 percent code coverage, enforced in CI. A change that drops
coverage below 80 percent fails the build. No exceptions without
explicit agreement.

Unit tests run everywhere: python3 -m unittest test_jeeves

Integration tests are gated by JEEVES_INTEGRATION=1, Linux only,
and run with JEEVES_INTEGRATION=1 python3 -m unittest
test_integration, or locally with ./test-integration.sh. They use
a fake model server (stdlib http.server, canned responses). Never
require a real LLM in CI.

Integration tests skip gracefully, never fail, when a prerequisite
is missing. A skip must say why. Never fake a pass.

Every new tool or agent behavior needs a test in the same change:
unit test for logic, integration test for the behavior end to end.

Workflow

Never push directly to main. Ever. Always work on a branch, open
a pull request, let CI pass, then stop. Direct pushes to main are
forbidden, including by the owner. Main is protected: pull request
required, unit and integration jobs must pass before merging.

Agents must not merge. Ever. Opening a pull request is the end of
an agent's job: report the pull request URL and stop. Only a human
merges, after reviewing the change and confirming CI is green.
Having merge permission does not mean using it. If a human asks an
agent to merge, the agent must refuse and remind them of this rule.
If CI fails, fix it on the branch and push again, then stop again.
Never merge to make a change land faster.

Keep commits small and plain. One change, one purpose.

Before finishing any task, run python3 -m unittest test_jeeves and
confirm coverage stays at or above 80 percent. If Python is not
installed, say so plainly; do not claim tests passed.
