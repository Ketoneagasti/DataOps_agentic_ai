import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from utils import correlation as c

DAG = "inventory_pipeline_demo"
TASK = "load_inventory"


def log(day, event="Task instance in success state"):
    return {"logs": json.dumps({"timestamp": f"2026-12-{day}T12:00:00Z", "event": event})}


class Correlation(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(c, "LOGS", self.root))
        self.logs = self.enterContext(patch.object(c, "get_airflow_logs"))
        self.logs.return_value = log(15, "Task failed with exception")
        self.github = self.enterContext(patch.object(c, "github", return_value=[]))

    def test_window_and_diff(self):
        days = {"early":10, "latest":12, "heal__demo":13, "future":16}
        for run in days:
            (self.root / ("dag_id="+DAG) / ("run_id="+run) / "task_id=validate_inventory").mkdir(parents=True)
        self.logs.side_effect = lambda dag, task, run: log(days[run]) if run in days else log(15,"Task failed with exception")
        item = {"sha":"a"*40, "html_url":"https://github.com/example/demo/commit/abc",
                "commit":{"committer":{"date":"2026-12-14T00:00:00Z"}, "message":"change"}}
        self.github.side_effect = [[item], {"files":[{"filename":"other","patch":"irrelevant"},
            {"filename":c.PIPELINES[DAG],"patch":"+ def load_inventory():"}]}]
        result = c.correlate_changes(DAG,TASK,"failed")
        self.assertEqual(result["baseline_run"],"latest")
        self.assertTrue(result["commits"][0]["task_mentioned"])
        self.assertFalse(result["deployed_revision_verified"])
        self.assertEqual(self.github.call_args_list[0].args[1]["since"],"2026-12-12T12:00:00+00:00")

    def test_fallback(self):
        result = c.correlate_changes(DAG,TASK,"failed")
        self.assertEqual(result["since"],"2026-12-14T12:00:00+00:00")
        self.assertEqual(result["commits"],[])
        self.assertNotIn("error",result)

    def test_no_failure(self):
        self.logs.return_value = log(15)
        self.assertIn("error",c.correlate_changes(DAG,TASK,"bad"))
        self.github.assert_not_called()

    def test_lookup_error(self):
        self.github.side_effect = ValueError("GitHub HTTP 403")
        self.assertEqual(c.correlate_changes(DAG,TASK,"failed")["error"],"GitHub HTTP 403")
