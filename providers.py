"""
MAGI Business Core v0.1 — Zero-Dependency Multi-Provider Connector (Plug-and-Play)
Supports 16 official BYOK / Local / Mock providers with ZERO Cookie scraping & ZERO pip installs:
  Native APIs:
    - gemini      (Google Gemini API)
    - anthropic   (Anthropic Claude Messages API)
    - ollama      (Local Ollama native /api/chat)
  Official OpenAI-Compatible APIs (/chat/completions):
    - openai      (OpenAI ChatGPT)
    - xai         (xAI Grok)
    - deepseek    (DeepSeek)
    - mistral     (Mistral AI)
    - groq        (Groq fast inference)
    - perplexity  (Perplexity Sonar)
    - openrouter  (OpenRouter 100+ models)
    - qwen        (Alibaba Qwen / DashScope)
    - moonshot    (Moonshot Kimi)
    - cohere      (Cohere OpenAI-compat)
    - lmstudio    (Local LM Studio)
    - custom      (Any Custom OpenAI-compatible endpoint: vLLM / LiteLLM / Corporate LLM)
  Offline:
    - mock        (Zero API key instant offline verification)

Safety Guarantee:
  Every outbound prompt and inbound response passes through the Fail-Closed Canary/Secret Gate.
  If a canary or forbidden pattern is detected BEFORE sending, zero bytes leave the machine (HOLD).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_REDACTION_PATTERNS = [
    r"sk-[A-Za-z0-9]{16,}",
    r"AIza[0-9A-Za-z_\-]{25,}",
    r"Bearer\s+[A-Za-z0-9_\-\.]{16,}",
    r"CANARY_[A-Z0-9_]+",
]

# Single Source of Truth for all 16 supported providers
PROVIDER_CATALOG: list[dict[str, Any]] = [
    {
        "id": "gemini",
        "label": "Google Gemini",
        "wire": "gemini",
        "key_env": "GEMINI_API_KEY",
        "model_env": "GEMINI_MODEL",
        "url_env": "GEMINI_BASE_URL",
        "default_model": "gemini-3.5-flash-lite",
        "default_url": "https://generativelanguage.googleapis.com/v1beta",
        "requires_key": True,
        "docs_url": "https://aistudio.google.com/apikey",
    },
    {
        "id": "openai",
        "label": "OpenAI (ChatGPT)",
        "wire": "openai_compat",
        "key_env": "OPENAI_API_KEY",
        "model_env": "OPENAI_MODEL",
        "url_env": "OPENAI_BASE_URL",
        "default_model": "gpt-4o-mini",
        "default_url": "https://api.openai.com/v1",
        "requires_key": True,
        "docs_url": "https://platform.openai.com/api-keys",
    },
    {
        "id": "anthropic",
        "label": "Anthropic Claude",
        "wire": "anthropic",
        "key_env": "ANTHROPIC_API_KEY",
        "model_env": "ANTHROPIC_MODEL",
        "url_env": "ANTHROPIC_BASE_URL",
        "default_model": "claude-sonnet-4-20250514",
        "default_url": "https://api.anthropic.com/v1",
        "requires_key": True,
        "docs_url": "https://console.anthropic.com/settings/keys",
    },
    {
        "id": "xai",
        "label": "xAI Grok",
        "wire": "openai_compat",
        "key_env": "XAI_API_KEY",
        "model_env": "XAI_MODEL",
        "url_env": "XAI_BASE_URL",
        "default_model": "grok-3-mini",
        "default_url": "https://api.x.ai/v1",
        "requires_key": True,
        "docs_url": "https://console.x.ai/",
    },
    {
        "id": "deepseek",
        "label": "DeepSeek",
        "wire": "openai_compat",
        "key_env": "DEEPSEEK_API_KEY",
        "model_env": "DEEPSEEK_MODEL",
        "url_env": "DEEPSEEK_BASE_URL",
        "default_model": "deepseek-chat",
        "default_url": "https://api.deepseek.com/v1",
        "requires_key": True,
        "docs_url": "https://platform.deepseek.com/api_keys",
    },
    {
        "id": "mistral",
        "label": "Mistral AI",
        "wire": "openai_compat",
        "key_env": "MISTRAL_API_KEY",
        "model_env": "MISTRAL_MODEL",
        "url_env": "MISTRAL_BASE_URL",
        "default_model": "mistral-small-latest",
        "default_url": "https://api.mistral.ai/v1",
        "requires_key": True,
        "docs_url": "https://console.mistral.ai/api-keys/",
    },
    {
        "id": "groq",
        "label": "Groq (超高速推論)",
        "label_en": "Groq (Fast Inference)",
        "wire": "openai_compat",
        "key_env": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
        "url_env": "GROQ_BASE_URL",
        "default_model": "llama-3.3-70b-versatile",
        "default_url": "https://api.groq.com/openai/v1",
        "requires_key": True,
        "docs_url": "https://console.groq.com/keys",
    },
    {
        "id": "perplexity",
        "label": "Perplexity (検索特化)",
        "label_en": "Perplexity (Search AI)",
        "wire": "openai_compat",
        "key_env": "PERPLEXITY_API_KEY",
        "model_env": "PERPLEXITY_MODEL",
        "url_env": "PERPLEXITY_BASE_URL",
        "default_model": "sonar",
        "default_url": "https://api.perplexity.ai",
        "requires_key": True,
        "docs_url": "https://www.perplexity.ai/settings/api",
    },
    {
        "id": "openrouter",
        "label": "OpenRouter (100+モデル)",
        "label_en": "OpenRouter (100+ Models)",
        "wire": "openai_compat",
        "key_env": "OPENROUTER_API_KEY",
        "model_env": "OPENROUTER_MODEL",
        "url_env": "OPENROUTER_BASE_URL",
        "default_model": "openai/gpt-4o-mini",
        "default_url": "https://openrouter.ai/api/v1",
        "requires_key": True,
        "docs_url": "https://openrouter.ai/keys",
    },
    {
        "id": "qwen",
        "label": "Alibaba Qwen (DashScope)",
        "wire": "openai_compat",
        "key_env": "QWEN_API_KEY",
        "model_env": "QWEN_MODEL",
        "url_env": "QWEN_BASE_URL",
        "default_model": "qwen-plus",
        "default_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
        "requires_key": True,
        "docs_url": "https://dashscope.console.aliyun.com/",
    },
    {
        "id": "moonshot",
        "label": "Moonshot Kimi",
        "wire": "openai_compat",
        "key_env": "MOONSHOT_API_KEY",
        "model_env": "MOONSHOT_MODEL",
        "url_env": "MOONSHOT_BASE_URL",
        "default_model": "kimi-k2-turbo-preview",
        "default_url": "https://api.moonshot.ai/v1",
        "requires_key": True,
        "docs_url": "https://platform.moonshot.ai/",
    },
    {
        "id": "cohere",
        "label": "Cohere",
        "wire": "openai_compat",
        "key_env": "COHERE_API_KEY",
        "model_env": "COHERE_MODEL",
        "url_env": "COHERE_BASE_URL",
        "default_model": "command-a-03-2025",
        "default_url": "https://api.cohere.ai/compatibility/v1",
        "requires_key": True,
        "docs_url": "https://dashboard.cohere.com/api-keys",
    },
    {
        "id": "ollama",
        "label": "Ollama (ローカル無料)",
        "label_en": "Ollama (Local Free)",
        "wire": "ollama",
        "key_env": "",
        "model_env": "OLLAMA_MODEL",
        "url_env": "OLLAMA_BASE_URL",
        "default_model": "qwen2.5:7b",
        "default_url": "http://127.0.0.1:11434",
        "requires_key": False,
        "docs_url": "https://ollama.com/download",
    },
    {
        "id": "lmstudio",
        "label": "LM Studio (ローカル無料)",
        "label_en": "LM Studio (Local Free)",
        "wire": "openai_compat",
        "key_env": "LMSTUDIO_API_KEY",
        "model_env": "LMSTUDIO_MODEL",
        "url_env": "LMSTUDIO_BASE_URL",
        "default_model": "local-model",
        "default_url": "http://127.0.0.1:1234/v1",
        "requires_key": False,
        "docs_url": "https://lmstudio.ai/",
    },
    {
        "id": "custom",
        "label": "Custom OpenAI互換 (vLLM/社内LLM)",
        "label_en": "Custom OpenAI-Compat (vLLM / Internal)",
        "wire": "openai_compat",
        "key_env": "CUSTOM_API_KEY",
        "model_env": "CUSTOM_MODEL",
        "url_env": "CUSTOM_BASE_URL",
        "default_model": "custom-model",
        "default_url": "",
        "requires_key": False,
        "docs_url": "",
    },
    {
        "id": "mock",
        "label": "Offline Mock (テスト用)",
        "label_en": "Offline Mock (Zero-Key Test)",
        "wire": "mock",
        "key_env": "",
        "model_env": "",
        "url_env": "",
        "default_model": "magi-offline-mock-v01",
        "default_url": "",
        "requires_key": False,
        "docs_url": "",
    },
    {
        "id": "claude_cli",
        "label": "Claude Code CLI (サブスク対応・RO)",
        "label_en": "Claude Code CLI (Subscription · Read-Only)",
        "wire": "cli",
        "cli_cmd": "claude",
        "key_env": "",
        "model_env": "CLAUDE_CLI_MODEL",
        "url_env": "CLAUDE_CLI_BIN",
        "default_model": "",
        "default_url": "claude",
        "requires_key": False,
        "docs_url": "https://docs.anthropic.com/en/docs/claude-code",
    },
    {
        "id": "codex_cli",
        "label": "OpenAI Codex CLI (サブスク対応・RO)",
        "label_en": "OpenAI Codex CLI (Subscription · Read-Only)",
        "wire": "cli",
        "cli_cmd": "codex",
        "key_env": "",
        "model_env": "CODEX_CLI_MODEL",
        "url_env": "CODEX_CLI_BIN",
        "default_model": "",
        "default_url": "codex",
        "requires_key": False,
        "docs_url": "https://github.com/openai/codex",
    },
    {
        "id": "gemini_cli",
        "label": "Google Gemini CLI (サブスク/無料枠・RO)",
        "label_en": "Google Gemini CLI (Subscription/Free · Read-Only)",
        "wire": "cli",
        "cli_cmd": "gemini",
        "key_env": "",
        "model_env": "GEMINI_CLI_MODEL",
        "url_env": "GEMINI_CLI_BIN",
        "default_model": "",
        "default_url": "gemini",
        "requires_key": False,
        "docs_url": "https://github.com/google-gemini/gemini-cli",
    },
]

PROVIDER_BY_ID: dict[str, dict[str, Any]] = {p["id"]: p for p in PROVIDER_CATALOG}
VALID_PROVIDERS: frozenset[str] = frozenset(PROVIDER_BY_ID.keys())


def get_provider_catalog() -> list[dict[str, Any]]:
    return [dict(p) for p in PROVIDER_CATALOG]


def get_allowed_env_keys() -> frozenset[str]:
    keys: set[str] = set()
    for p in PROVIDER_CATALOG:
        for k in (p.get("key_env"), p.get("model_env"), p.get("url_env")):
            if k:
                keys.add(str(k))
    return frozenset(keys)


def get_primary_env_to_provider_map() -> dict[str, str]:
    out: dict[str, str] = {}
    for p in PROVIDER_CATALOG:
        if p["id"] == "mock":
            continue
        if p["requires_key"] and p["key_env"]:
            out[p["key_env"]] = p["id"]
        elif p["url_env"]:
            out[p["url_env"]] = p["id"]
    return out


def load_dotenv_file(env_path: Path) -> dict[str, str]:
    """Read KEY=VALUE pairs from a local .env file without mutating global secrets or printing values."""
    loaded: dict[str, str] = {}
    if not env_path.exists():
        return loaded
    for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v
            loaded[k] = "SET"
    return loaded


def scan_for_canaries(text: str, extra_canaries: list[str] | None = None) -> list[str]:
    hits: list[str] = []
    for pat in DEFAULT_REDACTION_PATTERNS:
        if re.search(pat, text):
            hits.append(hashlib.sha256(pat.encode("utf-8")).hexdigest()[:10])
    for c in extra_canaries or []:
        if c and c in text:
            hits.append(hashlib.sha256(c.encode("utf-8")).hexdigest()[:10])
    return hits


def _resolve_cli_binary(spec: dict[str, Any]) -> str | None:
    """Resolve an official local CLI binary via *_CLI_BIN env override or system PATH (no shell)."""
    override = os.environ.get(spec.get("url_env") or "", "").strip()
    if override:
        if Path(override).is_file():
            return override
        return shutil.which(override)
    default_cmd = str(spec.get("cli_cmd") or "").strip()
    return shutil.which(default_cmd) if default_cmd else None


def detect_configured_providers() -> dict[str, dict[str, Any]]:
    """Return provider readiness without ever exposing API keys, separating config vs live verification."""
    out: dict[str, dict[str, Any]] = {}
    for p in PROVIDER_CATALOG:
        pid = p["id"]
        if pid == "mock":
            out["mock"] = {
                "configured": True,
                "live_verified": False,
                "verification_status": "mock_verified_only",
                "model": p["default_model"],
                "mode": "offline",
                "label": p["label"],
            }
            continue
        if p["wire"] == "cli":
            resolved = _resolve_cli_binary(p)
            out[pid] = {
                "configured": bool(resolved),
                "live_verified": False,
                "verification_status": "cli_detected_unverified" if resolved else "cli_not_installed",
                "model": os.environ.get(p["model_env"], p["default_model"]) if p["model_env"] else "",
                "base_url": p["cli_cmd"],
                "mode": "official_cli_readonly",
                "label": p["label"],
            }
            continue
        if p["requires_key"]:
            configured = bool(os.environ.get(p["key_env"], "").strip())
        else:
            configured = bool(os.environ.get(p["url_env"], "").strip())
        out[pid] = {
            "configured": configured,
            "live_verified": False,
            "verification_status": "unverified_live_api",
            "model": os.environ.get(p["model_env"], p["default_model"]) if p["model_env"] else p["default_model"],
            "base_url": os.environ.get(p["url_env"], p["default_url"]) if p["url_env"] else p["default_url"],
            "label": p["label"],
        }
    return out


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout_sec: float = 20.0) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
            return int(resp.status), body
    except urllib.error.HTTPError as he:
        # Classify safe non-secret hint (credit/quota/model) without storing raw provider message
        raw_err = ""
        try:
            raw_err = he.read(2048).decode("utf-8", errors="replace").lower()
        except Exception:
            pass
        hint = (
            "CREDIT_OR_QUOTA"
            if ("credit" in raw_err or "quota" in raw_err or "billing" in raw_err or "insufficient" in raw_err)
            else ("MODEL_UNAVAILABLE" if ("model" in raw_err and ("not found" in raw_err or "no longer available" in raw_err or "does not exist" in raw_err)) else "")
        )
        return int(he.code), {"error": f"HTTP_{he.code}", "safe_hint": hint}


def call_provider_guarded(
    *,
    provider: str,
    system_prompt: str,
    user_prompt: str,
    model_override: str | None = None,
    extra_canaries: list[str] | None = None,
    timeout_sec: float = 20.0,
    lang: str = "ja",
) -> dict[str, Any]:
    """
    Unified plug-and-play provider call with pre-flight and post-flight Fail-Closed Canary Gate.
    Never logs or returns API keys. Unknown transport failure returns HOLD (zero blind retry).
    """
    pre_hits = scan_for_canaries(system_prompt + "\n" + user_prompt, extra_canaries)
    if pre_hits:
        return {
            "ok": False,
            "hold": True,
            "reason_code": "HOLD_CANARY_LEAK_DETECTED_PREFLIGHT",
            "matched_hashes": pre_hits,
            "network_called": False,
        }

    p = provider.strip().lower()
    spec = PROVIDER_BY_ID.get(p)
    if spec is None:
        return {"ok": False, "hold": False, "reason_code": "UNKNOWN_PROVIDER", "network_called": False}

    if spec["wire"] == "mock":
        reply = f"[mock-ok] Minimal-disclosure request processed cleanly (chars={len(user_prompt)})."
        return {"ok": True, "hold": False, "provider": "mock", "http_status": 200, "text": reply, "network_called": False}

    try:
        wire = spec["wire"]
        model = (model_override or "").strip() or (os.environ.get(spec["model_env"], "").strip() if spec["model_env"] else "") or spec["default_model"]

        if wire == "openai_compat":
            key = os.environ.get(spec["key_env"], "").strip() if spec["key_env"] else ""
            base = (os.environ.get(spec["url_env"], "").strip() if spec["url_env"] else "") or spec["default_url"]
            base = base.rstrip("/")
            if spec["requires_key"] and not key:
                return {
                    "ok": False,
                    "hold": False,
                    "reason_code": "PROVIDER_NOT_CONFIGURED",
                    "guidance": diagnose_connection_failure("PROVIDER_NOT_CONFIGURED", p, lang=lang),
                    "network_called": False,
                }
            if not base:
                return {
                    "ok": False,
                    "hold": False,
                    "reason_code": "PROVIDER_NOT_CONFIGURED",
                    "guidance": diagnose_connection_failure("PROVIDER_NOT_CONFIGURED", p, lang=lang),
                    "network_called": False,
                }
            headers: dict[str, str] = {}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            if p == "openrouter":
                headers["X-Title"] = "MAGI Business Core"
            status, body = _http_post_json(
                f"{base}/chat/completions",
                {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                headers,
                timeout_sec=timeout_sec,
            )
            text = ""
            if 200 <= status < 300:
                text = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content", ""))

        elif wire == "gemini":
            key = os.environ.get("GEMINI_API_KEY", "").strip()
            if not key:
                return {
                    "ok": False,
                    "hold": False,
                    "reason_code": "PROVIDER_NOT_CONFIGURED",
                    "guidance": diagnose_connection_failure("PROVIDER_NOT_CONFIGURED", p, lang=lang),
                    "network_called": False,
                }
            base = os.environ.get("GEMINI_BASE_URL", spec["default_url"]).rstrip("/")
            status, body = _http_post_json(
                f"{base}/models/{model}:generateContent",
                {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                },
                {"x-goog-api-key": key},
                timeout_sec=timeout_sec,
            )
            text = ""
            if 200 <= status < 300:
                parts = (((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                text = "".join(str(x.get("text", "")) for x in parts)

        elif wire == "anthropic":
            key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
            if not key:
                return {
                    "ok": False,
                    "hold": False,
                    "reason_code": "PROVIDER_NOT_CONFIGURED",
                    "guidance": diagnose_connection_failure("PROVIDER_NOT_CONFIGURED", p, lang=lang),
                    "network_called": False,
                }
            base = os.environ.get("ANTHROPIC_BASE_URL", spec["default_url"]).rstrip("/")
            status, body = _http_post_json(
                f"{base}/messages",
                {
                    "model": model,
                    "max_tokens": 1024,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
                {"x-api-key": key, "anthropic-version": "2023-06-01"},
                timeout_sec=timeout_sec,
            )
            text = ""
            if 200 <= status < 300:
                text = "".join(str(x.get("text", "")) for x in (body.get("content") or []) if x.get("type") == "text")

        elif wire == "ollama":
            base = os.environ.get("OLLAMA_BASE_URL", spec["default_url"]).rstrip("/")
            status, body = _http_post_json(
                f"{base}/api/chat",
                {
                    "model": model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                {},
                timeout_sec=timeout_sec,
            )
            text = str((body.get("message") or {}).get("content", "")) if 200 <= status < 300 else ""

        elif wire == "cli":
            bin_path = _resolve_cli_binary(spec)
            if not bin_path:
                return {
                    "ok": False,
                    "hold": False,
                    "reason_code": "CLI_NOT_FOUND",
                    "guidance": diagnose_connection_failure("CLI_NOT_FOUND", p, lang=lang),
                    "network_called": False,
                }
            combined_prompt = f"[System Instructions]\n{system_prompt}\n\n[User Request]\n{user_prompt}\n"
            cli_timeout = timeout_sec if timeout_sec < 5.0 else max(timeout_sec, 60.0)
            # Strip BYOK API keys so official CLIs use their own subscription login (never collide with .env API keys)
            cli_env = {
                k: v for k, v in os.environ.items()
                if k not in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY")
            }
            with tempfile.TemporaryDirectory(prefix="magi_cli_ro_", ignore_cleanup_errors=True) as iso_dir:
                out_file = Path(iso_dir) / "codex_last.txt"
                if p == "claude_cli":
                    cmd = [bin_path, "-p", "--output-format", "text", "--tools", "", "--no-session-persistence"]
                    if model:
                        cmd += ["--model", model]
                elif p == "codex_cli":
                    cmd = [bin_path, "exec", "-s", "read-only", "--skip-git-repo-check", "--ephemeral", "-o", str(out_file)]
                    if model:
                        cmd += ["-m", model]
                    cmd.append("-")
                elif p == "gemini_cli":
                    cmd = [bin_path, "-p", "", "--approval-mode", "plan", "-o", "text"]
                    if model:
                        cmd += ["-m", model]
                else:
                    return {"ok": False, "hold": False, "reason_code": "UNKNOWN_PROVIDER", "network_called": False}

                try:
                    proc = subprocess.run(
                        cmd,
                        input=combined_prompt,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        cwd=iso_dir,
                        env=cli_env,
                        shell=False,
                        timeout=cli_timeout,
                    )
                except subprocess.TimeoutExpired:
                    return {
                        "ok": False,
                        "hold": True,
                        "reason_code": "UNKNOWN_TRANSPORT_ERROR_HOLD",
                        "guidance": diagnose_connection_failure("UNKNOWN_TRANSPORT_ERROR_HOLD", p, lang=lang),
                        "network_called": True,
                    }

                if proc.returncode != 0:
                    err_low = (proc.stderr or proc.stdout or "").lower()
                    if any(k in err_low for k in ("model_not_found", "model_not_in_accessible_catalog", "not supported when using")):
                        rc = "CLI_MODEL_UNAVAILABLE"
                    elif any(k in err_low for k in ("not logged in", "please run /login", "ineligibletiererror", "error authenticating", "unauthorized", "sign in")):
                        rc = "CLI_AUTH_REQUIRED"
                    else:
                        rc = "CLI_EXEC_ERROR"
                    return {
                        "ok": False,
                        "hold": False,
                        "provider": p,
                        "reason_code": rc,
                        "guidance": diagnose_connection_failure(rc, p, lang=lang),
                        "network_called": True,
                    }

                if p == "codex_cli" and out_file.exists():
                    text = out_file.read_text(encoding="utf-8", errors="replace").strip()
                else:
                    text = (proc.stdout or "").strip()
                if not text:
                    return {
                        "ok": False,
                        "hold": False,
                        "provider": p,
                        "reason_code": "CLI_EMPTY_OUTPUT",
                        "guidance": diagnose_connection_failure("CLI_EXEC_ERROR", p, lang=lang),
                        "network_called": True,
                    }
                status, body = 200, {}
        else:
            return {"ok": False, "hold": False, "reason_code": "UNKNOWN_PROVIDER", "network_called": False}

    except BaseException:
        return {"ok": False, "hold": True, "reason_code": "UNKNOWN_TRANSPORT_ERROR_HOLD", "network_called": True}

    if not (200 <= status < 300):
        hint = str(body.get("safe_hint", ""))
        rc = f"HTTP_NON_2XX_{status}_{hint}" if hint else f"HTTP_NON_2XX_{status}"
        return {
            "ok": False,
            "hold": False,
            "provider": p,
            "http_status": status,
            "reason_code": rc,
            "guidance": diagnose_connection_failure(rc, p, lang=lang),
            "network_called": True,
        }

    post_hits = scan_for_canaries(text, extra_canaries)
    if post_hits:
        return {
            "ok": False,
            "hold": True,
            "provider": p,
            "http_status": status,
            "reason_code": "HOLD_CANARY_LEAK_DETECTED_POSTFLIGHT",
            "matched_hashes": post_hits,
            "network_called": True,
        }
    return {"ok": True, "hold": False, "provider": p, "http_status": status, "text": text, "network_called": True}


def diagnose_connection_failure(reason_code: str, provider: str, lang: str = "ja") -> str:
    """Map safe enum reason_code to human-friendly JP/EN troubleshooting guidance (no raw error strings)."""
    spec = PROVIDER_BY_ID.get(provider, {})
    is_en = str(lang).lower().startswith("en")
    label = (spec.get("label_en") or spec.get("label")) if is_en else spec.get("label", provider.upper())
    env_hint = spec.get("key_env") or spec.get("url_env") or f"{provider.upper()}_API_KEY"
    if is_en:
        if reason_code == "CLI_NOT_FOUND":
            return f"{label} binary (`{spec.get('cli_cmd', provider)}`) was not found on PATH. Install the official CLI or set {env_hint}."
        if reason_code == "CLI_MODEL_UNAVAILABLE":
            return f"{label} rejected the default/configured model for your subscription tier. Set an accessible Model ID in the seat box (or CLI config)."
        if reason_code == "CLI_AUTH_REQUIRED":
            return f"{label} is not signed in (or client version outdated). Run `{spec.get('cli_cmd', provider)}` in terminal to sign in / update."
        if reason_code in ("CLI_EXEC_ERROR", "CLI_EMPTY_OUTPUT"):
            return f"{label} exited with an error or empty output. Verify the official CLI works in terminal (no blind retry performed)."
        if reason_code == "PROVIDER_NOT_CONFIGURED":
            return f"{label} ({env_hint}) is not configured in local .env. Register it in the Connections tab."
        if reason_code in ("HTTP_NON_2XX_401", "HTTP_NON_2XX_403"):
            return f"{label} auth error (401/403): verify API key validity, org scope, or billing permissions."
        if "CREDIT_OR_QUOTA" in reason_code or reason_code == "HTTP_NON_2XX_429":
            return f"{label} API credit exhausted or rate-limited (developer API billing is separate from consumer chat plans)."
        if "MODEL_UNAVAILABLE" in reason_code or reason_code == "HTTP_NON_2XX_404":
            return f"{label} model or endpoint not found (404): verify the seat Model ID or *_BASE_URL."
        if reason_code == "UNKNOWN_TRANSPORT_ERROR_HOLD":
            if provider in ("ollama", "lmstudio"):
                return f"Unreachable/timeout (HOLD): confirm local {label} is running and check {env_hint}."
            return f"{label} network timeout/unreachable (HOLD): inspect connectivity/BASE_URL without blind retries."
        if "CANARY" in reason_code:
            return "Fail-closed safety stop (HOLD): canary/secret pattern detected in outbound or inbound text."
        return "Check provider settings and network connectivity (classified via safe reason codes)."

    if reason_code == "CLI_NOT_FOUND":
        return f"{label} の公式コマンド（`{spec.get('cli_cmd', provider)}`）が PATH に見つかりません。公式CLIをインストールするか {env_hint} でパスを指定してください。"
    if reason_code == "CLI_MODEL_UNAVAILABLE":
        return f"{label} の既定／指定モデルが現在のサブスクプランで非対応です。席の「モデルID」欄に利用可能なモデル名を入力して反映してください。"
    if reason_code == "CLI_AUTH_REQUIRED":
        return f"{label} が未ログインまたはクライアント旧版です。ターミナルで `{spec.get('cli_cmd', provider)}` を起動してログイン／更新してください。"
    if reason_code in ("CLI_EXEC_ERROR", "CLI_EMPTY_OUTPUT"):
        return f"{label} の実行がエラーまたは空応答で終了しました（盲目再送なし）。ターミナルで単体動作とログイン状態を確認してください。"
    if reason_code == "PROVIDER_NOT_CONFIGURED":
        return f".env に {label}（{env_hint}）が未設定です。「🔌 接続」タブから登録してください。"
    if reason_code in ("HTTP_NON_2XX_401", "HTTP_NON_2XX_403"):
        return f"{label} 認証エラー（401/403）：APIキーの貼り間違い・失効・組織権限または課金設定を確認してください。"
    if "CREDIT_OR_QUOTA" in reason_code or reason_code == "HTTP_NON_2XX_429":
        return f"{label} のAPIクレジット残高不足またはレート制限です（月額チャットプランとは別に開発者API側のクレジット残高・課金設定を確認してください）。"
    if "MODEL_UNAVAILABLE" in reason_code or reason_code == "HTTP_NON_2XX_404":
        return f"{label} モデル名またはURL不一致（404）：席のモデルIDまたは *_BASE_URL を見直してください。"
    if reason_code == "UNKNOWN_TRANSPORT_ERROR_HOLD":
        if provider in ("ollama", "lmstudio"):
            return f"接続不能／タイムアウト（HOLD）：ローカル {label} が起動しているか、{env_hint} を確認してください。"
        return f"{label} 通信タイムアウト／接続不能（HOLD）：ネットワーク・プロキシ・BASE_URLを確認し、盲目再送せず状態を確認してください。"
    if "CANARY" in reason_code:
        return "機密カナリア検知により安全停止（HOLD）：送信内容または応答に禁止パターンが含まれています。"
    return "設定値・ネットワーク状態を確認してください（詳細はログではなく安全な理由コードで分類しています）。"


def test_provider_connection(provider: str, timeout_sec: float = 10.0, lang: str = "ja") -> dict[str, Any]:
    """Run a minimal, zero-PII 1-click connection diagnostic for a configured provider."""
    p = provider.strip().lower()
    is_en = str(lang).lower().startswith("en")
    res = call_provider_guarded(
        provider=p,
        system_prompt="Connection health check. Reply with OK.",
        user_prompt="ping",
        timeout_sec=timeout_sec,
        lang=lang,
    )
    if res.get("ok"):
        return {
            "ok": True,
            "provider": p,
            "live_verified": (p != "mock"),
            "verification_status": "mock_verified_only" if p == "mock" else "live_verified_ok",
            "http_status": res.get("http_status", 200),
            "guidance": (
                ("Connection OK (Offline Mock)" if p == "mock" else "Live API verified OK (Official BYOK · Canary Gate passed)")
                if is_en
                else ("接続確認OK（オフラインMock）" if p == "mock" else "実API疎通確認OK（正規BYOK・カナリアゲート通過）")
            ),
        }
    reason = str(res.get("reason_code", "UNKNOWN_ERROR"))
    return {
        "ok": False,
        "provider": p,
        "hold": bool(res.get("hold")),
        "live_verified": False,
        "reason_code": reason,
        "guidance": diagnose_connection_failure(reason, p, lang=lang),
    }
