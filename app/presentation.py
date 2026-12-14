"""발표용 데이터: 내 컴퓨터(브라우저)의 관심 그래프·인사이트를 저장해 두고, 처음 보는 컴퓨터에서 불러온다.

- save(uid): 이 사용자의 신호·그래프·칼럼·저장 목록을 스냅샷(JSON)으로 만들어 서버 DB(meta)에 보관한다.
- load(uid): 스냅샷을 이 사용자(보통 발표용으로 새로 만든 ID) 아래에 그대로 복사한다.
  DB에 저장된 것이 없으면 저장소에 동봉한 app/presentation_snapshot.json 을 쓴다.

그래프는 노드·엣지를 그대로 복사하므로 저장한 순간과 똑같이 보인다 (다시 계산하지 않음).
"""
from __future__ import annotations

import hmac
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .db import get_conn, meta_get, meta_set

META_KEY = "presentation_snapshot"
BUNDLED = Path(__file__).resolve().parent / "presentation_snapshot.json"
VERSION = 1

# 테이블별로 복사할 컬럼 (user_id 제외)
TABLES = {
    "signals": ("kind", "item", "created_at"),
    "interest_nodes": ("label", "kind", "weight", "sources"),
    "interest_edges": ("a", "b", "weight"),
    "insights": ("date", "title", "content_md", "generated_by", "ctx_hash", "ctx_tokens_est", "topic",
                 "deep_md", "deep_by", "created_at"),
    "bookmarks": ("notice_id", "created_at"),
}


class PasswordError(Exception):
    def __init__(self, msg: str, status: int):
        super().__init__(msg)
        self.status = status


def check_password(given: str | None) -> None:
    """저장·내보내기 전에 서버 환경 변수 PRESENTATION_PASSWORD와 비교한다 (UI만이 아니라 서버에서 막음)."""
    expected = config.PRESENTATION_PASSWORD
    if not expected:
        raise PasswordError("서버에 발표용 저장 비밀번호(PRESENTATION_PASSWORD)가 설정되지 않아 저장할 수 없습니다", 503)
    if not isinstance(given, str) or not given or not hmac.compare_digest(given.encode(), expected.encode()):
        time.sleep(1)  # 무작위 대입을 느리게
        raise PasswordError("비밀번호가 맞지 않습니다", 403)


def build(user_id: str) -> dict:
    snap = {"version": VERSION, "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with get_conn() as c:
        for t, cols in TABLES.items():
            snap[t] = [dict(r) for r in c.execute(f"SELECT {','.join(cols)} FROM {t} WHERE user_id=?", (user_id,))]
    return snap


def summary(snap: dict | None) -> dict:
    if not snap:
        return {"available": False}
    return {"available": True, "saved_at": snap.get("saved_at"), "nodes": len(snap.get("interest_nodes", [])),
            "insights": len(snap.get("insights", [])), "signals": len(snap.get("signals", []))}


def save(user_id: str) -> dict:
    snap = build(user_id)
    if not snap["interest_nodes"] and not snap["insights"]:
        raise ValueError("저장할 관심 그래프나 인사이트가 없습니다")
    meta_set(META_KEY, json.dumps(snap, ensure_ascii=False))
    return summary(snap)


def current() -> dict | None:
    """DB에 저장한 스냅샷이 우선, 없으면 저장소에 동봉한 파일."""
    raw = meta_get(META_KEY)
    if raw:
        return json.loads(raw)
    if BUNDLED.exists():
        return json.loads(BUNDLED.read_text(encoding="utf-8"))
    return None


def load(user_id: str, snap: dict | None = None) -> dict:
    snap = snap if snap is not None else current()
    if not snap:
        raise LookupError("저장된 발표용 데이터가 없습니다")
    with get_conn() as c:
        c.execute("INSERT OR IGNORE INTO users(id) VALUES(?)", (user_id,))
        existing = {r[0] for r in c.execute("SELECT id FROM notices")}
        for t, cols in TABLES.items():
            c.execute(f"DELETE FROM {t} WHERE user_id=?", (user_id,))
            rows = snap.get(t, [])
            if t == "bookmarks":  # 다른 DB에서 만든 스냅샷이면 없는 공지는 건너뛴다
                rows = [r for r in rows if r.get("notice_id") in existing]
            if rows:
                c.executemany(
                    f"INSERT OR REPLACE INTO {t}(user_id,{','.join(cols)}) VALUES(?{',?' * len(cols)})",
                    [(user_id, *(r.get(k) for k in cols)) for r in rows])
    return summary(snap)
