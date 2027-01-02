"""Local daily call budget shared by scheduled and interactive worker processes."""

from datetime import date
import fcntl
import json
import os
from pathlib import Path
import tempfile


def save(path: Path, value: dict):
    """Publish a whole private checkpoint. Readers can use the old one until replacement."""
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as stream:
        tmp = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def _read(path, day):
    try:
        record = json.loads(path.read_bytes())
    except FileNotFoundError:
        return 0
    if (
        not isinstance(record, dict)
        or type(record.get("calls")) is not int
        or record["calls"] < 0
        or not isinstance(record.get("day"), str)
        or date.fromisoformat(record["day"]).isoformat() != record["day"]
        or record["day"] > day.isoformat()
    ):
        raise ValueError("Invalid budget or local date")
    return record["calls"] if record["day"] == day.isoformat() else 0


def used(state_dir: Path) -> int:
    return _read(state_dir / "budget.json", date.today())


def reserve(state_dir: Path, limit: int) -> bool:
    """Consume one call before invoking a model. Failed attempts are still charged."""
    if type(limit) is not int or limit < 0:
        raise ValueError("Invalid daily limit")
    with (state_dir / ".budget.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        day = date.today()
        path = state_dir / "budget.json"
        calls = _read(path, day)
        if calls >= limit:
            return False
        save(path, {"day": day.isoformat(), "calls": calls + 1})
        return True
