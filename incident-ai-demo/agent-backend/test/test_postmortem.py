import unittest
from unittest.mock import patch
from utils import changes


class Postmortem(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(
            changes.os.environ,
            SERVICENOW_URL="https://example.invalid",
            SERVICENOW_USER="test",
            SERVICENOW_PASSWORD="test",
        ))

    def apply(self, returned="6", prior="2", target="6"):
        row = dict(number="INC123", sys_id="abc", sys_mod_count="2", state=prior)
        fields = dict(state=target, close_notes="Fixed pool\n# injected")
        result = dict(row, close_notes=fields["close_notes"], state=returned, resolved_at="2026-12-13 09:15:00")
        with patch.object(changes,"incident",return_value=row), patch.object(changes.requests,"request") as request:
            request.return_value.status_code = 200
            request.return_value.json.return_value = {"result": result}
            message = changes.apply_change("update",row,fields)
            request.assert_called_once()
            return message

    def test_resolution(self):
        message = self.apply()
        self.assertIn("# RCA and postmortem draft",message)
        self.assertIn("2026-12-13 09:15:00",message)
        self.assertIn("Fixed pool",message)
        self.assertNotIn("\n# injected",message)

    def test_closed(self):
        self.assertIn("# RCA",self.apply("7","6","7"))

    def test_unverified_or_unchanged(self):
        self.assertNotIn("# RCA",self.apply("2"))
        self.assertNotIn("# RCA",self.apply(prior="6"))
