AGENTS.md - rules for anyone working on Jeeves

Read DESIGN.txt first. It is the design. This file is the law for
future agents and contributors. If this file and DESIGN.txt disagree,
stop and ask before changing either.

What Jeeves is

One agent. One directory. Self-hosted. Linux only. No sign-ups.
A general-purpose agent with read, write, and shell tools. There
is no default job and no built-in wiki. The user sets up the job
themselves in a workspace AGENTS.md. The core is hackable, not
extensible: one readable Python file, small functions, no plugin
system, no framework.

User setup (Jeeves loads this file at runtime)

When a workspace contains AGENTS.md (or AGENTS.txt), Jeeves
appends it to the system prompt. The user writes it in plain text:
the job, the folder layout, the conventions, and what may be read
or edited. Without one, Jeeves is a bare agent that does exactly
the task it is given.

  workspace/
    AGENTS.md     optional user setup, if present
    ...           whatever the user defines

For the daemon, the user adds one line to AGENTS.md:

  watch task: <task to run when workspace files change>

Without a watch task line, daemon refuses to start. Learning
through files the user defines only: no hidden memory, no vector
database, no skills, no plugins. A human can read, edit, or
delete any learned fact.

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

3. Headless, always-on via systemd. Two modes: run with a task
   does it and exits; run without one is a REPL, one task per
   line, exit or quit to leave. daemon stays up, polls the workspace every 30 seconds,
   and runs the watch task from AGENTS.md when files change. No
   daemon framework, no IPC server, no message queue, no in-memory
   state beyond the loop. State lives in the workspace files the
   user defines. The daemon runs
   as the dedicated jeeves user under a systemd unit, never as root.

4. The workspace is a plain folder, not a git repo. No git, no
   commits, no --email or --name flags, no identity configuration.
   History lives in the workspace files the user defines. The Jeeves project repo on GitHub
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

7. The job, the layout, and the conventions come from the user's
   workspace AGENTS.md, or from the task itself. No built-in wiki,
   no built-in folders, no built-in rules.

8. Learning happens only through files the user defines. No hidden
   memory, no vector database, no skills, no plugins. A human can
   read, edit, or delete any learned fact.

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
