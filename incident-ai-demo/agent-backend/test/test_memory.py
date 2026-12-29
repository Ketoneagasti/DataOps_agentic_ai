import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from utils import memory
from utils.history import find_similar_incidents


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"number":"INC1", "description":"Cannot connect to the SQL server", "close_notes":"Check listener"},
            {"number":"INC2", "description":"Missing inventory CSV file", "close_notes":"Restore file"},
        ]
        self.enterContext(patch("utils.history._servicenow_get",
                                return_value=({"result":self.rows}, None)))

    def test_paraphrase(self):
        with patch("utils.history.similarities", return_value=([0.64,0.14],2)):
            result = find_similar_incidents("Database connection refused")
        self.assertEqual(len(result["matches"]),1)
        self.assertEqual(result["matches"][0]["basis"],"semantic")
        self.assertEqual(result["matches"][0]["resolution"],"Check listener")

    def test_weak_lead_only(self):
        with patch("utils.history.similarities", return_value=([0.45,0.40],2)):
            result = find_similar_incidents("Database connection refused")
        self.assertEqual(len(result["matches"]),1)
        self.assertTrue(result["matches"][0]["tentative"])

    def test_fallback(self):
        with patch("utils.history.similarities", side_effect=OSError()):
            result = find_similar_incidents("missing inventory")
        self.assertEqual(result["retrieval"],"keyword")
        self.assertEqual(result["matches"][0]["number"],"INC2")

    @unittest.skipUnless((memory.ROOT/"model_quantized.onnx").exists(), "Run utils/setup_memory.py")
    def test_local_index(self):
        self.encoder = memory.model()
        with TemporaryDirectory() as temp, patch.object(memory, "ROOT", Path(temp)):
            # Load assets from their installed location, isolating the test database.
            with patch.object(memory, "model", return_value=self.encoder):
                def lookup():
                    return find_similar_incidents("Database connection refused")
                first = lookup()
                self.assertEqual(first["indexed"],2)
                self.assertEqual(first["matches"][0]["number"],"INC1")
                self.rows[0]["close_notes"]="New resolution"
                self.assertEqual(lookup()["indexed"],0)
                self.assertEqual(lookup()["matches"][0]["resolution"],"New resolution")
                self.rows[1]["description"]="Different problem"
                self.assertEqual(lookup()["indexed"],1)
                self.rows.pop(0)
                self.assertFalse(lookup()["matches"])
