"""
Offline Mock Tests for Multi-Provider Plug-and-Play Connector (providers.py)
Verifies:
  P1: Offline mock provider works with zero API keys
  P2: OpenAI, Gemini, Anthropic, Ollama request/response adapters work against local mock HTTP server
  P3: Pre-flight canary leak gate blocks BEFORE any HTTP call leaves the machine (network_called=False, HOLD)
  P4: Post-flight canary leak gate blocks tainted model response (HOLD)
  P5: Unknown transport timeout returns HOLD (no blind retry)
  P6: /api/providers detection never exposes raw API key strings
"""

from __future__ import annotations

import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from providers import PROVIDER_CATALOG, call_provider_guarded, detect_configured_providers

ROOT = Path(__file__).resolve().parent


class MockProviderServer:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.mode = "ok"


def make_mock_handler(st: MockProviderServer):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def do_POST(self) -> None:
            ln = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(ln).decode("utf-8"))
            st.calls.append({"path": self.path, "has_auth": bool(self.headers.get("Authorization") or self.headers.get("x-api-key") or self.headers.get("x-goog-api-key"))})

            if st.mode == "timeout":
                time.sleep(0.35)
                try:
                    self.send_response(200)
                    self.end_headers()
                except Exception:
                    pass
                return

            reply_text = "CANARY_LEAK_IN_REPLY_999" if st.mode == "tainted_reply" else "SAFE_BUSINESS_HANDOFF_OK"
            if "/chat/completions" in self.path:
                resp = {"choices": [{"message": {"content": reply_text}}]}
            elif ":generateContent" in self.path:
                resp = {"candidates": [{"content": {"parts": [{"text": reply_text}]}}]}
            elif "/messages" in self.path:
                resp = {"content": [{"type": "text", "text": reply_text}]}
            else:
                resp = {"message": {"content": reply_text}}
            raw = json.dumps(resp).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    return Handler


