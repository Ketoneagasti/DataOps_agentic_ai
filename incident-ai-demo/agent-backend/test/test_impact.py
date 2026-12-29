from unittest import TestCase
from unittest.mock import patch
from utils.impact import CATALOG, analyze_impact, validate_catalog

DAG = "inventory_pipeline_demo"


class Impact(TestCase):
    def test_invalid_chains(self):
        for tasks in ([], "task", ["x", "x"], [" "], [None]):
            with self.subTest(tasks=tasks), self.assertRaisesRegex(ValueError, "tasks"):
                validate_catalog({DAG: {"tasks": tasks, "consumers": []}})

    def test_invalid_consumers(self):
        config = CATALOG[DAG]
        for field, value in (("requires", "missing"), ("owner", ""), ("example", "false")):
            consumer = {**config["consumers"][0], field: value}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                validate_catalog({DAG: {**config, "consumers": [consumer]}})

    def test_hypothetical(self):
        data = analyze_impact(DAG, "extract_inventory")
        self.assertEqual(data["mode"], "What-if scenario")
        self.assertEqual(len(data["downstream_at_risk"]), 3)
        self.assertEqual(len(data["consumers"]), 2)
        self.assertTrue(all(item["example"] for item in data["consumers"]))

    @patch("utils.impact.get_airflow_logs")
    def test_failed_load(self, logs):
        logs.side_effect = [{"logs":'{"event":"Task failed with exception"}'}, {"error":"missing"}]
        data = analyze_impact(DAG, "load_inventory", "run")
        self.assertEqual(data["mode"], "Failure logged")
        self.assertEqual(data["downstream_at_risk"], ["validate_inventory"])
        self.assertEqual(data["nodes"][1]["state"],"unknown")

    @patch("utils.impact.get_airflow_logs")
    def test_success_breaks_chain(self, logs):
        logs.return_value = {"logs":'{"event":"Task instance in success state"}'}
        data = analyze_impact(DAG, "load_inventory", "run")
        self.assertFalse(data["consumers"])
        self.assertFalse(data["downstream_at_risk"])

    def test_validation_only(self):
        data = analyze_impact(DAG, "validate_inventory")
        self.assertEqual(len(data["consumers"]),1)
        self.assertFalse(data["downstream_at_risk"])
        self.assertIn("error", analyze_impact(DAG, "unknown"))
