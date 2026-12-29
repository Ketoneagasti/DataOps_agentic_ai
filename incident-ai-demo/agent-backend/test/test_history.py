import unittest
from unittest.mock import patch

from utils.history import find_similar_incidents


@patch("utils.history._servicenow_get")
class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("utils.history.similarities", return_value=([0.0]*3, 0)))

    def test_rank_and_exclude(self, get):
        get.return_value = ({"result": [
            {"number": "INC1", "description": "DB_CONN_TIMEOUT", "close_notes": "current"},
            {"number": "INC2", "description": "database timeout", "close_notes": "slow query"},
            {"number": "INC3", "description": "DB_CONN_TIMEOUT database timeout", "close_notes": "fixed pool"},
            {"number": "INC4", "description": "database backup", "close_notes": "unrelated"},
        ]}, None)
        result = find_similar_incidents("DB_CONN_TIMEOUT database timeout", "inc1")
        self.assertEqual([m["number"] for m in result["matches"]], ["INC3", "INC2"])
        self.assertIn("stateIN6,7", get.call_args.args[1]["sysparm_query"])

    def test_unavailable(self, get):
        get.return_value = (None, "offline")
        self.assertEqual(find_similar_incidents("DB_CONN_TIMEOUT"), {"error": "offline"})

    def test_empty(self, get):
        get.return_value = ({"result": []}, None)
        self.assertEqual(find_similar_incidents("database timeout")["matches"], [])