def main() -> None:
    st = MockProviderServer()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_mock_handler(st))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{port}"

    saved_env = dict(os.environ)
    results: dict[str, Any] = {}
    try:
        # P1: Mock works with zero keys
        r1 = call_provider_guarded(provider="mock", system_prompt="sys", user_prompt="hello")
        results["P1_MOCK_ZERO_KEY"] = {"pass": r1["ok"] and not r1["network_called"]}

        # Configure mock endpoints for ALL 15 HTTP providers + 3 official CLI stubs (fake test tokens only!)
        stub_dir_ctx = tempfile.TemporaryDirectory(prefix="magi_cli_stub_")
        stub_dir = Path(stub_dir_ctx.name)
        stub_py = stub_dir / "fake_cli.py"
        stub_py.write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "prompt = sys.stdin.read()\n"
            "if 'TAINT_ME' in prompt:\n"
            "    out = 'CANARY_CLI_POSTFLIGHT_777'\n"
            "else:\n"
            "    out = 'SAFE_CLI_SUBSCRIPTION_OK'\n"
            "if '-o' in args:\n"
            "    idx = args.index('-o')\n"
            "    if idx + 1 < len(args) and args[idx + 1] not in ('text', 'json', 'stream-json'):\n"
            "        Path(args[idx + 1]).write_text(out, encoding='utf-8')\n"
            "print(out)\n",
            encoding="utf-8",
        )
        if os.name == "nt":
            stub_bin = stub_dir / "fake_cli.cmd"
            stub_bin.write_text(f'@echo off\r\n"{sys.executable}" -B "{stub_py}" %*\r\n', encoding="utf-8")
        else:
            stub_bin = stub_dir / "fake_cli.sh"
            stub_bin.write_text(f'#!/bin/sh\nexec "{sys.executable}" -B "{stub_py}" "$@"\n', encoding="utf-8")
            stub_bin.chmod(0o755)

        for spec in PROVIDER_CATALOG:
            if spec["id"] == "mock":
                continue
            if spec["wire"] == "cli":
                os.environ[spec["url_env"]] = str(stub_bin)
                continue
            if spec["key_env"]:
                os.environ[spec["key_env"]] = f"test-{spec['id']}-placeholder"
            if spec["url_env"]:
                os.environ[spec["url_env"]] = base

        # P6: detect_configured_providers never leaks raw key strings
        det_json = json.dumps(detect_configured_providers())
        results["P6_PROVIDER_STATUS_NO_KEY_LEAK"] = {
            "pass": (
                all(v["configured"] for v in detect_configured_providers().values())
                and all(f"test-{spec['id']}-placeholder" not in det_json for spec in PROVIDER_CATALOG if spec["id"] != "mock")
            )
        }

        # P2: ALL 15 HTTP provider wire adapters succeed against local mock HTTP server
        p2_ok = True
        http_ids = [spec["id"] for spec in PROVIDER_CATALOG if spec["wire"] not in ("mock", "cli")]
        for prov in http_ids:
            r = call_provider_guarded(provider=prov, system_prompt="sys", user_prompt="route check")
            p2_ok = p2_ok and r["ok"] and r["text"] == "SAFE_BUSINESS_HANDOFF_OK"
        results["P2_ALL_15_HTTP_PROVIDERS_CONNECT"] = {"pass": p2_ok, "provider_count": len(http_ids), "mock_http_calls": len(st.calls)}

        # P7: ALL 3 official CLI adapters (claude_cli, codex_cli, gemini_cli) work + enforce pre/post canary HOLD
        cli_ids = [spec["id"] for spec in PROVIDER_CATALOG if spec["wire"] == "cli"]
        cli_ok = True
        for prov in cli_ids:
            rc = call_provider_guarded(provider=prov, system_prompt="sys", user_prompt="hello cli")
            cli_ok = cli_ok and rc["ok"] and rc["text"] == "SAFE_CLI_SUBSCRIPTION_OK"
        cli_pre = call_provider_guarded(provider="claude_cli", system_prompt="sys", user_prompt="secret CANARY_CLI_PRE_111")
        cli_post = call_provider_guarded(provider="codex_cli", system_prompt="sys", user_prompt="please TAINT_ME")
        results["P7_ALL_3_OFFICIAL_CLI_ADAPTERS_AND_GUARDS"] = {
            "pass": (
                cli_ok
                and (not cli_pre["ok"]) and cli_pre["hold"] and (not cli_pre["network_called"])
                and (not cli_post["ok"]) and cli_post["hold"] and cli_post["reason_code"] == "HOLD_CANARY_LEAK_DETECTED_POSTFLIGHT"
            ),
            "cli_count": len(cli_ids),
        }

        # P3: Pre-flight canary blocks BEFORE any HTTP request
        calls_before = len(st.calls)
        r3 = call_provider_guarded(provider="openai", system_prompt="sys", user_prompt="memo CANARY_SECRET_PREFLIGHT_123")
        results["P3_PREFLIGHT_CANARY_HOLD"] = {
            "pass": (not r3["ok"]) and r3["hold"] and (not r3["network_called"]) and len(st.calls) == calls_before,
            "reason": r3["reason_code"],
        }

        # P4: Post-flight canary blocks tainted reply
        st.mode = "tainted_reply"
        r4 = call_provider_guarded(provider="gemini", system_prompt="sys", user_prompt="safe prompt")
        results["P4_POSTFLIGHT_CANARY_HOLD"] = {
            "pass": (not r4["ok"]) and r4["hold"] and r4["reason_code"] == "HOLD_CANARY_LEAK_DETECTED_POSTFLIGHT",
            "reason": r4["reason_code"],
        }

        # P5: Timeout returns HOLD (zero blind retry)
        st.mode = "timeout"
        calls_before_t = len(st.calls)
        r5 = call_provider_guarded(provider="anthropic", system_prompt="sys", user_prompt="safe prompt", timeout_sec=0.12)
        results["P5_TIMEOUT_HOLD_NO_RETRY"] = {
            "pass": (not r5["ok"]) and r5["hold"] and r5["reason_code"] == "UNKNOWN_TRANSPORT_ERROR_HOLD" and (len(st.calls) - calls_before_t) == 1,
            "reason": r5["reason_code"],
        }
    finally:
        srv.shutdown()
        srv.server_close()
        stub_dir_ctx.cleanup()
        os.environ.clear()
        os.environ.update(saved_env)

    all_pass = all(v["pass"] for v in results.values())
    print(json.dumps({"all_pass": all_pass, "passed": sum(1 for v in results.values() if v["pass"]), "total": len(results), "cases": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
