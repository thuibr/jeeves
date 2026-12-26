import io
import json
import os
import tempfile
from contextlib import redirect_stdout
from unittest import mock
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import jeeves


class TestParseArgs(unittest.TestCase):
    def test_endpoint_and_model_run_workspace(self):
        config = jeeves.parse_args(
            [
                "--endpoint",
                "http://192.168.1.10:11434/v1",
                "--model",
                "qwen3",
                "run",
                "/srv/jeeves",
                "do it",
            ]
        )
        self.assertEqual(config["endpoint"], "http://192.168.1.10:11434/v1")
        self.assertEqual(config["model"], "qwen3")
        self.assertEqual(config["mode"], "run")
        self.assertEqual(config["workspace"], "/srv/jeeves")
        self.assertEqual(config["task"], "do it")

    def test_defaults(self):
        config = jeeves.parse_args(["run", "ws", "do something"])
        self.assertEqual(config["endpoint"], jeeves.DEFAULT_ENDPOINT)
        self.assertEqual(config["model"], jeeves.DEFAULT_MODEL)
        self.assertEqual(config["api_key"], "")
        self.assertEqual(config["mode"], "run")
        self.assertEqual(config["workspace"], "ws")
        self.assertEqual(config["task"], "do something")

    def test_api_key_both_forms(self):
        config = jeeves.parse_args(["--api-key", "sk-1", "run", "ws", "do it"])
        self.assertEqual(config["api_key"], "sk-1")
        config = jeeves.parse_args(["--api-key=sk-2", "list"])
        self.assertEqual(config["api_key"], "sk-2")
        self.assertEqual(config["mode"], "list")

    def test_run_task_words(self):
        config = jeeves.parse_args(["run", "ws/", "summarize", "raw/note.txt"])
        self.assertEqual(config["workspace"], "ws/")
        self.assertEqual(config["task"], "summarize raw/note.txt")

    def test_list_takes_no_workspace(self):
        with self.assertRaises(jeeves.UsageError):
            jeeves.parse_args(["list", "workspace/"])

    def test_daemon_endpoint_equals_form(self):
        config = jeeves.parse_args(
            ["--endpoint=http://127.0.0.1:1234/v1", "--model=qwen3", "daemon"]
        )
        self.assertEqual(config["endpoint"], "http://127.0.0.1:1234/v1")
        self.assertEqual(config["model"], "qwen3")
        self.assertEqual(config["mode"], "daemon")

    def test_invalid(self):
        bad = [
            ["--email", "you@example.com", "run"],
            ["--unknown", "run"],
            ["--endpoint"],
            ["--endpoint=", "run"],
            ["--model"],
            ["--model=", "run"],
            ["daemon", "a", "b"],
            ["frobnicate"],
            [],
        ]
        for argv in bad:
            with self.assertRaises(jeeves.UsageError):
                jeeves.parse_args(argv)


class TestChatUrl(unittest.TestCase):
    def test_v1_endpoint(self):
        self.assertEqual(
            jeeves.chat_url("http://x/v1"),
            "http://x/v1/chat/completions",
        )

    def test_bare_endpoint(self):
        self.assertEqual(
            jeeves.chat_url("https://tunnel.example.com/"),
            "https://tunnel.example.com/v1/chat/completions",
        )


