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
and open the model port on the Mac only to this box. run does one
job and exits.

Always-on: systemd service (recommended)

daemon mode stays up and polls raw/ every 30 seconds, ingesting new
files into wiki/ and committing. No timer, no cron, no inotify, no
message queue: a Go loop plus this unit. Create
/etc/systemd/system/jeeves.service:

  [Unit]
  Description=Jeeves always-on daemon
  After=network-online.target
  Wants=network-online.target

  [Service]
  Type=simple
  User=jeeves
  WorkingDirectory=/srv/jeeves
  ExecStart=/usr/local/bin/jeeves --email you@example.com --name Jeeves --model http://192.168.1.10:11434/v1 daemon /srv/jeeves
  Restart=on-failure
  RestartSec=10

  [Install]
  WantedBy=multi-user.target

Enable it:

  sudo systemctl daemon-reload
  sudo systemctl enable --now jeeves.service
  sudo systemctl status jeeves.service
  sudo journalctl -u jeeves.service -f

The process runs as the dedicated jeeves user, never as root, and
restarts on failure. Stop it with sudo systemctl stop jeeves.service.
Use run for a single manual pass instead of the daemon.

SSH key for a Jeeves instance

Use a dedicated key per instance, per purpose. Never share a private
key between boxes, and never run Jeeves as root. Create a dedicated
user first:

  sudo useradd -m -s /bin/bash jeeves
  sudo -u jeeves ssh-keygen -t ed25519 -f ~/.ssh/id_jeeves -C "jeeves@host"

Permissions, always:

  chmod 700 ~/.ssh
  chmod 600 ~/.ssh/id_jeeves
  chmod 644 ~/.ssh/id_jeeves.pub

For unattended runs the private key must be passphrase-free, so
protect it with file permissions and the dedicated user instead.
Generate a second key for git pushes only:

  sudo -u jeeves ssh-keygen -t ed25519 -f ~/.ssh/id_jeeves_git -C "jeeves-git@host"

Admin access: add the id_jeeves.pub public key to
~/.ssh/authorized_keys on the box, then disable password login in
/etc/ssh/sshd_config:

  PasswordAuthentication no
  ChallengeResponseAuthentication no

Restart sshd after that change. Test with ssh -i ~/.ssh/id_jeeves
jeeves@host.

Git push access: add the id_jeeves_git.pub public key as a deploy
key on GitHub, or on a bare repo host restrict it to git only:

  restrict,command="git-receive-pack '/srv/git/jeeves.git'",no-port-forwarding,no-agent-forwarding,no-X11-forwarding ssh-ed25519 AAAA... jeeves-git@host

Then push with that key only:

  ssh -i ~/.ssh/id_jeeves_git -o IdentitiesOnly=yes git@host

Test with ssh -T git@github.com and a git push --dry-run. To rotate
or revoke, generate a new keypair and remove the old public key from
authorized_keys or the deploy key list. Revocation is just deleting
the public key; the private key on the old box becomes useless.

More

DESIGN.txt has the full design. AGENTS.md has the rules for anyone
working on the project.
