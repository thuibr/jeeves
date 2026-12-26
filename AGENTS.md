AGENTS.md - rules for anyone working on Jeeves

Read DESIGN.txt first. It is the design. This file is the law for
future agents and contributors. If this file and DESIGN.txt disagree,
stop and ask before changing either.

What Jeeves is

One agent. One directory. Self-hosted. Linux only. No sign-ups.
One sharp tool: maintain a plain-text LLM wiki in one directory.
Ingest raw/ sources, compound knowledge into wiki/, answer from
wiki/, commit every change. Anything that is not that job is out of
scope until the core works end to end.

Design philosophy

Grug-brained: concrete and obvious. Plain text files over a database.
A CLI over a service. No clever abstractions, no magic.

Worse-is-better: prefer the rough, practical, hackable version that
works over the elegant version that does not exist yet.

Boring technology: Go stdlib, git, the Linux kernel, unshare,
Landlock, cgroups v2, an existing local model server. No new
frameworks, no new languages, no novel architecture for its own sake.

Additions, one at a time

Do not add features, tools, dependencies, services, or config files
because they might be useful someday. A concrete need, proven first.
One thing at a time. Agree on it before building it, build it, test
it, then move on. Delete before adding whenever possible.

Explicitly not in v1, do not add without agreement and a proven need:

bubblewrap, seccomp, busybox, python inside the sandbox, a custom
rootfs, a config file, a state database, a .jeeves
directory, a mail server, Forgejo or any git hosting, Docker or
Podman, cloud LLMs, telemetry, accounts, macOS support, internet
access inside the sandbox.

Hard rules

1. Go, stdlib only. No third-party packages in go.mod. If a feature
   seems to need one, stop and ask.

2. Single static binary. Build with CGO_ENABLED=0. Host prerequisites
   stay minimal: Linux kernel 5.13 or later, cgroup v2 with
   delegation, git, and a local model server. Nothing else.

3. Headless, always-on via systemd. Two modes: run does one job
   and exits. daemon stays up, polls raw/ every 30 seconds, ingests,
   and commits. No daemon framework, no IPC server, no message
   queue, no in-memory state beyond the loop. State lives in the
   workspace: raw/, wiki/, index.txt, log.txt, git. The daemon runs
   as the dedicated jeeves user under a systemd unit, never as root.

4. Commit identity comes from CLI flags only: --email and --name.
   --email is required, no default, no lookup in ~/.gitconfig, no
   stored credentials. Pass identity per git invocation with
   -c user.name and -c user.email, plus GIT_AUTHOR_EMAIL and
   GIT_COMMITTER_EMAIL in the sandbox env allowlist.

5. Sandbox is kernel only: unshare plus Landlock plus cgroups v2.
   No network inside the sandbox. Writes stay inside the workspace.
   The LLM never runs inside the sandbox; only tool execution does.

6. Plain text only. Files are .txt, not .md. No markdown anywhere:
   no headings, no tables, no bold, no code fences. This includes
   this file and DESIGN.txt. Terminal and git UI readable, always.

7. raw/ is immutable. The agent reads it, never edits it. wiki/ is
   the agent's own, plain text, with index.txt and log.txt. Every
   agent action ends in a git commit.

8. Learning happens only through the wiki. No hidden memory, no
   vector database, no skills, no plugins, no learned state outside
   git. If the agent learns something, it writes it to wiki/ and
   log.txt and commits it. A human can read, edit, or delete any
   learned fact.

9. No config files, no state database. Settings come from CLI flags
   only: --email, --name, --model.

Testing, mandatory

Minimum 80 percent code coverage, enforced in CI. A change that drops
coverage below 80 percent fails the build. No exceptions without
explicit agreement.

Unit tests run everywhere: go test ./... plus go vet ./...

Integration tests are behind the integration build tag, Linux only,
and run with go test -tags=integration -count=1 -v ./... or locally
with ./test-integration.sh. They use a fake model server (Go
httptest, canned responses). Never require a real LLM in CI.

Integration tests skip gracefully, never fail, when a prerequisite
is missing: no unshare, kernel below 5.13, or cgroup delegation
unavailable. A skip must say why. Never fake a pass.

Every new tool, sandbox change, or agent behavior needs a test in
the same change: unit test for logic, integration test for sandbox
escape attempts (write outside the workspace, network access,
reading outside files).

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

Before finishing any task, run go vet ./... and go test ./... and
confirm coverage stays at or above 80 percent. If Go is not
installed, say so plainly; do not claim tests passed.
