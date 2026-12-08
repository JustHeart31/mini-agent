import unittest

from src.environments.local import LocalEnvironment
from src.exceptions import Submitted


class TestLocalEnvironment(unittest.TestCase):
    def setUp(self):
        self.env = LocalEnvironment(timeout=2)

    def test_basic_command(self):
        res = self.env.execute({"command": "echo hello_mini_agent"})
        self.assertEqual(res["returncode"], 0)
        self.assertEqual(res["output"].strip(), "hello_mini_agent")
        self.assertEqual(res["exception_info"], "")

    def test_nonzero_returncode(self):
        res = self.env.execute({"command": "echo boom >&2 && exit 42"})
        self.assertEqual(res["returncode"], 42)
        self.assertIn("boom", res["output"])

    def test_timeout_kills_process_group(self):
        res = self.env.execute({"command": "echo start && sleep 10"}, timeout=1)
        self.assertEqual(res["returncode"], -1)
        self.assertIn("timed out", res["exception_info"])
        self.assertIn("start", res["output"])

    def test_submitted_signal(self):
        cmd = "printf 'COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT\\nAll tests passed!\\n'"
        with self.assertRaises(Submitted) as ctx:
            self.env.execute({"command": cmd})
        exit_msg = ctx.exception.messages[0]
        self.assertEqual(exit_msg["role"], "exit")
        self.assertEqual(exit_msg["extra"]["exit_status"], "Submitted")
        self.assertEqual(exit_msg["extra"]["submission"].strip(), "All tests passed!")


if __name__ == "__main__":
    unittest.main()
