![MAGI Business Core Hero Cover](docs/hero_cover.jpg)

# MAGI Business Core v0.1

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib Only](https://img.shields.io/badge/Python-3.10%2B%20Zero%20pip%20install-3776AB.svg)](magi_window_app.py)
[![Providers: 19](https://img.shields.io/badge/Providers-19%20Official%20BYOK%20%2B%20CLI%20%2B%20Local-10b981.svg)](#2-connect-your-ai-providers-19-total-official-byok--official-subscription-clis--local-llms)
[![Zero Cookie](https://img.shields.io/badge/Compliance-Zero%20Cookie%20%2F%20Zero%20OTP-f59e0b.svg)](#why-magi-business-core-is-built-differently-5-key-differentiators)

> [日本語 README](README.md) | **English README** | [📦 Latest Release ZIP](https://github.com/shironenana-ops/magi-business-core/releases/latest)
>
> **"Run Claude Code / Codex CLI / Gemini CLI subscriptions, 12+ Official BYOK APIs, and local Ollama/LM Studio side-by-side in one zero-dependency Python workspace."**
> **Zero `pip install`, Zero Cookie Scraping, Zero OTP Automation** — with 1–12 Variable AI Seats, Autonomous Baton Relay + Error Failover Diagnosis, Isolated Blind Audit Mode, Local Vault PII Shield, and Pre/Post-Flight Canary Leak Gates.

![MAGI Business Core v0.1 UI Preview](docs/preview.jpg)

## Why MAGI Business Core Is Built Differently (5 Key Differentiators)
1. **Official APIs (BYOK) & Local Ollama Only — Zero Cookie / Zero OTP Automation**: Built for real business compliance. API keys stay strictly in your local `.env` (gitignored, never returned by UI/API).
2. **Variable Seats (1–12 AI Seats) & 2 Execution Modes (`🤝 Autonomous Baton Collaborate` & `🧱 Isolated Blind`)**:
   - **Collaborate Mode + Error-Resilient Failover**: Any number of customizable seats (1–12, toggle ON/OFF, custom AI display labels & per-seat model IDs) autonomously pass `NEXT: @<seat>` / `NEXT: DONE`. If one provider returns a non-HOLD HTTP error (e.g., `401`/`429`/`404`), healthy teammates never blindly retry the broken seat — they diagnose its cause and cover the owner's goal seamlessly.
   - **Isolated Mode**: Each enabled provider answers independently without seeing sibling seats — ideal for blind cross-verification and anti-sycophancy audits.
3. **Minimum-Disclosure Handoff + Local Vault Shield**: Sensitive PII/secrets stay in the local Vault (never injected into prompts). Only structured `constraint + scope + revocation_trigger` are passed to downstream agents.
4. **Monotonic Revision Control (`BLOCKED_STALE_REVISION`)**: Late or redelivered old notifications (`rev <= current`) can never resurrect revoked constraints.
5. **Fail-Closed `HOLD` & Canary Leak Trap**: Duplicate requests are skipped via persistent SQLite idempotency; unknown transport failures halt cleanly (`HOLD`) with zero blind retries; any Vault secret detected pre- or post-flight immediately triggers `HOLD_CANARY_LEAK_DETECTED` before 1 byte leaves the machine.

## 3-Minute Quickstart (Python 3.10+ Stdlib Only — Zero `pip install`)

### 1. Launch Locally (Bilingual JP / EN UI)
```bash
python magi_window_app.py
```
Open `http://127.0.0.1:8787` and click **🇯🇵 JP → EN** in the top bar.
- **Integrated AI Business Window (`/`)**: Clean 1-screen workspace across 1–12 customizable AI seats (16 official BYOK / local providers), Autonomous Baton Collaborate or Isolated Blind mode, monotonic constraints, and Vault PII Shield.
- **Standalone Developer Chaos Console (`/chaos` or open `05_v2_chaos_demo_stage.html` directly)**: Optional fault-injection simulator for engineers & auditors across Group A / B / C.

### 2. Connect Your AI Providers (19 Total: Official BYOK + Official Subscription CLIs + Local LLMs)
- **NEW — Official Subscription CLIs (Read-Only / Text-Only · Zero Cookie Scraping)**: If you already installed & logged into official CLIs locally, MAGI auto-detects them on `PATH` and invokes them safely (`shell=False`, empty isolated temp cwd, tools disabled / read-only mode, full pre/post-flight Canary Gate):
  - **Claude Code CLI** (`claude_cli` — `claude -p --tools ""`)
  - **OpenAI Codex CLI** (`codex_cli` — `codex exec -s read-only`)
  - **Google Gemini CLI** (`gemini_cli` — `gemini -p "" --approval-mode plan`)
- **Official BYOK APIs (12 Cloud + Custom OpenAI-Compat)**: Copy `.env.example` to `.env` or save keys in the right panel (Gemini, OpenAI, Claude, xAI Grok, DeepSeek, Mistral, Groq, Perplexity, OpenRouter, Qwen, Moonshot, Cohere, Custom).
- **Zero-Cost Local LLMs**: **Ollama** (`127.0.0.1:11434`) & **LM Studio** (`127.0.0.1:1234/v1`).

### 3. Run Self-Verification Suites
```bash
python 03_cleanroom_canary_gate.py
python 04_ab_chaos_benchmark.py
python test_providers_mock.py
python test_window_e2e.py
```

## Honest Verification Boundaries
- Automated suites (`test_providers_mock.py`, `test_window_e2e.py`, `04_ab_chaos_benchmark.py`) verify the protocol, guards, and wire adapters using local mocks and deterministic synthetic scenarios.
- Live Gemini (`gemini-3.5-flash-lite`) connectivity was verified with a real BYOK key; OpenAI/Anthropic/Ollama live paid-credit runs depend on each user's own account credits and local setup.
- Direct head-to-head benchmarks against third-party multi-AI desktop tools remain unmeasured and are not claimed here.

---

## Story & Roadmap — MAGI Project / NEXDOOR Works

**MAGI Business Core** grew out of real-world multi-AI engineering inside the **MAGI Project** by **NEXDOOR Works**.

> *"Multi-AI wrappers are everywhere, yet real business teams cannot afford browser-cookie pasting, raw PII leaks, or blind retries. When one AI seat fails, teammates should diagnose why and carry the goal forward without making the human repeat constraints."*

We extracted the reusable, vendor-neutral core as a **clean-room, zero-dependency, MIT-licensed** release so anyone can run, audit, and build on it safely.

### What's Next: MAGI V2
- **MAGI V2 Multi-Agent Architecture**: Persistent ledgers, SHA-256 receipt verification, and boundary-safe asynchronous collaboration across heterogeneous AI teams.
- **Feedback & Contributions**: Bug reports, ideas, and verification notes are welcome via [GitHub Issues](https://github.com/shironenana-ops/magi-business-core/issues).
- **Built by**: **NEXDOOR Works** (GitHub: [@shironenana-ops](https://github.com/shironenana-ops))
