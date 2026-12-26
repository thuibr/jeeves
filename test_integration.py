import os
import platform
import unittest

import jeeves


@unittest.skipUnless(
    os.environ.get("JEEVES_INTEGRATION") == "1",
    "set JEEVES_INTEGRATION=1 to run integration tests",
)
class TestIntegration(unittest.TestCase):
    def test_requires_linux(self):
        if platform.system() != "Linux":
            self.skipTest("integration tests require Linux")

    def test_parse_args_round_trip(self):
        config = jeeves.parse_args(["daemon", "/tmp/jeeves-workspace"])
        self.assertEqual(config["mode"], "daemon")
        self.assertEqual(config["workspace"], "/tmp/jeeves-workspace")


if __name__ == "__main__":
    unittest.main()
