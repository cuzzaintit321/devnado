import os
import tempfile
import unittest
from unittest.mock import patch

with patch.dict(os.environ, {
    "GITHUB_OWNER":"example", "GITHUB_TOKEN":"test",
    "OPENAI_API_KEY":"test", "AI_MODEL":"test", "REPOSITORIES":"sandbox"
}):
    import worker

class BudgetTests(unittest.TestCase):
    def test_persistent_cap(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(worker, "DB", directory+"/jobs.db"), patch.object(worker,"MAX_DAILY_REQUESTS",2):
                self.assertTrue(worker.reserve_request())
                self.assertTrue(worker.reserve_request())
                self.assertFalse(worker.reserve_request())
    def test_invalid_repository_rejected(self):
        with patch.object(worker,"gh") as gh:
            with self.assertRaises(ValueError):
                worker.work("../invalid")
            gh.assert_not_called()

if __name__ == "__main__":
    unittest.main()
