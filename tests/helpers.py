import os
import tempfile
import unittest

# Keep the test run's action log away from the real one.
os.environ["ALCOVIA_ACTIONS_LOG"] = os.path.join(tempfile.mkdtemp(), "actions_log.jsonl")

from alcovia.service import Service  # noqa: E402

SERVICE = Service()


class ToolTest(unittest.TestCase):
    def setUp(self):
        SERVICE.reset()

    def call(self, tool, caller_id, role, **args):
        return SERVICE.call(tool, {"caller_id": caller_id, "role": role, "args": args})

    def ok(self, tool, caller_id, role, **args):
        r = self.call(tool, caller_id, role, **args)
        self.assertTrue(r["ok"], r)
        return r["data"]

    def err(self, code, tool, caller_id, role, **args):
        r = self.call(tool, caller_id, role, **args)
        self.assertFalse(r["ok"], r)
        self.assertEqual(r["error"]["code"], code, r)
        self.assertTrue(r["error"]["message"])
        return r["error"]["message"]

    def action_log(self):
        from alcovia.store import LOG_PATH
        return [l for l in LOG_PATH.read_text().splitlines() if l.strip()]
