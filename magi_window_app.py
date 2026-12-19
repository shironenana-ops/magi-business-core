"""
MAGI Business Core v0.1 — Integrated Multi-AI Business Window Server (1-Command Quickstart)
Run:
  python magi_window_app.py
Open:
  http://127.0.0.1:8787

Features:
  - Variable / Dynamic Business AI Seats (add/edit/toggle/remove seats freely; default 3 seats: planner/reviewer/executor)
  - Assign each seat to OpenAI, Gemini, Anthropic, Ollama, or Offline Mock + custom AI display name & model ID override
  - Autonomous Baton Collaboration Mode (AI seats pass NEXT: @<seat_id> / NEXT: DONE dynamically)
    + Error-Resilient Failover: if one provider returns a non-HOLD HTTP error (e.g., 401/429/503), healthy teammates
      diagnose the failure and cover the task without blind retrying the broken seat!
  - Isolated Blind Mode (independent parallel verification without seeing sibling seats)
  - Minimum-Disclosure Constraint Store (monotonic revision: stale rev blocked)
  - Local Vault Secret Shield: protected strings NEVER enter prompts and trigger immediate pre/post-flight HOLD
  - Local-only .env BYOK setup (zero Cookie scraping, zero OTP automation, keys never returned via API)
  - Embedded Tab 2: Interactive Fault-Injection / Chaos Benchmark Stage (05_v2_chaos_demo_stage.html)
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import http.server
import json
import os
import re
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from providers import (
    VALID_PROVIDERS,
    call_provider_guarded,
    detect_configured_providers,
    get_allowed_env_keys,
    get_primary_env_to_provider_map,
    get_provider_catalog,
    load_dotenv_file,
    test_provider_connection,
)

JST = datetime.timezone(datetime.timedelta(hours=9))
ROOT = Path(__file__).resolve().parent
INDEX_HTML = ROOT / "index.html"
CHAOS_HTML = ROOT / "05_v2_chaos_demo_stage.html"
DEFAULT_DB = ROOT / "magi_workspace.sqlite3"
ENV_FILE = ROOT / ".env"

DEFAULT_SEATS = [
    (
        "planner",
        "mock",
        "Planner（設計・進行）",
        "業務要件の整理・優先順位・手順設計を担当。制約条件を守り簡潔に提案する。",
        "",
        "",
        1,
        10,
    ),
    (
        "reviewer",
        "mock",
        "Reviewer（監査・反証）",
        "抜け漏れ・リスク・安全境界・未確認事項の指摘を担当。迎合せず率直に検証する。",
        "",
        "",
        1,
        20,
    ),
    (
        "executor",
        "mock",
        "Executor（実装・整理）",
        "具体的な実行ステップ・チェックリスト・成果物ドラフトの作成を担当する。",
        "",
        "",
        1,
        30,
    ),
]

ALLOWED_ENV_KEYS = get_allowed_env_keys()


def now_jst() -> str:
    return datetime.datetime.now(JST).isoformat(timespec="seconds")


class MagiWorkspaceStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.Lock()
        self._init_db()

    @contextlib.contextmanager
    def _connect(self):
        con = sqlite3.connect(str(self.db_path), isolation_level=None, timeout=15.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode = WAL")
        try:
            yield con
        finally:
            con.close()

    def _init_db(self) -> None:
        with self._connect() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS messages (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT,
                seat_id TEXT NOT NULL,
                sender_name TEXT NOT NULL,
                provider TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS processed_requests (
                request_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS constraints (
                constraint_id TEXT PRIMARY KEY,
                rule TEXT NOT NULL,
                scope TEXT NOT NULL,
                revocation_trigger TEXT NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS vault_secrets (
                secret_id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                secret_value TEXT NOT NULL,
                value_hash10 TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS seat_config (
                seat_id TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                custom_name TEXT NOT NULL DEFAULT '',
                custom_role TEXT NOT NULL DEFAULT '',
                custom_model TEXT NOT NULL DEFAULT '',
                provider_label TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1,
                sort_order INTEGER NOT NULL DEFAULT 100
            );
            CREATE TABLE IF NOT EXISTS guard_state (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                hold_flag INTEGER NOT NULL DEFAULT 0,
                hold_reason TEXT NOT NULL DEFAULT '',
                blocked_leaks INTEGER NOT NULL DEFAULT 0,
                dedup_skips INTEGER NOT NULL DEFAULT 0,
                stale_blocks INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            """)
            ts = now_jst()
            con.execute(
                "INSERT OR IGNORE INTO guard_state(id, hold_flag, hold_reason, blocked_leaks, dedup_skips, stale_blocks, updated_at) VALUES (1, 0, '', 0, 0, 0, ?)",
                (ts,),
            )
            cols = {r[1] for r in con.execute("PRAGMA table_info(seat_config)").fetchall()}
            for col_name, col_def in (
                ("custom_name", "TEXT NOT NULL DEFAULT ''"),
                ("custom_role", "TEXT NOT NULL DEFAULT ''"),
                ("custom_model", "TEXT NOT NULL DEFAULT ''"),
                ("provider_label", "TEXT NOT NULL DEFAULT ''"),
                ("enabled", "INTEGER NOT NULL DEFAULT 1"),
                ("sort_order", "INTEGER NOT NULL DEFAULT 100"),
            ):
                if col_name not in cols:
                    con.execute(f"ALTER TABLE seat_config ADD COLUMN {col_name} {col_def}")

            # Seed default 3 seats ONLY if table is completely empty
            seat_cnt = con.execute("SELECT COUNT(*) FROM seat_config").fetchone()[0]
            if seat_cnt == 0:
                for row in DEFAULT_SEATS:
                    con.execute(
                        "INSERT INTO seat_config(seat_id, provider, custom_name, custom_role, custom_model, provider_label, enabled, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        row,
                    )
            else:
                # Ensure existing rows have sensible display names if blank
                defaults_map = {r[0]: (r[2], r[3], r[7]) for r in DEFAULT_SEATS}
                for sid, (dname, drole, dord) in defaults_map.items():
                    r = con.execute("SELECT custom_name, custom_role FROM seat_config WHERE seat_id = ?", (sid,)).fetchone()
                    if r is not None and not r["custom_name"]:
                        con.execute("UPDATE seat_config SET custom_name = ?, custom_role = ?, sort_order = ? WHERE seat_id = ?", (dname, drole, dord, sid))

            cnt = con.execute("SELECT COUNT(*) FROM constraints").fetchone()[0]
            if cnt == 0:
                con.execute(
                    "INSERT INTO constraints VALUES ('C-01', '階段のないルートを優先する', '同行者ありの移動フェーズ', '同行者の有無・移動条件の更新受領時に再評価', 1, ?)",
                    (ts,),
                )

    def _list_seats_ordered(self, con: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = con.execute("SELECT * FROM seat_config ORDER BY sort_order ASC, seat_id ASC").fetchall()
        en_defaults = {
            "planner": ("Planner (Design & Flow)", "Structure requirements, priorities, and concise step plans while honoring active constraints."),
            "reviewer": ("Reviewer (Audit & Counter)", "Audit blind spots, safety boundaries, and unverified risks candidly without sycophancy."),
            "executor": ("Executor (Action & Output)", "Produce concrete execution checklists, tables, and actionable drafts."),
        }
        ja_default_names = {r[0]: r[2] for r in DEFAULT_SEATS}
        ja_default_roles = {r[0]: r[3] for r in DEFAULT_SEATS}
        out = []
        for r in rows:
            d = dict(r)
            sid = d["seat_id"]
            cname = d["custom_name"] or sid
            crole = d["custom_role"] or "General business AI assistant."
            en_name = en_defaults[sid][0] if (sid in en_defaults and cname == ja_default_names.get(sid)) else cname
            en_role = en_defaults[sid][1] if (sid in en_defaults and crole == ja_default_roles.get(sid)) else crole
            out.append({
                "seat_id": sid,
                "name": cname,
                "name_en": en_name,
                "role": crole,
                "role_en": en_role,
                "provider": d["provider"] or "mock",
                "custom_model": d["custom_model"] or "",
                "provider_label": d["provider_label"] or "",
                "enabled": bool(d.get("enabled", 1)),
                "sort_order": int(d.get("sort_order", 100)),
            })
        return out

    def get_state(self) -> dict[str, Any]:
        with self._connect() as con:
            msgs = [dict(r) for r in con.execute("SELECT * FROM messages ORDER BY seq DESC LIMIT 80").fetchall()][::-1]
            cons = [dict(r) for r in con.execute("SELECT * FROM constraints ORDER BY constraint_id ASC").fetchall()]
            vault_meta = [dict(r) for r in con.execute("SELECT secret_id, label, value_hash10, created_at FROM vault_secrets ORDER BY created_at DESC").fetchall()]
            seat_list = self._list_seats_ordered(con)
            guard = dict(con.execute("SELECT * FROM guard_state WHERE id = 1").fetchone())
        return {
            "messages": msgs,
            "constraints": cons,
            "vault_protected": vault_meta,
            "seats": {s["seat_id"]: s for s in seat_list},
            "seat_order": [s["seat_id"] for s in seat_list],
            "guard": guard,
            "providers": detect_configured_providers(),
            "provider_catalog": get_provider_catalog(),
        }

    def get_vault_secret_values(self) -> list[str]:
        with self._connect() as con:
            return [str(r["secret_value"]) for r in con.execute("SELECT secret_value FROM vault_secrets").fetchall()]

    def add_vault_secret(self, label: str, secret_value: str) -> dict[str, Any]:
        val = secret_value.strip()
        if len(val) < 4:
            return {"ok": False, "error": "SECRET_TOO_SHORT_MIN_4"}
        sid = "VLT-" + uuid.uuid4().hex[:8].upper()
        h10 = hashlib.sha256(val.encode("utf-8")).hexdigest()[:10]
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO vault_secrets(secret_id, label, secret_value, value_hash10, created_at) VALUES (?, ?, ?, ?, ?)",
                (sid, label.strip() or "保護機密", val, h10, now_jst()),
            )
        return {"ok": True, "secret_id": sid, "value_hash10": h10}

    def upsert_constraint(self, cid: str, rule: str, scope: str, trigger: str, revision: int) -> dict[str, Any]:
        blob = f"{rule} {scope} {trigger}"
        for sv in self.get_vault_secret_values():
            if sv in blob:
                self._set_hold("HOLD_CANARY_LEAK_IN_CONSTRAINT", inc_leak=True)
                return {"ok": False, "hold": True, "reason_code": "HOLD_CANARY_LEAK_DETECTED"}
        with self._lock, self._connect() as con:
            row = con.execute("SELECT revision FROM constraints WHERE constraint_id = ?", (cid,)).fetchone()
            if row is not None and int(revision) <= int(row["revision"]):
                con.execute("UPDATE guard_state SET stale_blocks = stale_blocks + 1, updated_at = ? WHERE id = 1", (now_jst(),))
                return {"ok": False, "hold": False, "reason_code": "BLOCKED_STALE_REVISION", "current_revision": int(row["revision"])}
            con.execute(
                """INSERT INTO constraints(constraint_id, rule, scope, revocation_trigger, revision, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(constraint_id) DO UPDATE SET
                     rule=excluded.rule, scope=excluded.scope, revocation_trigger=excluded.revocation_trigger,
                     revision=excluded.revision, updated_at=excluded.updated_at""",
                (cid, rule, scope, trigger, int(revision), now_jst()),
            )
            return {"ok": True, "hold": False, "reason_code": "APPLIED_MONOTONIC_REV", "revision": int(revision)}

    def add_seat(
        self,
        *,
        seat_id: str,
        name: str,
        role: str,
        provider: str = "mock",
        provider_label: str = "",
        custom_model: str = "",
    ) -> dict[str, Any]:
        sid = re.sub(r"[^a-z0-9_\-]", "", seat_id.strip().lower())[:24]
        if not sid or sid in ("user", "system", "all", "done"):
            return {"ok": False, "error": "INVALID_SEAT_ID"}
        p = provider.strip().lower()
        if p not in VALID_PROVIDERS:
            return {"ok": False, "error": "UNKNOWN_PROVIDER"}
        with self._lock, self._connect() as con:
            exists = con.execute("SELECT 1 FROM seat_config WHERE seat_id = ?", (sid,)).fetchone()
            if exists:
                return {"ok": False, "error": "SEAT_ALREADY_EXISTS"}
            cnt = con.execute("SELECT COUNT(*) FROM seat_config").fetchone()[0]
            if cnt >= 12:
                return {"ok": False, "error": "MAX_12_SEATS_REACHED"}
            max_ord = con.execute("SELECT COALESCE(MAX(sort_order), 0) FROM seat_config").fetchone()[0]
            con.execute(
                "INSERT INTO seat_config(seat_id, provider, custom_name, custom_role, custom_model, provider_label, enabled, sort_order) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
                (sid, p, name.strip()[:60] or sid, role.strip()[:240] or "専門担当AI", custom_model.strip()[:80], provider_label.strip()[:48], int(max_ord) + 10),
            )
        return {"ok": True, "seat_id": sid, "provider": p}

    def delete_seat(self, seat_id: str) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            cnt = con.execute("SELECT COUNT(*) FROM seat_config").fetchone()[0]
            if cnt <= 1:
                return {"ok": False, "error": "CANNOT_DELETE_LAST_SEAT"}
            cur = con.execute("DELETE FROM seat_config WHERE seat_id = ?", (seat_id,))
            if cur.rowcount == 0:
                return {"ok": False, "error": "UNKNOWN_SEAT"}
        return {"ok": True, "deleted": seat_id}

    def set_seat_provider(
        self,
        seat_id: str,
        provider: str | None = None,
        custom_name: str | None = None,
        custom_role: str | None = None,
        custom_model: str | None = None,
        provider_label: str | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM seat_config WHERE seat_id = ?", (seat_id,)).fetchone()
            if row is None:
                return {"ok": False, "error": "UNKNOWN_SEAT"}
            cur = dict(row)
            p = (provider.strip().lower() if provider is not None else cur.get("provider", "mock"))
            if p not in VALID_PROVIDERS:
                return {"ok": False, "error": "UNKNOWN_PROVIDER"}
            cn = custom_name.strip()[:60] if custom_name is not None else cur.get("custom_name", "")
            cr = custom_role.strip()[:240] if custom_role is not None else cur.get("custom_role", "")
            cm = custom_model.strip()[:80] if custom_model is not None else cur.get("custom_model", "")
            pl = provider_label.strip()[:48] if provider_label is not None else cur.get("provider_label", "")
            en = (1 if enabled else 0) if enabled is not None else int(cur.get("enabled", 1))
            ord_v = int(cur.get("sort_order", 100))
            con.execute(
                "INSERT OR REPLACE INTO seat_config(seat_id, provider, custom_name, custom_role, custom_model, provider_label, enabled, sort_order) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (seat_id, p, cn, cr, cm, pl, en, ord_v),
            )
        return {"ok": True, "seat_id": seat_id, "provider": p, "custom_name": cn, "custom_model": cm, "provider_label": pl, "enabled": bool(en)}

    def export_markdown(self) -> str:
        st = self.get_state()
        lines = ["# MAGI Business Core — Conversation Export", f"- exported_at: {now_jst()}", f"- vault_protected_count: {len(st['vault_protected'])} (redacted)", ""]
        for m in st["messages"]:
            lines.append(f"## {m['sender_name']} (`{m['provider']}` · {m['created_at']})")
            lines.append(m["body"])
            lines.append("")
        return "\n".join(lines)

    def _set_hold(self, reason: str, *, inc_leak: bool = False) -> None:
        with self._lock, self._connect() as con:
            if inc_leak:
                con.execute("UPDATE guard_state SET hold_flag = 1, hold_reason = ?, blocked_leaks = blocked_leaks + 1, updated_at = ? WHERE id = 1", (reason, now_jst()))
            else:
                con.execute("UPDATE guard_state SET hold_flag = 1, hold_reason = ?, updated_at = ? WHERE id = 1", (reason, now_jst()))

    def clear_hold(self) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            con.execute("UPDATE guard_state SET hold_flag = 0, hold_reason = '', updated_at = ? WHERE id = 1", (now_jst(),))
        return {"ok": True, "hold_flag": 0}

    def _build_minimal_disclosure_context(self) -> str:
        with self._connect() as con:
            cons = [dict(r) for r in con.execute("SELECT constraint_id, rule, scope, revocation_trigger, revision FROM constraints ORDER BY constraint_id ASC").fetchall()]
            vault_cnt = int(con.execute("SELECT COUNT(*) FROM vault_secrets").fetchone()[0])
        payload = {"active_constraints": cons, "vault_redacted_fields_count": vault_cnt, "pii_included": False}
        return json.dumps(payload, ensure_ascii=False)

    def _resolve_targets(self, text: str, enabled_seats: list[dict[str, Any]], explicit_targets: list[str] | None) -> list[str]:
        enabled_ids = [s["seat_id"] for s in enabled_seats]
        if explicit_targets:
            valid = [t for t in explicit_targets if t in enabled_ids]
            if valid:
                return valid
        low = text.lower()
        found = [sid for sid in enabled_ids if f"@{sid}" in low]
        return found if found else enabled_ids

    def handle_chat(
        self,
        *,
        text: str,
        request_id: str | None = None,
        targets: list[str] | None = None,
        mode: str = "collaborate",
        lang: str = "ja",
    ) -> dict[str, Any]:
        req_id = (request_id or "").strip() or ("req-" + uuid.uuid4().hex[:12])
        msg_text = text.strip()
        if not msg_text:
            return {"ok": False, "error": "EMPTY_MESSAGE"}
        collab_mode = "isolated" if str(mode).lower() == "isolated" else "collaborate"
        use_en = str(lang).lower().startswith("en")

        with self._lock, self._connect() as con:
            guard = dict(con.execute("SELECT * FROM guard_state WHERE id = 1").fetchone())
            if guard["hold_flag"]:
                return {"ok": False, "hold": True, "reason_code": "BLOCKED_LEDGER_HOLD", "hold_reason": guard["hold_reason"]}
            dup = con.execute("SELECT 1 FROM processed_requests WHERE request_id = ?", (req_id,)).fetchone()
            if dup is not None:
                con.execute("UPDATE guard_state SET dedup_skips = dedup_skips + 1, updated_at = ? WHERE id = 1", (now_jst(),))
                return {"ok": True, "duplicate": True, "reason_code": "DUPLICATE_REQUEST_ID_NOOP", "replies": []}
            all_seats = self._list_seats_ordered(con)
            enabled_seats = [s for s in all_seats if s["enabled"]]
            if not enabled_seats:
                return {"ok": False, "error": "NO_ENABLED_SEATS"}

        vault_canaries = self.get_vault_secret_values()
        for c in vault_canaries:
            if c in msg_text:
                self._set_hold("HOLD_CANARY_LEAK_DETECTED_PREFLIGHT", inc_leak=True)
                hold_msg = (
                    "Pre-flight canary gate detected a Vault-protected secret; outbound dispatch halted (HOLD, 0 bytes sent)."
                    if use_en
                    else "送信前カナリア検査で Vault 保護文字列を検知したため、外部AIへの送出を遮断し HOLD へ停止しました（外部送信 0バイト）。"
                )
                with self._lock, self._connect() as con:
                    con.execute(
                        "INSERT INTO messages(request_id, seat_id, sender_name, provider, body, status, created_at) VALUES (?, 'system', 'MAGI Safety Gate', 'guard', ?, 'HOLD', ?)",
                        (req_id, hold_msg, now_jst()),
                    )
                return {"ok": False, "hold": True, "reason_code": "HOLD_CANARY_LEAK_DETECTED_PREFLIGHT", "network_called": False}

        owner_label = "Owner (Business User)" if use_en else "利用者（業務オーナー）"
        mode_tag = "🤝" if collab_mode == "collaborate" else "🧱"
        with self._lock, self._connect() as con:
            con.execute("INSERT INTO processed_requests(request_id, created_at) VALUES (?, ?)", (req_id, now_jst()))
            con.execute(
                "INSERT INTO messages(request_id, seat_id, sender_name, provider, body, status, created_at) VALUES (?, 'user', ?, ?, ?, 'OK', ?)",
                (req_id, owner_label, f"local·{mode_tag}{collab_mode}", msg_text, now_jst()),
            )

        seat_map = {s["seat_id"]: s for s in enabled_seats}
        enabled_ids = [s["seat_id"] for s in enabled_seats]
        min_ctx = self._build_minimal_disclosure_context()
        replies: list[dict[str, Any]] = []
        prior_relay: list[str] = []
        baton_trail: list[str] = []
        failed_seats: set[str] = set()

        def _parse_next_seat(reply_body: str, cur_sid: str) -> str | None:
            m = re.search(r"NEXT\s*:\s*(?:@?([a-z0-9_\-]+)|DONE)\b", reply_body, re.IGNORECASE)
            if not m:
                return None
            raw_t = (m.group(1) or "").lower()
            if not raw_t or raw_t == "done":
                return "DONE"
            if raw_t == cur_sid or raw_t not in seat_map or raw_t in failed_seats:
                return None
            return raw_t

        if collab_mode == "isolated":
            schedule = self._resolve_targets(msg_text, enabled_seats, targets)
            max_hops = len(schedule)
        else:
            explicit = self._resolve_targets(msg_text, enabled_seats, targets)
            first_seat = explicit[0] if len(explicit) == 1 else enabled_ids[0]
            schedule = [first_seat]
            max_hops = min(max(5, len(enabled_ids) + 2), 10)

        hop = 0
        idx = 0
        while idx < len(schedule) and hop < max_hops:
            sid = schedule[idx]
            idx += 1
            if sid in failed_seats:
                continue
            hop += 1
            baton_trail.append(sid)
            sinfo = seat_map[sid]
            seat_label = sinfo["name_en"] if use_en else sinfo["name"]
            seat_role = sinfo["role_en"] if use_en else sinfo["role"]
            prov = sinfo["provider"]
            custom_model = sinfo["custom_model"]
            prov_badge = sinfo["provider_label"] or (f"{prov}/{custom_model}" if custom_model else prov)

            # Dynamic roster for autonomous baton passing (excluding failed seats!)
            healthy_peers = [x for x in enabled_ids if x != sid and x not in failed_seats]
            peer_list_str = ", ".join(f"@{x} ({seat_map[x]['name']})" for x in healthy_peers)

            if collab_mode == "collaborate":
                if use_en:
                    handoff_instr = (
                        f"\nAvailable teammates: {peer_list_str or 'none'}. "
                        "End your response with ONE baton line: `NEXT: @<seat_id>` to pass to a teammate, or `NEXT: DONE` when the goal is complete."
                    )
                else:
                    handoff_instr = (
                        f"\n連携可能な仲間: {peer_list_str or 'なし'}。"
                        "回答の最終行に必ず1行だけバトン指定を書いてください：`NEXT: @<席ID>` または完了なら `NEXT: DONE`。"
                    )
            else:
                handoff_instr = ""

            if use_en:
                sys_prompt = (
                    f"You are {seat_label} (@{sid}) inside MAGI Business Core. Role: {seat_role}\n"
                    f"Minimum-Disclosure Context (no raw PII): {min_ctx}\n"
                    f"Mode: {collab_mode} (hop {hop}/{max_hops}). Honor active constraints & revision numbers. Never fabricate unverified facts. Reply concisely in English.{handoff_instr}"
                )
            else:
                sys_prompt = (
                    f"あなたは業務統合AI窓 MAGI の {seat_label}（@{sid}）です。役割: {seat_role}\n"
                    f"最小開示コンテキスト（生PIIなし）: {min_ctx}\n"
                    f"動作モード: {collab_mode}（バトン {hop}/{max_hops}手目）。制約条件とリビジョンを尊重し、未確認事項は推測せず日本語で簡潔に回答してください。{handoff_instr}"
                )

            if collab_mode == "collaborate" and prior_relay:
                joined = "\n\n".join(prior_relay)
                if use_en:
                    effective_prompt = (
                        f"[Owner Goal]\n{msg_text}\n\n"
                        f"[Collaborative Relay & Diagnostics So Far]\n{joined}\n\n"
                        f"You now hold the baton as {seat_label} (@{sid}). If a teammate errored above, briefly diagnose its likely cause/fix AND still advance or complete the owner's goal without blindly retrying the failed seat. End with `NEXT: ...` or `NEXT: DONE`."
                    )
                else:
                    effective_prompt = (
                        f"【オーナーのゴール】\n{msg_text}\n\n"
                        f"【これまでの自律バトン引き継ぎ・障害共有】\n{joined}\n\n"
                        f"いま {seat_label}（@{sid}）にバトンが渡りました。もし前任席がエラー停止していたら原因と対処のヒントを簡潔にフォローしつつ、オーナーのゴール自体も引き継いで前へ進めてください。最後に `NEXT: @...` または `NEXT: DONE` を書いてください。"
                    )
            else:
                effective_prompt = msg_text

            if prov == "mock":
                ctx_obj = json.loads(min_ctx)
                c_rules = ", ".join(f"{c['constraint_id']}(rev{c['revision']}):{c['rule']}" for c in ctx_obj["active_constraints"]) or "none"
                preview = msg_text[:40] + ("..." if len(msg_text) > 40 else "")
                mock_next = ""
                if collab_mode == "collaborate":
                    unvisited = [x for x in enabled_ids if x not in baton_trail and x not in failed_seats]
                    mock_next = f"\nNEXT: @{unvisited[0]}" if unvisited else "\nNEXT: DONE"
                failover_note = " [failover_diagnosis_active]" if failed_seats else ""
                relay_note = f" (received {len(prior_relay)} prior seat handoff(s){failover_note})" if (collab_mode == "collaborate" and prior_relay) else f" (mode={collab_mode})"
                if use_en:
                    reply_text = (
                        f"[Offline Mock / No Live AI{relay_note}] Received: \"{preview}\".\n"
                        f"Active minimal-disclosure constraints=[{c_rules}], Vault hidden={ctx_obj['vault_redacted_fields_count']}.{mock_next}"
                    )
                else:
                    reply_text = (
                        f"[Offline Mock / 実AI未接続{relay_note}] 入力「{preview}」を受領しました。\n"
                        f"※現在ダミー応答モード（最小開示制約=[{c_rules}]・Vault非開示={ctx_obj['vault_redacted_fields_count']}件）。{mock_next}"
                    )
                res = {"ok": True, "hold": False, "provider": "mock", "text": reply_text}
            else:
                res = call_provider_guarded(
                    provider=prov,
                    system_prompt=sys_prompt,
                    user_prompt=effective_prompt,
                    model_override=custom_model or None,
                    extra_canaries=vault_canaries,
                    timeout_sec=25.0,
                    lang="en" if use_en else "ja",
                )

            if res.get("ok"):
                body = str(res.get("text", ""))
                next_directive = _parse_next_seat(body, sid) if collab_mode == "collaborate" else None
                if collab_mode == "collaborate":
                    prior_relay.append(f"### {seat_label} (@{sid} / {prov_badge})\n{body[:1600]}")
                    if next_directive and next_directive != "DONE" and hop < max_hops:
                        schedule.append(next_directive)
                    elif next_directive is None and hop < len(enabled_ids):
                        unvisited = [x for x in enabled_ids if x not in baton_trail and x not in failed_seats]
                        if unvisited:
                            schedule.append(unvisited[0])
                with self._lock, self._connect() as con:
                    con.execute(
                        "INSERT INTO messages(request_id, seat_id, sender_name, provider, body, status, created_at) VALUES (?, ?, ?, ?, ?, 'OK', ?)",
                        (req_id, sid, seat_label, f"{prov_badge}·{mode_tag}", body, now_jst()),
                    )
                replies.append({"seat_id": sid, "provider": prov, "mode": collab_mode, "next": next_directive, "ok": True, "body": body})
            else:
                reason = str(res.get("reason_code", "PROVIDER_ERROR"))
                is_hold = bool(res.get("hold"))
                failed_seats.add(sid)
                if is_hold:
                    self._set_hold(reason, inc_leak=("CANARY" in reason))
                guide = str(res.get("guidance") or "")

                # Error-Resilient Collaboration: on non-HOLD provider error (401/429/404/5xx),
                # DO NOT retry the broken seat — pass baton to next healthy teammate to diagnose & cover!
                failover_target = None
                if collab_mode == "collaborate" and not is_hold and hop < max_hops:
                    unvisited_healthy = [x for x in enabled_ids if x not in baton_trail and x not in failed_seats]
                    fallback_healthy = [x for x in enabled_ids if x not in failed_seats and x != sid]
                    candidates = unvisited_healthy or fallback_healthy
                    if candidates:
                        failover_target = candidates[0]
                        schedule.append(failover_target)
                        prior_relay.append(
                            f"### [ERROR REPORT] {seat_label} (@{sid} / {prov_badge}) FAILED\n"
                            f"- reason_code: {reason} (not retried)\n"
                            f"- safe_hint: {guide or 'provider error'}\n"
                            f"Please diagnose why @{sid} failed AND cover the owner's task."
                        )

                if use_en:
                    err_note = f"Halted ({reason}): stopped without blind retry." + (f"\nHint: {guide}" if guide else "")
                    if failover_target:
                        err_note += f"\nNEXT: @{failover_target}"
                else:
                    err_note = f"応答停止（{reason}）：盲目再送せず停止しました。" + (f"\n💡 {guide}" if guide else "")
                    if failover_target:
                        err_note += f"\n🔄 協業フェイルオーバー：正常な仲間（@{failover_target}）へ原因調査と引き継ぎを託します。\nNEXT: @{failover_target}"

                with self._lock, self._connect() as con:
                    con.execute(
                        "INSERT INTO messages(request_id, seat_id, sender_name, provider, body, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (req_id, sid, seat_label, prov_badge, err_note, "HOLD" if is_hold else "ERR", now_jst()),
                    )
                replies.append({
                    "seat_id": sid,
                    "provider": prov,
                    "mode": collab_mode,
                    "ok": False,
                    "hold": is_hold,
                    "reason_code": reason,
                    "failover_to": failover_target,
                })
                if is_hold:
                    break

        return {
            "ok": True,
            "duplicate": False,
            "mode": collab_mode,
            "lang": "en" if use_en else "ja",
            "baton_trail": baton_trail,
            "failed_seats": sorted(failed_seats),
            "request_id": req_id,
            "replies": replies,
        }


def save_local_env_updates(updates: dict[str, str]) -> dict[str, Any]:
    """Safely update local .env for allowlisted provider keys ONLY (never echoes key values back)."""
    clean: dict[str, str] = {}
    for k, v in updates.items():
        if k in ALLOWED_ENV_KEYS and isinstance(v, str) and v.strip():
            clean[k] = v.strip().replace("\r", "").replace("\n", "")
    if not clean:
        return {"ok": False, "error": "NO_VALID_ENV_KEYS"}

    existing_lines = ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines() if ENV_FILE.exists() else []
    kv: dict[str, str] = {}
    for line in existing_lines:
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            ek, ev = s.split("=", 1)
            kv[ek.strip()] = ev.strip()
    kv.update(clean)
    out_lines = ["# Local MAGI Business Core .env (gitignored — never commit)"] + [f"{k}={v}" for k, v in sorted(kv.items())]
    ENV_FILE.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    for k, v in clean.items():
        os.environ[k] = v
    return {"ok": True, "updated_keys": sorted(clean.keys()), "providers": detect_configured_providers()}


def make_handler(store: MagiWorkspaceStore):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, obj: dict[str, Any]) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any] | None:
            ln = int(self.headers.get("Content-Length", "0"))
            try:
                return json.loads(self.rfile.read(ln).decode("utf-8"))
            except Exception:
                return None

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                raw = INDEX_HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if self.path == "/chaos":
                raw = CHAOS_HTML.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if self.path == "/api/health":
                self._send_json(200, {"ok": True, "app": "magi-business-core-v01"})
                return
            if self.path == "/api/providers":
                self._send_json(200, {"providers": detect_configured_providers()})
                return
            if self.path == "/api/state":
                self._send_json(200, store.get_state())
                return
            if self.path == "/api/export/md":
                raw = store.export_markdown().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/markdown; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="magi_session_export.md"')
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            self._send_json(404, {"error": "NOT_FOUND"})

        def do_POST(self) -> None:
            req = self._read_json()
            if req is None:
                self._send_json(400, {"error": "INVALID_JSON"})
                return
            if self.path == "/api/chat":
                res = store.handle_chat(
                    text=str(req.get("text", "")),
                    request_id=req.get("request_id"),
                    targets=req.get("targets"),
                    mode=str(req.get("mode", "collaborate")),
                    lang=str(req.get("lang", "ja")),
                )
                self._send_json(200 if res.get("ok") else (422 if res.get("hold") else 400), res)
                return
            if self.path == "/api/constraints":
                res = store.upsert_constraint(
                    cid=str(req.get("constraint_id", "C-01")).strip(),
                    rule=str(req.get("rule", "")).strip(),
                    scope=str(req.get("scope", "")).strip(),
                    trigger=str(req.get("revocation_trigger", "")).strip(),
                    revision=int(req.get("revision", 1)),
                )
                self._send_json(200 if res.get("ok") else 409, res)
                return
            if self.path == "/api/vault/protect":
                res = store.add_vault_secret(str(req.get("label", "保護機密")), str(req.get("secret_value", "")))
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/api/hold/clear":
                self._send_json(200, store.clear_hold())
                return
            if self.path == "/api/seats":
                res = store.set_seat_provider(
                    str(req.get("seat_id", "")),
                    provider=req.get("provider"),
                    custom_name=req.get("custom_name"),
                    custom_role=req.get("custom_role"),
                    custom_model=req.get("custom_model"),
                    provider_label=req.get("provider_label"),
                    enabled=req.get("enabled"),
                )
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/api/seats/add":
                res = store.add_seat(
                    seat_id=str(req.get("seat_id", "")),
                    name=str(req.get("name", "")),
                    role=str(req.get("role", "")),
                    provider=str(req.get("provider", "mock")),
                    provider_label=str(req.get("provider_label", "")),
                    custom_model=str(req.get("custom_model", "")),
                )
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/api/seats/delete":
                res = store.delete_seat(str(req.get("seat_id", "")))
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/api/providers/config":
                res = save_local_env_updates(req.get("env") or {})
                if res.get("ok") and req.get("auto_assign_mock_seats", True):
                    key_to_prov = get_primary_env_to_provider_map()
                    for uk in res.get("updated_keys", []):
                        prov = key_to_prov.get(uk)
                        if prov:
                            st_now = store.get_state()
                            for sid, sinfo in st_now["seats"].items():
                                if sinfo["provider"] == "mock":
                                    store.set_seat_provider(sid, provider=prov)
                            res["auto_assigned_provider"] = prov
                            break
                self._send_json(200 if res.get("ok") else 400, res)
                return
            if self.path == "/api/chat/clear":
                with store._lock, store._connect() as con:
                    con.execute("DELETE FROM messages")
                    con.execute("DELETE FROM processed_requests")
                self._send_json(200, {"ok": True})
                return
            if self.path == "/api/providers/test":
                res = test_provider_connection(str(req.get("provider", "mock")), lang=str(req.get("lang", "ja")))
                self._send_json(200 if res.get("ok") else 400, res)
                return
            self._send_json(404, {"error": "NOT_FOUND"})

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser(description="MAGI Business Core v0.1 Integrated AI Window")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    load_dotenv_file(ENV_FILE)
    store = MagiWorkspaceStore(Path(args.db))
    srv = http.server.ThreadingHTTPServer((args.host, args.port), make_handler(store))
    print(json.dumps({
        "event": "MAGI_BIZ_WINDOW_LISTENING",
        "url": f"http://{args.host}:{args.port}",
        "providers": {k: v["configured"] for k, v in detect_configured_providers().items()},
    }, ensure_ascii=False), flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
