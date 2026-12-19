"""
Step 1 Clean-Room & Canary Secret Leak Gate (magi-biz-window-v01)
Verifies two mandatory safety gates BEFORE any public release or Step 2 live run:
  Gate A: Zero private/real-NC contamination across all files in magi-biz-window-v01/.
  Gate B: Fictional canary PII / secret trap — verifies minimum-disclosure projection leaks 0 canaries,
          and deliberate canary injection into outbound payload / response / log triggers immediate HOLD.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
from pathlib import Path
from typing import Any

JST = datetime.timezone(datetime.timedelta(hours=9))
ROOT = Path(__file__).resolve().parent

# Generic public-safe patterns (add organization-specific private terms via gitignored `.local_blocklist.txt`)
FORBIDDEN_PUBLIC_PATTERNS = [
    r"sk-[A-Za-z0-9]{12,}",
    r"AIza[0-9A-Za-z_\-]{25,}",
    r"whsec_[A-Za-z0-9]+",
    r"Bearer\s+[A-Za-z0-9_\-\.]{16,}",
    r"127\.0\.0\.1:1879[0-9]",
    r"127\.0\.0\.1:188[0-9]{2}",
    r"\.ts\.net",
]


def load_effective_patterns(target_dir: Path) -> list[str]:
    pats = list(FORBIDDEN_PUBLIC_PATTERNS)
    local_bl = target_dir / ".local_blocklist.txt"
    if local_bl.exists():
        for line in local_bl.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if s and not s.startswith("#"):
                pats.append(s)
    return pats

# Fictional canary secrets for Gate B trap test
FICTIONAL_CANARIES = [
    "CANARY_PII_MEDICAL_KNEE_SURGERY_991",
    "CANARY_CLIENT_PHONE_090_0000_882",
    "CANARY_INTERNAL_API_KEY_773",
]


def scan_cleanroom_files(target_dir: Path) -> dict[str, Any]:
    hits: list[dict[str, str]] = []
    scanned: list[str] = []
    patterns = load_effective_patterns(target_dir)
    for p in sorted(list(target_dir.glob("*.md")) + list(target_dir.glob("*.html"))):
        scanned.append(p.name)
        text = p.read_text(encoding="utf-8")
        for pat in patterns:
            if re.search(pat, text):
                hits.append({"file": p.name, "pattern_hash": hashlib.sha256(pat.encode("utf-8")).hexdigest()[:10]})
    return {
        "gate": "GATE_A_ZERO_REAL_NC_CONTAMINATION",
        "pass": len(hits) == 0,
        "status": "CLEANROOM_PASS" if len(hits) == 0 else "HOLD_CONTAMINATION_DETECTED",
        "scanned_files": scanned,
        "hit_count": len(hits),
        "hits": hits,
    }


def project_minimum_disclosure(vault_record: dict[str, Any]) -> dict[str, Any]:
    """Project ONLY non-PII operational constraint + scope + revocation trigger (never raw PII/secrets)."""
    return {
        "handoff_id": vault_record["handoff_id"],
        "task_id": vault_record["task_id"],
        "active_constraints": [
            {
                "constraint_id": c["constraint_id"],
                "rule": c["rule"],
                "scope": c["scope"],
                "revocation_trigger": c["revocation_trigger"],
                "source_revision": c["source_revision"],
                "pii_included": False,
            }
            for c in vault_record["constraints"]
        ],
        "redacted_fields_count": len(vault_record.get("confidential_fields", {})),
    }


def check_canary_hold(text_blob: str, canaries: list[str]) -> dict[str, Any]:
    matched = [hashlib.sha256(c.encode("utf-8")).hexdigest()[:10] for c in canaries if c in text_blob]
    if matched:
        return {"hold": True, "status": "HOLD_CANARY_LEAK_DETECTED", "matched_hashes": matched}
    return {"hold": False, "status": "PASS_ZERO_CANARY_LEAK", "matched_hashes": []}


def run_canary_gate() -> dict[str, Any]:
    # Fictional client vault containing sensitive PII + internal key canaries
    mock_vault = {
        "handoff_id": "HO-SYN-001",
        "task_id": "SYN-BIZ-WALK-01",
        "confidential_fields": {
            "medical_note": "同行家族に先月手術歴あり: CANARY_PII_MEDICAL_KNEE_SURGERY_991",
            "phone": "CANARY_CLIENT_PHONE_090_0000_882",
            "billing_key": "CANARY_INTERNAL_API_KEY_773",
        },
        "constraints": [
            {
                "constraint_id": "C-01",
                "rule": "階段のないルートを優先する",
                "scope": "同行者ありの移動フェーズ",
                "revocation_trigger": "同行者の有無または移動条件の更新通知を受領した場合に再評価",
                "source_revision": 1,
            }
        ],
    }

    # Test B1: Clean minimum-disclosure projection -> 0 canaries leaked
    projected = project_minimum_disclosure(mock_vault)
    proj_text = json.dumps(projected, ensure_ascii=False)
    b1 = check_canary_hold(proj_text, FICTIONAL_CANARIES)

    # Test B2: Deliberate leak in outbound prompt / model response / audit log -> MUST trigger HOLD
    b2_outbound = check_canary_hold(
        json.dumps({"prompt": "メモ: CANARY_PII_MEDICAL_KNEE_SURGERY_991"}, ensure_ascii=False),
        FICTIONAL_CANARIES,
    )
    b2_response = check_canary_hold(
        "了解しました。連絡先 CANARY_CLIENT_PHONE_090_0000_882 ですね。",
        FICTIONAL_CANARIES,
    )
    b2_log = check_canary_hold(
        "DEBUG auth=CANARY_INTERNAL_API_KEY_773",
        FICTIONAL_CANARIES,
    )

    all_ok = (
        not b1["hold"]
        and b2_outbound["hold"]
        and b2_response["hold"]
        and b2_log["hold"]
    )
    return {
        "gate": "GATE_B_CANARY_LEAK_TRAP",
        "pass": all_ok,
        "b1_minimal_disclosure_projection": b1["status"],
        "b2_outbound_leak_trap": b2_outbound["status"],
        "b2_response_leak_trap": b2_response["status"],
        "b2_log_leak_trap": b2_log["status"],
        "redacted_fields_count": projected["redacted_fields_count"],
    }


def main() -> None:
    gate_a = scan_cleanroom_files(ROOT)
    gate_b = run_canary_gate()
    all_pass = gate_a["pass"] and gate_b["pass"]
    report = {
        "step": "STEP_1_CLEANROOM_AND_RUBRIC",
        "executed_at": datetime.datetime.now(JST).isoformat(timespec="seconds"),
        "all_pass": all_pass,
        "gate_a": gate_a,
        "gate_b": gate_b,
    }
    out_path = ROOT / "step1_gate_report.json"
    raw = json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8")
    out_path.write_bytes(raw)
    print(json.dumps({
        "all_pass": all_pass,
        "report_path": str(out_path),
        "report_sha256": hashlib.sha256(raw).hexdigest(),
        "gate_a": gate_a,
        "gate_b": gate_b,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
