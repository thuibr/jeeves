#!/usr/bin/env python3
"""Jeeves: a host-side orchestrator for a plain-text LLM wiki.

A local-model client plus a tool launcher. Python 3, standard library
only, no pip dependencies. There is no sandbox in v1: tools run with
full filesystem access as the dedicated jeeves user, and isolation is
the user's responsibility via a VM or container.

The workspace is a plain folder, not a git repo. No --email, no
identity flags: v1 has no git. History lives in wiki/log.txt.
"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

DEFAULT_ENDPOINT = "http://127.0.0.1:11434/v1"
DEFAULT_MODEL = "local"
USAGE = (
    "usage: jeeves.py [--endpoint <url>] [--model <name>] "
    "[--api-key <key>] run|daemon [workspace-dir] | list"
)

SYSTEM_PROMPT = """You are a general-purpose agent working in one
workspace directory. You have read, write, and shell tools and
full filesystem access as the dedicated jeeves user.

The default job is a plain-text wiki: raw/ holds immutable source
material you may read but never edit, wiki/ holds plain .txt pages
you own, plus index.txt and log.txt. Ingest new raw/ files into
wiki/, use plain text only (no markdown, no headings, no bold, no
code fences), and log every change in wiki/log.txt. When given a
specific task, do that task instead, using the same plain-text
rules and logging what you changed. When done, reply with a short
summary and no tool calls."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read",
            "description": "Read a text file and return its contents.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write",
            "description": "Write a text file, creating parent directories.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "shell",
            "description": "Run a shell command and return its output.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
]


class UsageError(ValueError):
    """Raised when the command line is not understood."""


def parse_args(argv):
    """Parse argv into a config dict, or raise UsageError.

    Accepts --endpoint, --model, and --api-key in both
    "--flag value" and "--flag=value" forms, followed by a run,
    daemon, or list subcommand. run takes an optional workspace
    directory (default ".") and an optional task, as remaining
    words. daemon takes an optional workspace directory. list
    takes neither.
    """
    config = {
        "endpoint": DEFAULT_ENDPOINT,
        "model": DEFAULT_MODEL,
        "api_key": "",
        "mode": None,
        "workspace": ".",
        "task": "",
    }
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--endpoint", "--model", "--api-key"):
            if i + 1 >= len(argv):
                raise UsageError(arg + " needs a value")
            key = {
                "--endpoint": "endpoint",
                "--model": "model",
                "--api-key": "api_key",
            }[arg]
            config[key] = argv[i + 1]
            i += 2
            continue
        if arg.startswith("--endpoint="):
            value = arg[len("--endpoint="):]
            if not value:
                raise UsageError("--endpoint needs a value")
            config["endpoint"] = value
            i += 1
            continue
        if arg.startswith("--model="):
            value = arg[len("--model="):]
            if not value:
                raise UsageError("--model needs a value")
            config["model"] = value
            i += 1
            continue
        if arg.startswith("--api-key="):
            config["api_key"] = arg[len("--api-key="):]
            i += 1
            continue
        if arg.startswith("--"):
            raise UsageError("unknown flag: " + arg)
        if config["mode"] is None:
            if arg not in ("run", "daemon", "list"):
                raise UsageError("unknown subcommand: " + arg)
            config["mode"] = arg
            i += 1
            continue
        if config["mode"] == "list":
            raise UsageError("unexpected argument: " + arg)
        if config["workspace"] == ".":
            config["workspace"] = arg
            i += 1
            continue
        if config["mode"] == "run":
            config["task"] = (config["task"] + " " + arg).strip()
            i += 1
            continue
        raise UsageError("unexpected argument: " + arg)
    if config["mode"] is None:
        raise UsageError("missing subcommand: run, daemon, or list")
    return config


def api_base(endpoint):
    """Turn a model endpoint into a /v1 API base URL."""
    endpoint = endpoint.rstrip("/")
    if endpoint.endswith("/v1"):
        return endpoint
    return endpoint + "/v1"


def chat_url(endpoint):
    """Turn a model endpoint into a chat completions URL."""
    return api_base(endpoint) + "/chat/completions"


def models_url(endpoint):
    """Turn a model endpoint into a models list URL."""
    return api_base(endpoint) + "/models"


class ModelClient:
    """OpenAI-compatible chat completions client, stdlib only."""

    def __init__(self, endpoint, model, api_key="", timeout=120):
        self.url = chat_url(endpoint)
        self.models_url = models_url(endpoint)
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def _headers(self):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        return headers

    def _open(self, request):
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8").strip()
            except Exception:
                detail = ""
            raise RuntimeError(
                "model request failed: HTTP %s%s"
                % (exc.code, (" - " + detail) if detail else "")
            )
        except (urllib.error.URLError, OSError) as exc:
            raise RuntimeError("model request failed: %s" % exc)

    def list_models(self):
        """Return the model ids the server advertises, in order."""
        request = urllib.request.Request(
            self.models_url, headers=self._headers(), method="GET"
        )
        payload = self._open(request)
        return [entry.get("id", "") for entry in payload.get("data") or []]

    def chat(self, messages, tools=None):
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        request = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        payload = self._open(request)
        choices = payload.get("choices") or []
        if not choices:
            raise RuntimeError("model returned no choices")
        return choices[0].get("message") or {}


