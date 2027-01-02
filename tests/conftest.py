import os
from pathlib import Path
from tempfile import TemporaryDirectory


_test_database = TemporaryDirectory(prefix="ai-interviewer-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_test_database.name) / 'test.db'}"
