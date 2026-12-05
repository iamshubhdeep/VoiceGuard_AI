"""SQLite audit ledger. No raw transcript or customer ID is persisted."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from src.hybrid import HybridResult


class CallConflict(Exception):
    """A call ID was reused for different normalized input."""


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=True, allow_nan=False).encode()).hexdigest()


SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    call_id TEXT PRIMARY KEY,
    input_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audits (
    audit_id INTEGER PRIMARY KEY,
    call_id TEXT NOT NULL REFERENCES calls(call_id),
    revision TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('PASS','FAIL','REVIEW_REQUIRED')),
    result_json TEXT NOT NULL,
    processing_ms REAL NOT NULL CHECK(processing_ms >= 0),
    created_at TEXT NOT NULL,
    UNIQUE(call_id, revision)
);
CREATE TABLE IF NOT EXISTS violations (
    audit_id INTEGER NOT NULL REFERENCES audits(audit_id),
    policy_id TEXT NOT NULL,
    event_seq INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('CONFIRMED','CANDIDATE')),
    PRIMARY KEY(audit_id, policy_id, event_seq, kind)
);
CREATE INDEX IF NOT EXISTS audit_status_idx ON audits(status, audit_id);
CREATE INDEX IF NOT EXISTS violation_policy_idx ON violations(policy_id, audit_id);
"""


class Repository:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA busy_timeout=5000')
            yield db
        finally:
            db.close()

    @staticmethod
    def _record(row, reused=False):
        return {'audit_id': row['audit_id'], 'revision': row['revision'],
                'created_at': row['created_at'], 'processing_ms': row['processing_ms'],
                'reused': reused, 'result': HybridResult.model_validate_json(row['result_json']).model_dump(mode='json')}

    @staticmethod
    def _check_identity(db, call_id, digest):
        row = db.execute('SELECT input_hash FROM calls WHERE call_id=?', (call_id,)).fetchone()
        if row and row['input_hash'] != digest:
            raise CallConflict()

    def lookup(self, call_id, digest, revision):
        with self.connection() as db:
            # Identity and audit lookup must use the same read snapshot. Otherwise
            # a conflicting call could commit between the two SELECT statements.
            db.execute('BEGIN')
            self._check_identity(db, call_id, digest)
            row = db.execute('SELECT * FROM audits WHERE call_id=? AND revision=?', (call_id, revision)).fetchone()
            record = self._record(row, True) if row else None
            db.commit()
            return record

    def save(self, digest, revision, result, processing_ms):
        # Compute outside the write lock; concurrent requests can compute twice but
        # only one committed record wins. Recheck identity inside the transaction.
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                self._check_identity(db, result.call_id, digest)
                row = db.execute('SELECT * FROM audits WHERE call_id=? AND revision=?',
                                 (result.call_id, revision)).fetchone()
                if row:
                    record = self._record(row, True)
                    db.commit()
                    return record
                db.execute('INSERT INTO calls(call_id,input_hash) VALUES(?,?) ON CONFLICT(call_id) DO NOTHING',
                           (result.call_id, digest))
                cursor = db.execute('INSERT INTO audits(call_id,revision,status,result_json,processing_ms,created_at) VALUES(?,?,?,?,?,?)',
                                    (result.call_id, revision, result.status, result.model_dump_json(), processing_ms,
                                     datetime.now(timezone.utc).isoformat()))
                audit_id = cursor.lastrowid
                self._insert_violations(db, audit_id, result)
                record = self._record(db.execute('SELECT * FROM audits WHERE audit_id=?', (audit_id,)).fetchone())
                db.commit()
                return record
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _insert_violations(db, audit_id, result):
        rows = [(audit_id, f.policy_id, f.event_seq, 'CONFIRMED') for f in result.findings]
        rows += [(audit_id, s.policy_id, s.event_seq, 'CANDIDATE') for s in result.semantic_signals]
        # Advisory contextual/telemetry hints also belong in policy-filtered history.
        rows += [(audit_id, r.code.split('_', 1)[0], r.event_seq, 'CANDIDATE')
                 for r in result.review_reasons if r.event_seq is not None
                 and r.code.split('_', 1)[0] in {'P006','P007','P008','P009','P010'}]
        db.executemany('INSERT INTO violations VALUES(?,?,?,?)', sorted(set(rows)))

    def get(self, audit_id):
        with self.connection() as db:
            row = db.execute('SELECT * FROM audits WHERE audit_id=?', (audit_id,)).fetchone()
            return self._record(row) if row else None

    def list(self, *, limit=50, after_id=0, status=None, policy_id=None):
        clauses, params = ['a.audit_id > ?'], [after_id]
        if status:
            clauses.append('a.status = ?'); params.append(status)
        if policy_id:
            clauses.append('EXISTS(SELECT 1 FROM violations v WHERE v.audit_id=a.audit_id AND v.policy_id=?)')
            params.append(policy_id)
        with self.connection() as db:
            rows = db.execute('SELECT a.* FROM audits a WHERE ' + ' AND '.join(clauses) +
                              ' ORDER BY a.audit_id LIMIT ?', (*params, limit + 1)).fetchall()
        return {'items': [self._record(row) for row in rows[:limit]],
                'next_after_id': rows[limit-1]['audit_id'] if len(rows) > limit else None}

    def stats(self):
        with self.connection() as db:
            # One snapshot for mutually consistent aggregate counts.
            db.execute('BEGIN')
            counts = {s: 0 for s in ('PASS','FAIL','REVIEW_REQUIRED')}
            counts.update({row['status']: row['n'] for row in db.execute('SELECT status,COUNT(*) n FROM audits GROUP BY status')})
            policies = [dict(row) for row in db.execute('SELECT policy_id,kind,COUNT(*) AS count FROM violations GROUP BY policy_id,kind ORDER BY policy_id,kind')]
            calls = db.execute('SELECT COUNT(*) FROM calls').fetchone()[0]
            db.commit()
        return {'unique_calls': calls, 'total_audits': sum(counts.values()), 'status_counts': counts,
                'policy_counts': policies}

    def ping(self):
        with self.connection() as db:
            db.execute('SELECT 1 FROM audits LIMIT 1').fetchone()