class TestExecuteTool(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = self.tmp.name

    def test_write_then_read(self):
        result = jeeves.execute_tool(
            "write", {"path": "wiki/note.txt", "content": "hello"}, self.workspace
        )
        self.assertIn("wrote", result)
        self.assertEqual(
            jeeves.execute_tool("read", {"path": "wiki/note.txt"}, self.workspace),
            "hello",
        )

    def test_edit_replaces_unique_text(self):
        jeeves.execute_tool(
            "write", {"path": "a.txt", "content": "alpha beta gamma"}, self.workspace
        )
        result = jeeves.execute_tool(
            "edit", {"path": "a.txt", "old": "beta", "new": "delta"}, self.workspace
        )
        self.assertIn("edited", result)
        self.assertEqual(
            jeeves.execute_tool("read", {"path": "a.txt"}, self.workspace),
            "alpha delta gamma",
        )

    def test_edit_missing_text_errors(self):
        jeeves.execute_tool(
            "write", {"path": "a.txt", "content": "alpha"}, self.workspace
        )
        result = jeeves.execute_tool(
            "edit", {"path": "a.txt", "old": "nope", "new": "x"}, self.workspace
        )
        self.assertIn("not found", result)

    def test_edit_ambiguous_text_errors(self):
        jeeves.execute_tool(
            "write", {"path": "a.txt", "content": "one one"}, self.workspace
        )
        result = jeeves.execute_tool(
            "edit", {"path": "a.txt", "old": "one", "new": "two"}, self.workspace
        )
        self.assertIn("be more specific", result)

    def test_shell(self):
        result = jeeves.execute_tool("shell", {"command": "echo hi"}, self.workspace)
        self.assertIn("hi", result)

    def test_unknown_tool(self):
        self.assertIn("unknown", jeeves.execute_tool("nope", {}, self.workspace))


class FakeModel:
    """Serves canned chat completions: read, then write, then done."""

    def __init__(self):
        self.responses = [
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "1",
                                    "type": "function",
                                    "function": {
                                        "name": "read",
                                        "arguments": json.dumps(
                                            {"path": "raw/note.txt"}
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "2",
                                    "type": "function",
                                    "function": {
                                        "name": "write",
                                        "arguments": json.dumps(
                                            {
                                                "path": "wiki/note.txt",
                                                "content": "Summary of note.",
                                            }
                                        ),
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
            {
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "Ingested note.txt.",
                        }
                    }
                ]
            },
        ]
        self.index = 0

    def handler(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                self.rfile.read(length)
                payload = outer.responses[min(outer.index, len(outer.responses) - 1)]
                outer.index += 1
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        return Handler


class TestAgentLoop(unittest.TestCase):
    def test_task_end_to_end(self):
        with tempfile.TemporaryDirectory() as workspace:
            os.makedirs(os.path.join(workspace, "raw"))
            with open(os.path.join(workspace, "raw", "note.txt"), "w") as handle:
                handle.write("A source note about testing.")
            fake = FakeModel()
            server = HTTPServer(("127.0.0.1", 0), fake.handler())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = "http://127.0.0.1:%d" % server.server_address[1]
                client = jeeves.ModelClient(endpoint, "local")
                captured = io.StringIO()
                with redirect_stdout(captured):
                    summary = jeeves.run_agent(
                        client, workspace, "summarize raw/note.txt"
                    )
            finally:
                server.shutdown()
            self.assertIn("> read raw/note.txt", captured.getvalue())
            self.assertIn("> write wiki/note.txt", captured.getvalue())
            self.assertIn("Ingested", summary)
            with open(os.path.join(workspace, "wiki", "note.txt")) as handle:
                self.assertIn("Summary of note.", handle.read())


class TestLoadSchema(unittest.TestCase):
    def test_missing_schema(self):
        with tempfile.TemporaryDirectory() as workspace:
            self.assertEqual(jeeves.load_schema(workspace), "")

    def test_agents_md_preferred(self):
        with tempfile.TemporaryDirectory() as workspace:
            with open(os.path.join(workspace, "AGENTS.md"), "w") as handle:
                handle.write("schema here")
            self.assertEqual(jeeves.load_schema(workspace), "schema here")

    def test_watch_task(self):
        with tempfile.TemporaryDirectory() as workspace:
            with open(os.path.join(workspace, "AGENTS.md"), "w") as handle:
                handle.write("watch task: process new files\n")
            self.assertEqual(jeeves.watch_task(workspace), "process new files")
        with tempfile.TemporaryDirectory() as workspace:
            self.assertEqual(jeeves.watch_task(workspace), "")


class TestListModels(unittest.TestCase):
    def test_list_models_and_auth_header(self):
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen["authorization"] = self.headers.get("Authorization")
                body = json.dumps(
                    {"data": [{"id": "alpha"}, {"id": "beta"}]}
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            endpoint = "http://127.0.0.1:%d" % server.server_address[1]
            client = jeeves.ModelClient(endpoint, "local", api_key="sk-test")
            self.assertEqual(client.list_models(), ["alpha", "beta"])
            self.assertEqual(seen["authorization"], "Bearer sk-test")
        finally:
            server.shutdown()


class TestModelErrors(unittest.TestCase):
    def test_http_error_surfaces_server_message(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                self.rfile.read(length)
                body = json.dumps(
                    {"error": {"message": "Host is not allowed"}}
                ).encode("utf-8")
                self.send_response(403)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            endpoint = "http://127.0.0.1:%d" % server.server_address[1]
            client = jeeves.ModelClient(endpoint, "local")
            with self.assertRaises(RuntimeError) as caught:
                client.chat([{"role": "user", "content": "hi"}])
            self.assertIn("403", str(caught.exception))
            self.assertIn("Host is not allowed", str(caught.exception))
        finally:
            server.shutdown()


class TestChatWithEscape(unittest.TestCase):
    def test_esc_aborts_the_request(self):
        class SlowClient:
            def chat(self, messages, tools=None):
                time.sleep(5)
                return {"role": "assistant", "content": "too late"}

        class FakeStdin:
            def isatty(self):
                return True

            def fileno(self):
                return 0

        fake_termios = mock.Mock()
        fake_termios.tcgetattr.return_value = "settings"
        with (
            mock.patch("jeeves.termios", fake_termios),
            mock.patch("jeeves.tty"),
            mock.patch("sys.stdin", FakeStdin()),
            mock.patch("select.select", return_value=([object()], [], [])),
            mock.patch("os.read", return_value=b"\x1b"),
        ):
            result = jeeves.chat_with_escape(SlowClient(), [])
        self.assertIsNone(result)

    def test_without_tty_it_is_a_plain_chat(self):
        class FakeClient:
            def chat(self, messages, tools=None):
                return {"role": "assistant", "content": "ok"}

        result = jeeves.chat_with_escape(FakeClient(), [])
        self.assertEqual(result["content"], "ok")


class TestThinkingSpinner(unittest.TestCase):
    def test_spinner_is_quiet_when_not_a_tty(self):
        with jeeves.thinking_spinner():
            pass

    def test_spinner_animates_on_a_tty(self):
        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        fake = FakeTTY()
        with mock.patch("sys.stderr", fake):
            with jeeves.thinking_spinner():
                time.sleep(0.25)
        self.assertIn("thinking", fake.getvalue())


class TestColor(unittest.TestCase):
    def test_no_color_when_not_a_tty(self):
        self.assertFalse(jeeves.use_color())
        self.assertEqual(jeeves.colorize("jeeves> ", "1;36"), "jeeves> ")


class TestRepl(unittest.TestCase):
    def test_repl_runs_task_then_exits(self):
        with tempfile.TemporaryDirectory() as workspace:
            fake = FakeModel()
            server = HTTPServer(("127.0.0.1", 0), fake.handler())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = "http://127.0.0.1:%d" % server.server_address[1]
                config = {
                    "endpoint": endpoint,
                    "model": "local",
                    "api_key": "",
                    "mode": "run",
                    "workspace": workspace,
                    "task": "",
                }
                with mock.patch(
                    "builtins.input", side_effect=["write a note", "exit"]
                ):
                    self.assertEqual(jeeves.repl(config), 0)
            finally:
                server.shutdown()


class TestRunMode(unittest.TestCase):
    def test_run_mode_task(self):
        with tempfile.TemporaryDirectory() as workspace:
            with open(os.path.join(workspace, "AGENTS.md"), "w") as handle:
                handle.write("keep pages short")
            fake = FakeModel()
            server = HTTPServer(("127.0.0.1", 0), fake.handler())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                endpoint = "http://127.0.0.1:%d" % server.server_address[1]
                config = {
                    "endpoint": endpoint,
                    "model": "local",
                    "api_key": "",
                    "mode": "run",
                    "workspace": workspace,
                    "task": "write a note",
                }
                self.assertEqual(jeeves.run_mode(config), 0)
            finally:
                server.shutdown()


class TestRunMain(unittest.TestCase):
    def test_bad_args_exit_2(self):
        self.assertEqual(jeeves.run_main(["--email", "x@y", "run"]), 2)

    def test_model_error_exit_1_no_traceback(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                self.rfile.read(length)
                body = b"forbidden"
                self.send_response(403)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as workspace:
                os.makedirs(os.path.join(workspace, "raw"))
                with open(os.path.join(workspace, "raw", "note.txt"), "w") as handle:
                    handle.write("note")
                endpoint = "http://127.0.0.1:%d" % server.server_address[1]
                code = jeeves.run_main(
                    ["--endpoint", endpoint, "run", workspace, "do it"]
                )
            self.assertEqual(code, 1)
        finally:
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
