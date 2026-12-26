Jeeves

One agent. One directory. Self-hosted. Linux only. No sign-ups.

Jeeves maintains a plain-text LLM wiki in one directory. It ingests
raw/ sources, compounds knowledge into wiki/, answers from wiki/,
and commits every change. The model runs on the user's local Mac
Studio. The Linux box runs Jeeves only.

Requirements

Linux box:
  Kernel 5.13 or later (Landlock)
  cgroup v2 with delegation
  git, unshare (util-linux)
  1 GB RAM, 1 vCPU, 1 GB disk is enough

Mac Studio:
  A model server reachable over the local network, for example
  Ollama or llama.cpp. Jeeves talks to it with --model.

Install

Build from source:

  git clone https://github.com/thuibr/jeeves
  cd jeeves
  CGO_ENABLED=0 go build -o /usr/local/bin/jeeves .

Or copy a prebuilt static binary to /usr/local/bin/jeeves and make
it executable. No other runtime is needed. Go is only required to
build, not to run.

First run

Create a workspace and initialise it as a git repo:

  mkdir -p /srv/jeeves/raw /srv/jeeves/wiki
  cd /srv/jeeves
  git init --object-format=sha256 -b main
  touch wiki/index.txt wiki/log.txt

Run Jeeves headless, from the workspace:

  jeeves --email you@example.com --name Jeeves \
    --model http://192.168.1.10:11434/v1 run /srv/jeeves

--email and --name are required and come from the command line only.
--model is the Mac Studio model endpoint. Use the Mac's LAN address
and open the model port on the Mac only to this box. Jeeves exits
when the run finishes. There is no daemon and no background process.

Running regularly: systemd timer (recommended)

A timer invokes the headless CLI on a schedule. Jeeves itself stays
a one-shot tool. Create /etc/systemd/system/jeeves.service:

  [Unit]
  Description=Jeeves one-shot run
  After=network-online.target
  Wants=network-online.target

  [Service]
  Type=oneshot
  ExecStart=/usr/local/bin/jeeves --email you@example.com --name Jeeves --model http://192.168.1.10:11434/v1 run /srv/jeeves

Then create /etc/systemd/system/jeeves.timer:

  [Unit]
  Description=Run Jeeves every day at 06:00

  [Timer]
  OnCalendar=*-*-* 06:00:00
  Persistent=true
  Unit=jeeves.service

Enable it:

  sudo systemctl daemon-reload
  sudo systemctl enable --now jeeves.timer
  sudo systemctl list-timers jeeves.timer

The service is Type=oneshot, so it starts, runs, and exits. It is a
scheduled invocation, not a persistent daemon. Run it by hand with:

  sudo systemctl start jeeves.service

Cron alternative

  0 6 * * * /usr/local/bin/jeeves --email you@example.com --name Jeeves --model http://192.168.1.10:11434/v1 run /srv/jeeves

Daemon note

Jeeves v1 is not a daemon. A persistent service, with a process that
stays running and listens for work, is a separate decision for a
human to make later, not something the code assumes. Until then,
use the timer or cron above.

More

DESIGN.txt has the full design. AGENTS.md has the rules for anyone
working on the project.
