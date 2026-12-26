#!/usr/bin/env python3
"""Jeeves: a general-purpose agent in one workspace directory.

A local-model client plus a tool launcher. Python 3, standard library
only, no pip dependencies. There is no sandbox in v1: tools run with
full filesystem access as the dedicated jeeves user, and isolation is
the user's responsibility via a VM or container.

The workspace is a plain folder, not a git repo. No --email, no
identity flags: v1 has no git. The user sets up the job themselves
in a workspace AGENTS.md, if they want one."""

import contextlib
import json
import os
import select
import subprocess
import threading
import sys
import time

try:
    import termios
    import tty
except ImportError:  # Windows: no Esc-during-chat, Ctrl-C still works
    termios = None
    tty = None
import urllib.error
import urllib.request

DEFAULT_ENDPOINT = "http://127.0.0.1:11434/v1"
DEFAULT_MODEL = "local"
USAGE = (
    "usage: jeeves.py [--endpoint <url>] [--model <name>] "
    "[--api-key <key>] run|daemon [workspace-dir] | list"
)

SYSTEM_PROMPT = """You are a general-purpose agent working in one
workspace directory. You have read, write, and shell tools and
full filesystem access as the dedicated jeeves user.

Do the task you are given, using the tools. If a workspace
AGENTS.md or AGENTS.txt schema is provided, follow it. If a task
needs something you cannot do with the tools (for example internet
access, an API, or credentials you do not have), say so plainly
and stop. Do not retry the same failing command more than once.
When done, reply with a short summary and no tool calls."""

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
            "name": "edit",
            "description": (
                "Replace one exact piece of a file with new text. "
                "The old text must appear exactly once in the file."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old": {"type": "string"},
                    "new": {"type": "string"},
                },
                "required": ["path", "old", "new"],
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
    if name == "edit":
        path = os.path.join(workspace, arguments["path"])
        with open(path, "r", encoding="utf-8") as handle:
            content = handle.read()
        old = arguments["old"]
        count = content.count(old)
        if count == 0:
            return "error: old text not found in %s" % arguments["path"]
        if count > 1:
            return (
                "error: old text appears %d times in %s, be more specific"
                % (count, arguments["path"])
            )
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content.replace(old, arguments["new"], 1))
        return "edited %s" % arguments["path"]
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



@contextlib.contextmanager
def thinking_spinner():
    """Animate a spinner on stderr while the model thinks.

    Terminals only; piped output and tests see nothing.
    """
    if not sys.stderr.isatty():
        yield
        return
    stop = threading.Event()
    frames = "|/-\\"

    def spin():
        index = 0
        while not stop.is_set():
            sys.stderr.write("\rthinking %s" % frames[index % len(frames)])
            sys.stderr.flush()
            index += 1
            stop.wait(0.1)
        sys.stderr.write("\r" + " " * 12 + "\r")
        sys.stderr.flush()

    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


def print_tool_call(name, arguments):
    """Show one tool call in the terminal before it runs."""
    detail = ""
    if name in ("read", "write", "edit"):
        detail = str(arguments.get("path", ""))
        if name == "edit":
            detail += ": %s -> %s" % (
                str(arguments.get("old", ""))[:40],
                str(arguments.get("new", ""))[:40],
            )
    elif name == "shell":
        detail = str(arguments.get("command", ""))[:80]
    print(colorize("  > %s %s" % (name, detail), "90"))



def chat_with_escape(client, messages, tools=None):
    """Chat, but return None at once if the user presses Esc.

    The request runs in a worker thread while the main thread
    watches stdin in raw mode. Without a terminal, this is a plain
    chat call. A worker abandoned by Esc is a daemon thread and
    exits with the process.
    """
    if termios is None or not sys.stdin.isatty():
        return client.chat(messages, tools=tools)
    outcome = {}

    def work():
        try:
            outcome["message"] = client.chat(messages, tools=tools)
        except Exception as exc:
            outcome["error"] = exc

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        with thinking_spinner():
            while thread.is_alive():
                ready, _, _ = select.select([sys.stdin], [], [], 0.1)
                if ready:
                    try:
                        data = os.read(fd, 1)
                    except OSError:
                        data = b""
                    if data == b"\x1b":
                        return None
                thread.join(timeout=0.05)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    if "error" in outcome:
        raise outcome["error"]
    return outcome.get("message")


def run_agent(client, workspace, prompt, max_turns=20):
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
        message = chat_with_escape(client, messages, tools=TOOLS)
        if message is None:
            return "stopped by user (Esc)"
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
            print_tool_call(function.get("name"), arguments)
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


def workspace_snapshot(workspace):
    """Map every file under the workspace to (mtime, size)."""
    snapshot = {}
    for root, dirs, files in os.walk(workspace):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            path = os.path.join(root, name)
            stat = os.stat(path)
            snapshot[os.path.relpath(path, workspace)] = (
                stat.st_mtime,
                stat.st_size,
            )
    return snapshot


def watch_task(workspace):
    """Return the daemon task from the schema, or empty string.

    The schema (AGENTS.md or AGENTS.txt) may contain a line:

      watch task: <task to run when workspace files change>
    """
    for line in load_schema(workspace).splitlines():
        if line.lower().startswith("watch task:"):
            return line[len("watch task:"):].strip()
    return ""


def make_client(config):
    return ModelClient(
        config["endpoint"], config["model"], api_key=config["api_key"]
    )


def use_color():
    """Color only on a real terminal, and never with NO_COLOR set."""
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def colorize(text, code):
    """Wrap text in an ANSI color code, or return it unchanged."""
    if not use_color():
        return text
    return "\033[%sm%s\033[0m" % (code, text)


def repl(config):
    """Interactive prompt: one task per line until exit, quit, or EOF."""
    client = make_client(config)
    while True:
        try:
            line = input(colorize("jeeves> ", "1;36"))
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        task = line.strip()
        if not task or task.lower() in ("exit", "quit"):
            if task:
                return 0
            continue
        try:
            print(colorize(run_agent(client, config["workspace"], task), "32"))
        except RuntimeError as exc:
            print("jeeves: %s" % exc, file=sys.stderr)


def run_mode(config):
    if config["task"]:
        print(run_agent(make_client(config), config["workspace"], config["task"]))
        return 0
    return repl(config)


def list_mode(config):
    for model_id in make_client(config).list_models():
        print(model_id)
    return 0


def daemon_mode(config, interval=30):
    task = watch_task(config["workspace"])
    if not task:
        print(
            "jeeves: daemon needs a 'watch task:' line in AGENTS.md",
            file=sys.stderr,
        )
        return 1
    client = make_client(config)
    seen = workspace_snapshot(config["workspace"])
    while True:
        time.sleep(interval)
        current = workspace_snapshot(config["workspace"])
        if current != seen:
            seen = current
            try:
                print(run_agent(client, config["workspace"], task))
            except RuntimeError as exc:
                print("jeeves: %s" % exc, file=sys.stderr)
    return 0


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
            return daemon_mode(config)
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
