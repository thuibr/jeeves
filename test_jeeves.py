import unittest

import jeeves


class TestParseArgs(unittest.TestCase):
    def test_model_run_workspace(self):
        config = jeeves.parse_args(
            ["--model", "http://192.168.1.10:11434/v1", "run", "/srv/jeeves"]
        )
        self.assertEqual(config["model"], "http://192.168.1.10:11434/v1")
        self.assertEqual(config["mode"], "run")
        self.assertEqual(config["workspace"], "/srv/jeeves")

    def test_defaults(self):
        config = jeeves.parse_args(["run"])
        self.assertEqual(config["model"], jeeves.DEFAULT_MODEL)
        self.assertEqual(config["mode"], "run")
        self.assertEqual(config["workspace"], ".")

    def test_daemon_model_equals_form(self):
        config = jeeves.parse_args(
            ["--model=http://127.0.0.1:1234/v1", "daemon"]
        )
        self.assertEqual(config["model"], "http://127.0.0.1:1234/v1")
        self.assertEqual(config["mode"], "daemon")

    def test_invalid(self):
        bad = [
            ["--email", "you@example.com", "run"],
            ["--unknown", "run"],
            ["--model"],
            ["--model=", "run"],
            ["run", "a", "b"],
            ["frobnicate"],
            [],
        ]
        for argv in bad:
            with self.assertRaises(jeeves.UsageError):
                jeeves.parse_args(argv)


class TestRunMain(unittest.TestCase):
    def test_bad_args_exit_2(self):
        self.assertEqual(jeeves.run_main(["--email", "x@y", "run"]), 2)

    def test_scaffold_exit_1(self):
        self.assertEqual(jeeves.run_main(["run"]), 1)
        self.assertEqual(jeeves.run_main(["daemon"]), 1)


if __name__ == "__main__":
    unittest.main()
