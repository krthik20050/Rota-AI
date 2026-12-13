"""Local recovery journal. Audio remains until completion or explicit deletion."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np


class DictationRecoveryStore:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS recoveries (
                id TEXT PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                audio BLOB NOT NULL, metadata TEXT NOT NULL, progress TEXT NOT NULL,
                output TEXT, status TEXT NOT NULL DEFAULT 'pending'
            )""")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA secure_delete=ON")
        return db

    def create(self, record_id, audio, metadata):
        samples = np.asarray(audio, dtype="<f4").reshape(-1)
        if not np.isfinite(samples).all():
            raise ValueError("Recording contains invalid audio samples")
        progress = {"next_sample": 0, "texts": [], "backends": []}
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO recoveries(id,audio,metadata,progress) VALUES (?,?,?,?)",
                (record_id, samples.tobytes(), json.dumps(metadata), json.dumps(progress)),
            )
        return progress

    def checkpoint(self, record_id, progress):
        with closing(self._connect()) as db, db:
            cursor = db.execute(
                "UPDATE recoveries SET progress=? WHERE id=? AND status='pending'",
                (json.dumps(progress), record_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Recovery recording is no longer available")

    def complete(self, record_id, output):
        with closing(self._connect()) as db, db:
            cursor = db.execute(
                "UPDATE recoveries SET output=?,status='ready' WHERE id=?", (output, record_id)
            )
            if cursor.rowcount != 1:
                raise RuntimeError("Recovery recording is no longer available")

    def load(self, record_id):
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT audio,metadata,progress FROM recoveries WHERE id=?", (record_id,)
            ).fetchone()
        if row is None:
            raise ValueError("Recording is no longer available")
        return np.frombuffer(row[0], dtype="<f4"), json.loads(row[1]), json.loads(row[2])

    def list_entries(self):
        # Listing never loads the audio payload into the GUI thread.
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT id,created,progress,output,status FROM recoveries ORDER BY created DESC,id"
            ).fetchall()
        return [
            {
                "id": rid,
                "created": created,
                "text": output if output is not None else " ".join(json.loads(progress)["texts"]),
                "status": status,
            }
            for rid, created, progress, output, status in rows
        ]

    def metadata(self, record_id):
        with closing(self._connect()) as db:
            row = db.execute("SELECT metadata FROM recoveries WHERE id=?", (record_id,)).fetchone()
        if row is None:
            raise ValueError("Recording is no longer available")
        return json.loads(row[0])

    def delete(self, record_id):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM recoveries WHERE id=?", (record_id,))
