# MAGI Business Core v0.1

> [日本語 README](README.md) | **English README**
>
> **"When a task hands off to another AI agent, should you really have to repeat your constraints — or leak private details?"**
> A **zero-dependency, official-BYOK + local-Ollama multi-AI business window** with **Zero Cookie Scraping**, **Collaborative Relay & Isolated Modes**, **Minimum-Disclosure Handoff**, **Monotonic Revision Control**, **Pre/Post-Flight Canary Leak Gates**, and **Fail-Closed `HOLD`**.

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

### 2. Connect Your Own Official API Key (or Local Ollama)
Copy `.env.example` to `.env` OR paste your key in the top-right panel (saved only to local `.env`, automatically switching Mock seats to live AI):
- **Google Gemini**: `GEMINI_API_KEY` ([Google AI Studio](https://aistudio.google.com/apikey) — default `gemini-3.5-flash-lite`)
- **OpenAI / Compatible**: `OPENAI_API_KEY` ([OpenAI Platform](https://platform.openai.com/api-keys))
- **Anthropic Claude**: `ANTHROPIC_API_KEY` ([Anthropic Console](https://console.anthropic.com/settings/keys))
- **Local Ollama**: `OLLAMA_BASE_URL` ([Ollama Download](https://ollama.com/download) — zero cloud cost)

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
