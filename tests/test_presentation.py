"""발표용 데이터: 내 그래프·인사이트를 저장했다가 다른 브라우저(새 ID)에서 그대로 불러온다."""
import os
import tempfile
from pathlib import Path

os.environ.setdefault("DB_PATH", str(Path(tempfile.mkdtemp()) / "t.db"))
os.environ["ENABLE_SCHEDULER"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app import presentation  # noqa: E402
from app.db import get_conn  # noqa: E402
from app.main import app  # noqa: E402

OWNER = {"X-User-Id": "pres-owner-0001"}
GUEST = {"X-User-Id": "p-guest-000001"}


def test_save_and_load_presentation(monkeypatch, tmp_path):
    monkeypatch.setattr(presentation, "BUNDLED", tmp_path / "none.json")
    with TestClient(app) as cl:
        with get_conn() as c:
            c.execute("DELETE FROM meta WHERE k=?", (presentation.META_KEY,))
        assert cl.get("/api/presentation").json() == {"available": False}
        assert cl.post("/api/presentation/load", headers=GUEST).status_code == 404
        assert cl.post("/api/presentation/save", headers=OWNER).status_code == 400  # 아직 데이터 없음

        cl.post("/api/signals", json={"kind": "keyword", "items": ["인공지능", "창업"]}, headers=OWNER)
        with get_conn() as c:
            c.execute("INSERT INTO insights(user_id,date,title,content_md,generated_by) VALUES(?,?,?,?,?)",
                      (OWNER["X-User-Id"], "2026-12-01", "발표 칼럼", "# 발표 칼럼\n본문", "test"))
        owner_graph = cl.get("/api/graph", headers=OWNER).json()
        s = cl.post("/api/presentation/save", headers=OWNER).json()
        assert s["available"] and s["nodes"] == len(owner_graph["nodes"]) > 0 and s["insights"] == 1

        r = cl.post("/api/presentation/load", headers=GUEST)
        assert r.status_code == 200
        guest_graph = cl.get("/api/graph", headers=GUEST).json()
        assert sorted(n["id"] for n in guest_graph["nodes"]) == sorted(n["id"] for n in owner_graph["nodes"])
        assert len(guest_graph["links"]) == len(owner_graph["links"])
        ins = cl.get("/api/insight", headers=GUEST).json()["insight"]
        assert ins["title"] == "발표 칼럼" and ins["date"] == "2026-12-01"

        # 발표 중 클릭해도 저장해 둔 원본(소유자 데이터·스냅샷)은 바뀌지 않는다
        cl.post("/api/signals", json={"kind": "keyword", "items": ["로봇"]}, headers=GUEST)
        assert cl.get("/api/presentation").json()["nodes"] == s["nodes"]
        assert len(cl.get("/api/graph", headers=OWNER).json()["nodes"]) == len(owner_graph["nodes"])

        exp = cl.get("/api/presentation/export")
        assert exp.status_code == 200 and "attachment" in exp.headers["content-disposition"]


def test_bundled_snapshot_used_when_db_empty(monkeypatch, tmp_path):
    import json
    f = tmp_path / "snap.json"
    f.write_text(json.dumps({"version": 1, "saved_at": "2026-12-14T00:00:00+00:00",
                             "interest_nodes": [{"label": "인공지능", "kind": "category", "weight": 1.0, "sources": "{}"}],
                             "insights": [], "signals": [], "interest_edges": [], "bookmarks": [{"notice_id": -5}]},
                            ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(presentation, "BUNDLED", f)
    with get_conn() as c:
        c.execute("DELETE FROM meta WHERE k=?", (presentation.META_KEY,))
    out = presentation.load("p-bundled-0001")
    assert out["available"] and out["nodes"] == 1
    with get_conn() as c:
        assert c.execute("SELECT COUNT(*) FROM bookmarks WHERE user_id='p-bundled-0001'").fetchone()[0] == 0
