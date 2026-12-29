import unittest
from types import SimpleNamespace
from unittest.mock import patch

from google.genai import types
from utils import changes, recovery as r


class Recovery(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ctx = SimpleNamespace(user_id="test", session=SimpleNamespace(id="recovery"))
        self.run = "manual__2026-12-28T00:00:00+00:00"
        self.enterContext(patch.object(r, "credentials", return_value={}))
        self.enterContext(patch.object(r.time, "sleep"))
        self.logs = self.enterContext(patch.object(r, "get_airflow_logs",
                                                   return_value={"logs": "DB_CONN_TIMEOUT: test"}))
        self.api = self.enterContext(patch.object(r, "api"))
        self.failed = [None, {"state": "failed"}, {"state": "failed", "try_number": 1}]
        changes._pending.clear()

    async def send(self, command):
        self.ctx.user_content = types.Content(role="user", parts=[types.Part(text=command)])
        return (await changes.handle_confirmation(self.ctx)).parts[0].text

    async def test_replay_once_with_validation(self):
        self.api.side_effect = self.failed * 2 + [{}, {"state": "success",
            "conf": {"recovery_of": self.run}}, {"state": "success"}]
        cmd = r.preview_recovery(self.run, self.ctx)["preview"]["command"]
        self.assertTrue(all(c.args[0] == "GET" for c in self.api.call_args_list))
        self.assertIn("validation passed", await self.send(cmd))
        self.assertIn("No matching", await self.send(cmd))
        writes = [c for c in self.api.call_args_list if c.args[0] == "POST"]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0].kwargs["json"]["dag_run_id"], r.recovery_id(self.run))

    async def test_stale(self):
        self.api.side_effect = self.failed + [None, {"state": "failed"}, {"state":"failed", "try_number":2}]
        cmd = r.preview_recovery(self.run, self.ctx)["preview"]["command"]
        self.assertIn("changed", await self.send(cmd))
        self.assertTrue(all(c.args[0] == "GET" for c in self.api.call_args_list))

    def test_unsupported(self):
        self.api.side_effect = self.failed
        self.logs.return_value = {"logs": "schema error"}
        for run in ("../bad", "heal__123", self.run):
            self.assertIn("error", r.preview_recovery(run, self.ctx))
        self.assertFalse(changes._pending)

    def test_existing_recovery_requires_validation(self):
        self.api.side_effect = [{"state":"success", "conf":{"recovery_of":self.run}}, {"state":"skipped"}]
        self.assertIn("unverified", r.preview_recovery(self.run, self.ctx)["status"])
        self.assertFalse(changes._pending)
