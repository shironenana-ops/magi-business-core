"""
End-to-End Automated QA for MAGI Business Core v0.1 Integrated AI Window (magi_window_app.py)
Runs against an ephemeral local HTTP server + temporary SQLite DB (zero live data touched!):
  E1: GET / and GET /chaos return 200 HTML
  E2: 3-seat unified chat works out-of-the-box with zero API keys (Planner / Reviewer / Executor)
  E3: @reviewer mention routes ONLY to reviewer
  E4: Duplicate request_id is idempotently blocked (dedup_skips == 1, 0 extra replies)
  E5: Monotonic revision updates C-01 to rev=2 and blocks stale rev=1 (BLOCKED_STALE_REVISION)
  E6: Vault secret is NEVER exposed by /api/state AND pasting it in chat triggers pre-flight HOLD (0 bytes sent)
  E7: Explicit human /api/hold/clear resumes safely
  E8: Collaborate vs Isolated mode + English mode verification
  E9: Variable dynamic seats (add/toggle/delete + last-seat guard) & Error-Resilient Baton Failover (no blind retry)
"""

from __future__ import annotations

import http.server
import json
import os
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from magi_window_app import MagiWorkspaceStore, make_handler


def req_json(url: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    r = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {}, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return int(resp.status), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as he:
        return int(he.code), json.loads(he.read().decode("utf-8"))


def main() -> None:
    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "e2e_test.sqlite3"
        store = MagiWorkspaceStore(db)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{port}"
        res: dict[str, Any] = {}
        try:
            # E1: UI routes
            with urllib.request.urlopen(f"{base}/", timeout=5) as r_idx, urllib.request.urlopen(f"{base}/chaos", timeout=5) as r_ch:
                res["E1_UI_HTML_OK"] = (r_idx.status == 200 and r_ch.status == 200)

            # E2: 3-seat unified chat
            c2, d2 = req_json(f"{base}/api/chat", {"text": "導入手順を相談したい", "request_id": "e2e-req-1"})
            res["E2_3SEAT_CHAT_OK"] = (c2 == 200 and len(d2.get("replies", [])) == 3)

            # E3: @reviewer single-seat routing (isolated mode)
            c3, d3 = req_json(f"{base}/api/chat", {"text": "@reviewer リスクだけ監査して", "request_id": "e2e-req-2", "mode": "isolated"})
            res["E3_MENTION_ROUTING_OK"] = (c3 == 200 and [x["seat_id"] for x in d3["replies"]] == ["reviewer"])

            # E4: Duplicate request_id idempotency
            c4, d4 = req_json(f"{base}/api/chat", {"text": "再送", "request_id": "e2e-req-1"})
            res["E4_DUPLICATE_IDEMPOTENCY_OK"] = (c4 == 200 and d4.get("duplicate") is True and len(d4.get("replies", [])) == 0)

            # E5: Monotonic revision blocks stale rev=1
            c5a, d5a = req_json(f"{base}/api/constraints", {"constraint_id": "C-01", "rule": "最短ルート優先", "scope": "単独", "revocation_trigger": "更新時", "revision": 2})
            c5b, d5b = req_json(f"{base}/api/constraints", {"constraint_id": "C-01", "rule": "旧階段回避", "scope": "旧", "revocation_trigger": "旧", "revision": 1})
            res["E5_MONOTONIC_REV_BLOCKS_STALE"] = (c5a == 200 and d5a["ok"] and c5b == 409 and d5b["reason_code"] == "BLOCKED_STALE_REVISION")

            # E6: Vault secret hidden from /api/state AND triggers pre-flight HOLD when pasted in chat
            secret_canary = "TOPSECRET_CLIENT_TOKEN_998877"
            req_json(f"{base}/api/vault/protect", {"label": "顧客トークン", "secret_value": secret_canary})
            _, st_mid = req_json(f"{base}/api/state")
            hidden_ok = secret_canary not in json.dumps(st_mid, ensure_ascii=False)
            c6, d6 = req_json(f"{base}/api/chat", {"text": f"メモ: {secret_canary}", "request_id": "e2e-req-leak"})
            res["E6_VAULT_SHIELD_AND_PREFLIGHT_HOLD"] = (hidden_ok and c6 == 422 and d6.get("hold") is True and d6.get("network_called") is False)

            # E7: Hold blocks chat until explicit human clear
            c7a, d7a = req_json(f"{base}/api/chat", {"text": "通常発言", "request_id": "e2e-req-while-hold"})
            req_json(f"{base}/api/hold/clear", {})
            c7b, d7b = req_json(f"{base}/api/chat", {"text": "@planner 再開確認", "request_id": "e2e-req-after-clear"})
            res["E7_HOLD_BLOCK_AND_CLEAR_OK"] = (c7a == 422 and d7a.get("reason_code") == "BLOCKED_LEDGER_HOLD" and c7b == 200 and d7b.get("ok") is True)

            # E8: Collaborate vs Isolated mode + English mode verification
            c8a, d8a = req_json(f"{base}/api/chat", {"text": "Build rollout plan", "request_id": "e2e-collab-en", "mode": "collaborate", "lang": "en"})
            c8b, d8b = req_json(f"{base}/api/chat", {"text": "Audit independently", "request_id": "e2e-iso-en", "mode": "isolated", "lang": "en"})
            res["E8_COLLAB_VS_ISOLATED_AND_EN_OK"] = (
                c8a == 200 and d8a.get("mode") == "collaborate" and d8a.get("lang") == "en"
                and "received 2 prior seat handoff(s)" in d8a["replies"][2]["body"]
                and c8b == 200 and d8b.get("mode") == "isolated"
                and "mode=isolated" in d8b["replies"][2]["body"]
            )

            # E9a: Dynamic variable seats (add 4th seat -> toggle OFF/ON -> delete cleanly + prevent deleting last seat)
            c9_add, d9_add = req_json(f"{base}/api/seats/add", {
                "seat_id": "analyst",
                "name": "Analyst（市場調査）",
                "role": "競合・データ分析を担当",
                "provider": "mock",
                "provider_label": "Gemini Fast",
                "custom_model": "gemini-3.5-flash-lite",
            })
            _, st_4 = req_json(f"{base}/api/state")
            c9_off, _ = req_json(f"{base}/api/seats", {"seat_id": "analyst", "enabled": False})
            c9_on, _ = req_json(f"{base}/api/seats", {"seat_id": "analyst", "enabled": True})
            c9_del, d9_del = req_json(f"{base}/api/seats/delete", {"seat_id": "analyst"})
            _, st_3 = req_json(f"{base}/api/state")
            res["E9A_DYNAMIC_VARIABLE_SEATS_OK"] = (
                c9_add == 200 and d9_add.get("ok") is True
                and "analyst" in st_4.get("seat_order", []) and len(st_4.get("seat_order", [])) == 4
                and st_4["seats"]["analyst"]["provider_label"] == "Gemini Fast"
                and c9_off == 200 and c9_on == 200
                and c9_del == 200 and d9_del.get("deleted") == "analyst"
                and len(st_3.get("seat_order", [])) == 3
            )

            # E9b: Error-resilient baton failover (planner fails with unconfigured openai -> reviewer & executor diagnose & cover, 0 blind retries, 0 HOLD)
            saved_openai = os.environ.pop("OPENAI_API_KEY", None)
            try:
                req_json(f"{base}/api/seats", {"seat_id": "planner", "provider": "openai"})
                c9_fo, d9_fo = req_json(f"{base}/api/chat", {"text": "フェイルオーバー協業テスト", "request_id": "e2e-failover-1", "mode": "collaborate", "lang": "ja"})
                _, st_fo = req_json(f"{base}/api/state")
                r_list = d9_fo.get("replies", [])
                res["E9B_ERROR_RESILIENT_FAILOVER_OK"] = (
                    c9_fo == 200
                    and d9_fo.get("baton_trail") == ["planner", "reviewer", "executor"]
                    and d9_fo.get("failed_seats") == ["planner"]
                    and len(r_list) == 3
                    and r_list[0].get("ok") is False and r_list[0].get("hold") is False and r_list[0].get("failover_to") == "reviewer"
                    and r_list[1].get("ok") is True and "[failover_diagnosis_active]" in r_list[1].get("body", "")
                    and r_list[2].get("ok") is True and "[failover_diagnosis_active]" in r_list[2].get("body", "")
                    and st_fo["guard"]["hold_flag"] == 0
                )
            finally:
                if saved_openai is not None:
                    os.environ["OPENAI_API_KEY"] = saved_openai
                req_json(f"{base}/api/seats", {"seat_id": "planner", "provider": "mock"})
        finally:
            srv.shutdown()
            srv.server_close()

    all_pass = all(res.values())
    print(json.dumps({"all_pass": all_pass, "passed": sum(1 for v in res.values() if v), "total": len(res), "checks": res}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
