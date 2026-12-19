"""SQLite store. All pipeline state lives here so that a restart loses nothing."""
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS events(event_id TEXT PRIMARY KEY, order_id TEXT, type TEXT, occurred_at TEXT, received_at TEXT, payload TEXT, status TEXT, seq INTEGER);
CREATE TABLE IF NOT EXISTS dup_events(id INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT, received_at TEXT);
CREATE TABLE IF NOT EXISTS orders(order_id TEXT PRIMARY KEY, state TEXT, state_since TEXT, account_id TEXT, created_at TEXT, paid_at TEXT, rev INTEGER, doc TEXT, payments TEXT, cancel_requested INTEGER DEFAULT 0, autofixed INTEGER DEFAULT 0, ever_held INTEGER DEFAULT 0, first_submitted_at TEXT, stock_override INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS transitions(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, from_state TEXT, to_state TEXT, at TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS refused(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, from_state TEXT, to_state TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS fixes(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, rule TEXT, field TEXT, before TEXT, after TEXT, at TEXT, applied INTEGER);
CREATE TABLE IF NOT EXISTS exceptions(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, code TEXT, subject TEXT, owner TEXT, blocking INTEGER, opened_at TEXT, detail TEXT, suggested_fix TEXT, status TEXT, resolved_at TEXT, resolution TEXT, UNIQUE(order_id, code, subject));
CREATE TABLE IF NOT EXISTS lines(key TEXT PRIMARY KEY, order_id TEXT, line_no INTEGER, rev INTEGER, sku TEXT, qty INTEGER, kind TEXT, payload TEXT, payload_hash TEXT, status TEXT, attempts INTEGER DEFAULT 0, next_at TEXT, queued_at TEXT, batch_day TEXT, job_id TEXT, shipped_qty INTEGER DEFAULT 0, via_lookup INTEGER DEFAULT 0, hold_reason TEXT, redrives INTEGER DEFAULT 0, submitted_at TEXT, tracking TEXT, maybe_sent INTEGER DEFAULT 0, first_due_at TEXT);
CREATE TABLE IF NOT EXISTS batches(batch_day TEXT PRIMARY KEY, cut_at TEXT, file_hash TEXT, n_lines INTEGER);
CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, op TEXT, ok INTEGER, detail TEXT);
CREATE TABLE IF NOT EXISTS updates_seen(update_id TEXT PRIMARY KEY, at TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS notifications(dedupe_key TEXT PRIMARY KEY, order_id TEXT, account_id TEXT, kind TEXT, at TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS reservations(order_id TEXT, sku TEXT, qty INTEGER, at TEXT, active INTEGER);
CREATE TABLE IF NOT EXISTS recon(check_name TEXT, ref TEXT, detail TEXT, first_day TEXT, last_day TEXT, open INTEGER, PRIMARY KEY(check_name, ref));
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT, signal TEXT, started_at TEXT, cleared_at TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS quarantine(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, raw TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS tracking(tracking_no TEXT PRIMARY KEY, order_id TEXT);
CREATE TABLE IF NOT EXISTS stale_edits(id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, event_id TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS holding_log(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, at TEXT, reason TEXT, event TEXT);
CREATE TABLE IF NOT EXISTS cancel_requests(order_id TEXT PRIMARY KEY, requested_at TEXT, status TEXT, next_at TEXT);
CREATE INDEX IF NOT EXISTS ix_events_status ON events(status);
CREATE INDEX IF NOT EXISTS ix_events_order ON events(order_id, status);
CREATE INDEX IF NOT EXISTS ix_events_seq ON events(seq);
CREATE INDEX IF NOT EXISTS ix_orders_state ON orders(state);
CREATE INDEX IF NOT EXISTS ix_lines_status ON lines(status, next_at);
CREATE INDEX IF NOT EXISTS ix_lines_order ON lines(order_id, line_no);
CREATE INDEX IF NOT EXISTS ix_exceptions_status ON exceptions(status);
CREATE INDEX IF NOT EXISTS ix_calls_at ON calls(at);
"""


class Store:
    def __init__(self, path):
        self.path = str(path)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA synchronous=OFF")
        self.db.executescript(SCHEMA)
        self.db.commit()

    def q(self, sql, args=()):
        return self.db.execute(sql, args).fetchall()

    def one(self, sql, args=()):
        return self.db.execute(sql, args).fetchone()

    def x(self, sql, args=()):
        return self.db.execute(sql, args)

    def commit(self):
        self.db.commit()

    def close(self):
        try:
            self.db.close()
        except sqlite3.Error:
            pass

    def get_meta(self, k, default=None):
        r = self.one("SELECT v FROM meta WHERE k=?", (k,))
        return r["v"] if r else default

    def set_meta(self, k, v):
        self.x("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
