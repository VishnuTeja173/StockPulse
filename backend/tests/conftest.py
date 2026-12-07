"""Test environment: an isolated SQLite file, no scheduler, no IPO bootstrap, no network keys."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="stockpulse-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP, 'test.db')}"
os.environ["APP_ENV"] = "test"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["BOOTSTRAP_IPO_DATA"] = "false"
os.environ["GEMINI_API_KEY"] = ""
os.environ["VAPID_PUBLIC_KEY"] = ""
os.environ["VAPID_PRIVATE_KEY"] = ""
