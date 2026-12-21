"""Local Gemini request metrics. Stores no prompts, replies, or credentials."""
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, time as midnight, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


def reference_limit(name: str) -> int | None:
    """An unset or invalid local reference limit is displayed as unknown."""
    try:
        value = int(os.getenv(name, "0"))
        return value if value > 0 else None
    except ValueError:
        return None


def token_count(value) -> int | None:
    return value if type(value) is int and value >= 0 else None


class UsageStore:
    def __init__(self, path: Path | None = None):
        self.path = path or Path(__file__).resolve().parents[2] / ".local" / "usage.sqlite3"
        self._dropped = 0
        self._lock = threading.Lock()

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=3)
        db.execute("""CREATE TABLE IF NOT EXISTS requests (
            timestamp INTEGER NOT NULL, model TEXT NOT NULL, success INTEGER NOT NULL,
            http_status INTEGER, input_tokens INTEGER, output_tokens INTEGER
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS requests_model_time ON requests(model, timestamp)")
        return db

    def record(self, model: str, timestamp: int, success: bool, status: int | None,
               input_tokens=None, output_tokens=None):
        # Metrics must never change the privacy decision or expose provider errors.
        try:
            with closing(self._connect()) as db, db:
                db.execute("INSERT INTO requests VALUES (?, ?, ?, ?, ?, ?)",
                           (timestamp, model, int(success), status,
                            token_count(input_tokens), token_count(output_tokens)))
                db.execute("DELETE FROM requests WHERE timestamp < ?", (int(time.time()) - 35 * 86400,))
        except (OSError, sqlite3.Error, OverflowError):
            with self._lock:
                self._dropped += 1

    def summary(self, model: str, days: int, now: int | None = None) -> dict:
        now = int(time.time()) if now is None else now
        pacific = ZoneInfo("America/Los_Angeles")
        today = datetime.fromtimestamp(now, pacific).date()

        def boundary(day):
            return int(datetime.combine(day, midnight.min, tzinfo=pacific).timestamp())

        def aggregate(db, start, end):
            row = db.execute("""SELECT COUNT(*), COALESCE(SUM(success), 0),
                COALESCE(SUM(CASE WHEN http_status = 429 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(input_tokens), 0), COALESCE(SUM(output_tokens), 0),
                COUNT(input_tokens), COUNT(output_tokens)
                FROM requests WHERE model = ? AND timestamp >= ? AND timestamp < ?""",
                             (model, start, end)).fetchone()
            total, successes, limited, inputs, outputs, input_reports, output_reports = row
            return {"requests": total, "successes": successes, "errors": total - successes,
                    "rate_limited": limited, "input_tokens": inputs, "output_tokens": outputs,
                    "input_reports": input_reports, "output_reports": output_reports,
                    "success_rate": successes / total if total else None}

        db = self._connect()
        try:
            # One snapshot keeps the totals and daily buckets consistent during concurrent writes.
            db.execute("BEGIN")
            daily = []
            for offset in reversed(range(days)):
                day = today - timedelta(days=offset)
                daily.append({"date": day.isoformat(),
                              **aggregate(db, boundary(day), boundary(day + timedelta(days=1)))})
            minute = aggregate(db, now - 60, now + 1)
            day = aggregate(db, boundary(today), now + 1)
            period = aggregate(db, boundary(today - timedelta(days=days - 1)), now + 1)
        finally:
            db.close()
        with self._lock:
            dropped = self._dropped
        return {"model": model, "days": days, "period": period, "minute": minute,
                "today": day, "daily": daily, "dropped_since_start": dropped,
                "limits": {"rpm": reference_limit("GEMINI_RPM_LIMIT"),
                           "input_tpm": reference_limit("GEMINI_INPUT_TPM_LIMIT"),
                           "rpd": reference_limit("GEMINI_RPD_LIMIT")}}


usage_store = UsageStore()