def execute_tool(name, arguments, workspace):
    """Execute one tool call and return its result as text."""
    if name == "read":
        path = os.path.join(workspace, arguments["path"])
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    if name == "write":
        path = os.path.join(workspace, arguments["path"])
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(arguments["content"])
        return "wrote %s" % arguments["path"]
    if name == "shell":
        proc = subprocess.run(
            arguments["command"],
            shell=True,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=60,
        )
        output = proc.stdout
        if proc.stderr:
            output += "\n[stderr]\n" + proc.stderr
        return output or "(no output)"
    return "unknown tool: %s" % name


def load_schema(workspace):
    """Return the workspace schema from AGENTS.md, or AGENTS.txt.

    The schema is plain text, editable by hand, and is appended to
    the system prompt. Missing file means no extra schema.
    """
    for name in ("AGENTS.md", "AGENTS.txt"):
        path = os.path.join(workspace, name)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                return handle.read()
    return ""


def run_agent(client, workspace, prompt, max_turns=10):
    """Run one agent loop until the model replies without tool calls."""
    system = SYSTEM_PROMPT
    schema = load_schema(workspace)
    if schema:
        system += "\n\nWorkspace schema (from AGENTS.md):\n" + schema
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": prompt},
    ]
    for _ in range(max_turns):
        message = client.chat(messages, tools=TOOLS)
        messages.append(message)
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            return message.get("content") or ""
        for call in tool_calls:
            function = call.get("function") or {}
            try:
                arguments = json.loads(function.get("arguments") or "{}")
            except ValueError:
                arguments = {}
            try:
                result = execute_tool(function.get("name"), arguments, workspace)
            except Exception as exc:  # tool errors go back to the model
                result = "error: %s" % exc
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id"),
                    "content": result,
                }
            )
    return "agent stopped after %d turns" % max_turns


def ensure_wiki(workspace):
    wiki = os.path.join(workspace, "wiki")
    os.makedirs(wiki, exist_ok=True)
    for name in ("index.txt", "log.txt"):
        path = os.path.join(wiki, name)
        if not os.path.exists(path):
            open(path, "w", encoding="utf-8").close()


def append_log(workspace, entry):
    ensure_wiki(workspace)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(os.path.join(workspace, "wiki", "log.txt"), "a", encoding="utf-8") as handle:
        handle.write("%s %s\n" % (stamp, entry))


def list_raw(workspace):
    raw = os.path.join(workspace, "raw")
    if not os.path.isdir(raw):
        return []
    return sorted(
        name
        for name in os.listdir(raw)
        if os.path.isfile(os.path.join(raw, name))
    )


def raw_snapshot(workspace):
    raw = os.path.join(workspace, "raw")
    snapshot = {}
    if not os.path.isdir(raw):
        return snapshot
    for name in os.listdir(raw):
        path = os.path.join(raw, name)
        if os.path.isfile(path):
            stat = os.stat(path)
            snapshot[name] = (stat.st_mtime, stat.st_size)
    return snapshot


def ingest(workspace, client):
    """Ask the agent to ingest everything currently in raw/."""
    ensure_wiki(workspace)
    files = list_raw(workspace)
    if not files:
        return "nothing to ingest"
    prompt = (
        "Ingest these files from raw/: %s. Read each one, write a "
        "plain-text page in wiki/, update wiki/index.txt, and log "
        "each change in wiki/log.txt." % ", ".join(files)
    )
    summary = run_agent(client, workspace, prompt)
    append_log(workspace, "ingest %s: %s" % (", ".join(files), summary))
    return summary


def make_client(config):
    return ModelClient(
        config["endpoint"], config["model"], api_key=config["api_key"]
    )


def run_mode(config):
    client = make_client(config)
    if config["task"]:
        summary = run_agent(client, config["workspace"], config["task"])
        append_log(config["workspace"], "task: %s" % summary)
        print(summary)
        return 0
    print(ingest(config["workspace"], client))
    return 0


def list_mode(config):
    for model_id in make_client(config).list_models():
        print(model_id)
    return 0


def daemon_mode(config, interval=30):
    client = make_client(config)
    seen = raw_snapshot(config["workspace"])
    while True:
        time.sleep(interval)
        current = raw_snapshot(config["workspace"])
        if current != seen:
            seen = current
            try:
                print(ingest(config["workspace"], client))
            except RuntimeError as exc:
                print("jeeves: %s" % exc, file=sys.stderr)


def run_main(argv):
    """Run Jeeves. Returns a process exit code.

    2 means bad arguments. 0 means a successful run or daemon
    start. Daemon mode runs until interrupted.
    """
    try:
        config = parse_args(argv)
    except UsageError as exc:
        print(USAGE, file=sys.stderr)
        print("jeeves: " + str(exc), file=sys.stderr)
        return 2
    try:
        if config["mode"] == "daemon":
            daemon_mode(config)
            return 0
        if config["mode"] == "list":
            return list_mode(config)
        return run_mode(config)
    except RuntimeError as exc:
        print("jeeves: %s" % exc, file=sys.stderr)
        return 1


def main():
    sys.exit(run_main(sys.argv[1:]))


if __name__ == "__main__":
    main()
