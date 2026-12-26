Jeeves

One agent. One directory. Self-hosted. No sign-ups. Developed and
tested on Linux; untested on macOS and Windows, but presumed to
work if a system python3 is installed.

Jeeves is a general-purpose agent with read, write, and shell
tools. Its default job is a plain-text wiki: it ingests raw/
sources, compounds knowledge into wiki/, answers from wiki/, and
logs every change. Given a task, it does the task instead. The
model runs on the user's local Mac Studio. The Linux box runs
Jeeves only.

Requirements

Linux box (or any box with python3):
  A Linux OS, a shell, and Python 3
  512 MB dedicated RAM, 1 vCPU, 1 GB disk, with a minimal OS and
  a swap file. 1 GB RAM is comfortable.

  No sandbox is built in. Jeeves runs with full filesystem access
  as the dedicated jeeves user, so host it in a VM or a container
  on a dedicated box, never bare on a shared host with other
  things you care about.

Mac Studio:
  A model server reachable over the local network, for example
  Ollama or llama.cpp. Jeeves talks to it with --endpoint and --model.

Install

Python 3 and a shell are all you need. No pip packages, no venv,
no build step:

  git clone https://github.com/thuibr/jeeves
  cp jeeves.py /usr/local/bin/jeeves
  chmod +x /usr/local/bin/jeeves

Or run it in place: python3 /path/to/jeeves/jeeves.py run /srv/jeeves

First run

Create a workspace. It is a plain folder, not a git repo:

  mkdir -p /srv/jeeves/raw /srv/jeeves/wiki
  touch /srv/jeeves/wiki/index.txt /srv/jeeves/wiki/log.txt

Run Jeeves headless, from the workspace:

  jeeves --endpoint http://192.168.1.10:11434/v1 --model qwen3 run /srv/jeeves

--endpoint is the Mac Studio model server, --model is the model name
to ask it for. Use the Mac's LAN address
and open the model port on the Mac only to this box. run does one
job and exits.

With no task, run ingests raw/. With a task, run does the task
instead, and logs it:

  jeeves --endpoint http://192.168.1.10:11434/v1 --model qwen3 run /srv/jeeves summarize raw/notes.txt into wiki/notes.txt

If the workspace has an AGENTS.md, Jeeves appends it to the system
prompt as the wiki schema. If the server needs a key, add
--api-key <key> to any command; it is sent as an Authorization
header. To see what the server offers:

  jeeves --endpoint http://192.168.1.10:11434/v1 --api-key <key> list

Always-on: systemd service (recommended)

daemon mode stays up and polls raw/ every 30 seconds, ingesting new
files into wiki/ and logging every change. No timer, no cron, no
inotify, no message queue: a Python loop plus this unit. Create
/etc/systemd/system/jeeves.service:

  [Unit]
  Description=Jeeves always-on daemon
  After=network-online.target
  Wants=network-online.target

  [Service]
  Type=simple
  User=jeeves
  WorkingDirectory=/srv/jeeves
  ExecStart=/usr/local/bin/jeeves --endpoint http://192.168.1.10:11434/v1 --model qwen3 daemon /srv/jeeves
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
user first, with no sudo access on purpose: the user account is the
security boundary, so do not add it to the sudo group and do not
give it a sudoers entry. Check with:

  sudo -l -U jeeves

  sudo useradd -m -s /bin/bash jeeves
  sudo -u jeeves ssh-keygen -t ed25519 -f ~/.ssh/id_jeeves -C "jeeves@host"

Permissions, always:

  chmod 700 ~/.ssh
  chmod 600 ~/.ssh/id_jeeves
  chmod 644 ~/.ssh/id_jeeves.pub

For unattended runs the private key must be passphrase-free, so
protect it with file permissions and the dedicated user instead.
Admin access: add the id_jeeves.pub public key to
~/.ssh/authorized_keys on the box, then disable password login in
/etc/ssh/sshd_config:

  PasswordAuthentication no
  ChallengeResponseAuthentication no

Restart sshd after that change. Test with ssh -i ~/.ssh/id_jeeves
jeeves@host.

To rotate or revoke, generate a new keypair and remove the old
public key from authorized_keys. Revocation is just deleting the
public key; the private key on the old box becomes useless.

More

DESIGN.txt has the full design. AGENTS.md has the rules for anyone
working on the project.
