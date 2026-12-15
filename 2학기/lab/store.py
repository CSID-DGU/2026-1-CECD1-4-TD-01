"""SQLite 저장(설계서 10장). 모든 기록은 실습실 PC에만 둔다. 얼굴 영상은 저장하지 않는다."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  user_id TEXT PRIMARY KEY, created_at INTEGER, consent_bio INTEGER DEFAULT 0,
  consent_share INTEGER DEFAULT 0, level INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS personas(
  persona_id TEXT PRIMARY KEY, card_json TEXT, validation_json TEXT, passed INTEGER, eval_only INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sessions(
  session_id TEXT PRIMARY KEY, user_id TEXT, persona_id TEXT, desk TEXT, mode TEXT, goal TEXT,
  tension_signal_on INTEGER, started_at INTEGER, ended_at INTEGER, baseline_mu REAL, baseline_sigma REAL,
  iot_mode TEXT, llm_model TEXT, prompt_ver TEXT, classifier_ver TEXT, rules_ver TEXT, criteria_ver TEXT,
  seed INTEGER, parent_session TEXT, parent_turn INTEGER);
CREATE TABLE IF NOT EXISTS turns(
  session_id TEXT, branch_id INTEGER DEFAULT 0, parent_turn INTEGER, idx INTEGER, speaker TEXT, text TEXT,
  t0 INTEGER, t1 INTEGER, t2 INTEGER, gauge_before INTEGER, gauge_after INTEGER, reaction_mode TEXT,
  crisis_cue INTEGER DEFAULT 0, crisis_state TEXT, summary TEXT, state_json TEXT,
  PRIMARY KEY(session_id, branch_id, idx, speaker));
CREATE TABLE IF NOT EXISTS sentences(
  session_id TEXT, branch_id INTEGER DEFAULT 0, turn_idx INTEGER, sent_idx INTEGER, text TEXT, code TEXT,
  conf REAL, source TEXT, rule_tags TEXT, emotion_hit INTEGER, low_conf INTEGER, gauge_delta REAL);
CREATE TABLE IF NOT EXISTS hr_samples(session_id TEXT, ts INTEGER, recv_ts INTEGER, hr REAL, q REAL, valid INTEGER);
CREATE TABLE IF NOT EXISTS events(session_id TEXT, ts INTEGER, type TEXT, payload_json TEXT);
CREATE TABLE IF NOT EXISTS reveals(session_id TEXT, branch_id INTEGER, turn_idx INTEGER, hidden_id TEXT,
  allowed INTEGER, revealed INTEGER);
CREATE TABLE IF NOT EXISTS surveys(session_id TEXT, kind TEXT, run INTEGER, answers_json TEXT, total REAL);
CREATE TABLE IF NOT EXISTS reports(session_id TEXT PRIMARY KEY, report_json TEXT, next_goal TEXT, created_at INTEGER);
CREATE TABLE IF NOT EXISTS attempts(session_id TEXT, missed_idx INTEGER, user_text TEXT, user_codes_json TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS disputes(session_id TEXT, turn_idx INTEGER, sent_idx INTEGER, original_code TEXT,
  user_code TEXT, user_note TEXT, ts INTEGER);
CREATE TABLE IF NOT EXISTS self_reports(user_id TEXT, kind TEXT, phase TEXT, answers_json TEXT, total REAL, ts INTEGER);
CREATE TABLE IF NOT EXISTS expert_surveys(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, version TEXT, user_id TEXT, session_id TEXT, persona_id TEXT,
  consent INTEGER, roles_json TEXT, role_other TEXT, career_years TEXT, answers_json TEXT, comment TEXT);
"""


class Store:
    def __init__(self, path: str | Path = "data/lab.sqlite3") -> None:
        self.path = path if str(path) == ":memory:" else Path(path).resolve()
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
            self._db.commit()

    def insert(self, table: str, row: dict, replace: bool = False) -> None:
        cols = ",".join(row)
        qs = ",".join("?" for _ in row)
        vals = [json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in row.values()]
        verb = "INSERT OR REPLACE" if replace else "INSERT"
        with self._lock:
            self._db.execute(f"{verb} INTO {table}({cols}) VALUES({qs})", vals)
            self._db.commit()

    def update(self, table: str, where: dict, values: dict) -> None:
        sets = ",".join(f"{k}=?" for k in values)
        cond = " AND ".join(f"{k}=?" for k in where)
        vals = [json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in values.values()]
        with self._lock:
            self._db.execute(f"UPDATE {table} SET {sets} WHERE {cond}", vals + list(where.values()))
            self._db.commit()

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, params).fetchall()]

    def delete_session(self, session_id: str) -> None:
        """수련생이 자기 회기 기록을 직접 지운다(설계서 10장)."""
        with self._lock:
            for t in ("turns", "sentences", "hr_samples", "events", "reveals", "surveys", "reports",
                      "attempts", "disputes", "sessions"):
                self._db.execute(f"DELETE FROM {t} WHERE session_id=?", (session_id,))
            self._db.commit()
