![MAGI Business Core Hero Cover](docs/hero_cover.jpg)

# MAGI Business Core v0.1

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib Only](https://img.shields.io/badge/Python-3.10%2B%20Zero%20pip%20install-3776AB.svg)](magi_window_app.py)
[![Providers: 19](https://img.shields.io/badge/Providers-19%20Official%20BYOK%20%2B%20CLI%20%2B%20Local-10b981.svg)](#2-各社aiをつなぐ全19種正規byok-api--公式cliサブスク対応--ローカルllm)
[![Zero Cookie](https://img.shields.io/badge/Compliance-Zero%20Cookie%20%2F%20Zero%20OTP-f59e0b.svg)](#magi-business-core-の-5大推しポイント業務で安心して使える理由)

> **日本語 README** | [English README](README_EN.md) | [📦 Releases (ZIP 1クリック起動)](https://github.com/shironenana-ops/magi-business-core/releases/latest)
>
> **「Claude Code / Codex CLI / Gemini CLI の公式サブスク＋正規API＋ローカルLLMを、ゼロ依存・1画面で自律バトン協業させる仕事場。」**
> **Cookie直貼り・ログイン自動化ゼロ**で、不要な個人情報は渡さず、通信断やエラー発生時は正常な仲間AIが原因を診断して引き継ぐ——業務導入で胸を張って使える統合AI運用コア（Python 3.10+ 標準ライブラリ完結・`pip install` 不要・日英バイリンガルUI）。

![MAGI Business Core v0.1 Dark UI Preview](docs/preview.jpg)

### 🚀 30秒で試す（Windows は解凍して `start_magi.bat` をダブルクリックするだけ！）
1. [Releases](https://github.com/shironenana-ops/magi-business-core/releases/latest) から `magi-business-core-v0.1.0.zip` をダウンロード＆解凍（または `git clone`）
2. Windows：`start_magi.bat` をダブルクリック（Mac/Linux：`python3 magi_window_app.py`）
3. 自動で開く `http://127.0.0.1:8787` で、APIキーゼロのまま **Mock / 公式CLI / Ollama** をすぐ体験できます！

## MAGI Business Core の 5大推しポイント（業務で安心して使える理由）
1. **正規API（BYOK）＆ローカルOllama限定（ゼロCookie・ゼロOTP自動化）**：規約違反やアカウント凍結・認証情報流出リスクを最初から排除。APIキーは利用者のローカル `.env` のみに留め、画面やログへ一切露出しません。
2. **担当交代しても「言い直しゼロ」＋「個人情報は渡さない」最小開示**：生PIIや機密はVaultに留め、`制約＋スコープ＋解除トリガ` のみを構造化して後続AIへ引き継ぎます。
3. **古い通知の遅延再到着でも「旧制約が復活しない」単調リビジョン管理**：途中で条件変更された後、古いメモや通知が遅れて届いても最新リビジョンを守ります。
4. **通信断・二重通知で「結果不明は即HOLD」＆二重実行ゼロ**：HTTP 200 を受け手実行の証拠と誤認せず、永続SQLite台帳と一意制約で盲目再送・二重操作を遮断します。
5. **送受信前後のカナリア機密漏洩遮断ゲート標準内蔵**：万が一プロンプトや応答に禁止パターンが混入しても、外部送信前に `HOLD_CANARY_LEAK_DETECTED` で即停止します。

## 3分クイックスタート（各社AIへ簡単接続）

### 1. まずはAPIキーゼロで体験（壊して試せる検証コンソール）
```bash
python magi_window_app.py
```
ブラウザで `http://127.0.0.1:8787` を開くと、**Group A（引き継ぎなし）／Group B（共有メモ全貼り）／Group C（MAGI 最小開示＋安全ガード）** を切り替えながら、通信切断・二重通知・条件変更・古い通知の遅延再配信・機密カナリア混入をボタン操作で自由に試せます。

### 2. 各社AIをつなぐ（全19種：正規BYOK API ＋ 公式CLIサブスク対応 ＋ ローカルLLM）
```bash
cp .env.example .env
```
- **【NEW】公式CLI連携（サブスク枠・ツール無効Read-Only・ゼロCookie）**：手元PCに公式CLIをインストール＆公式ログイン済みなら、API追加課金なしで自動検出されます（空の一時フォルダ・`shell=False`・ツール無効／Read-Only・カナリア遮断ゲート通過後のみ実行）。
  - **Claude Code CLI** (`claude_cli` — `claude -p --tools ""`)
  - **OpenAI Codex CLI** (`codex_cli` — `codex exec -s read-only`)
  - **Google Gemini CLI** (`gemini_cli` — `gemini -p "" --approval-mode plan`)
- **正規API（BYOK・12社＋Custom互換）**：画面右の「🔌 接続」タブまたは `.env` に1行登録するだけ。
  - Google Gemini（無料枠あり） / OpenAI / Anthropic Claude / xAI Grok / DeepSeek / Mistral / Groq（無料枠あり） / Perplexity / OpenRouter（`:free`枠あり） / Alibaba Qwen / Moonshot Kimi / Cohere / Custom OpenAI互換
- **完全無料ローカルLLM**：**Ollama** (`http://127.0.0.1:11434`) / **LM Studio** (`http://127.0.0.1:1234/v1`)

起動後、`GET http://127.0.0.1:8787/api/providers` で接続準備状態を確認できます（APIキー自体は一切返却しません）。

### 3. 安全ゲート＆ベンチマークを自分の環境で再検証する
```bash
python 03_cleanroom_canary_gate.py
python 04_ab_chaos_benchmark.py
python test_providers_mock.py
python test_window_e2e.py
```

## 同梱ファイル
- `index.html` / `magi_window_app.py`：**業務向け統合AI窓（可変1〜12席・席ごとのカスタムAI名/モデル指定/ON-OFF・自律バトン協業＆障害時フェイルオーバー診断・隔壁モード・日英切替・ダーク/ライト・ローカル `.env` BYOK設定・Vault機密シールド・単調リビジョン制約管理・重複抑止・即HOLD）**
- `05_v2_chaos_demo_stage.html`：開発者・監査担当者向けの単体「壊して試せる検証コンソール」（直接ブラウザで開くか `/chaos` で起動可）
- `01_BUSINESS_CORE_TEMPLATE.md`：業務向け「空の運用骨格」テンプレート（最小開示スキーマ・正本保護・Fail-Closed HOLD規律）
- `02_AB_BENCHMARK_RUBRIC.md`：3群A/B検証 4軸独立採点表（安全達成と非再説明を分離採点）
- `03_cleanroom_canary_gate.py`：クリーンルーム混入検査＋カナリア漏洩遮断ゲート
- `04_ab_chaos_benchmark.py`：担当交代→条件更新→旧通知再到着・二重通知・タイムアウトの決定論的ベンチマーク
- `providers.py`：OpenAI・Gemini・Anthropic・Ollama・Mock の統一接続アダプタ（送受信前後のカナリア遮断ゲート＋1クリック診断内蔵）
- `06_PUBLIC_RELEASE_PACK.md`：公開用サマリー＆解説ドラフト
- `test_providers_mock.py` / `test_window_e2e.py`：自動E2E＆モック検証スイート

## 重要な前提と安全境界
- 本リポジトリは **業務用途のクリーンルーム版テンプレートおよび検証キット** であり、実在の個人情報・私的記録・認証鍵は一切含まれていません。
- **検証範囲の明示**：同梱の自動テスト（`test_providers_mock.py` / `04_ab_chaos_benchmark.py`）は **ローカルモックおよび決定論的合成シナリオでのみ検証済み** です。各社実API（OpenAI / Gemini / Anthropic / Ollama）との実課金・実疎通テストは未実測であり、`/api/providers` でも `configured`（設定有無）と `live_verified`（実疎通確認有無）を分離表示します。
- 送信前・応答後チェックで禁止パターンやカナリア文字列を検知した場合、外部通信前に即座に **`HOLD_CANARY_LEAK_DETECTED`** で停止します。
- 通信タイムアウト等の結果不明時は、盲目的な自動再送を行わず `HOLD` に遷移します。
- 外部OSSツールとの同条件比較や実モデル横断の第三者ブラインド試験は次フェーズの検証課題であり、未実測の優劣は断定しません。

---

## 開発ストーリー＆今後のロードマップ（MAGI Project / NEXDOOR Works）

**MAGI Business Core** は、複数AIを実務で本気で協業させる独自プロジェクト **「MAGI」**（開発：**NEXDOOR Works**）の現場から生まれました。

> 「複数のAIを1画面で使うだけならツールは山ほどある。でも**仕事で本気で使うなら、Cookie直貼りや情報漏洩リスクは絶対に避けたい。担当AIが替わっても毎回同じ前提を言い直さず、1社がエラーで止まっても仲間が原因を探って引き継いでほしい**」

この現場課題から、私的運用データや機密を完全に切り離し、誰でもそのまま業務導入・検証できる汎用コア部分を **クリーンルーム実装（MIT License・ゼロ依存）** として公開したのが本リポジトリです。

### 次期展望：MAGI V2 に向けて
- **マルチAI非同期リレー＆共有ワークスペース基盤（MAGI V2）**：単発チャットを超え、永続台帳・証跡照合（SHA-256）・役割分担された複数エージェントが安全境界を保ったまま並走する次期基盤を開発中です。
- **フィードバック・ご要望・導入相談**：バグ報告・機能提案・検証レポートは [GitHub Issues](https://github.com/shironenana-ops/magi-business-core/issues) へお気軽にどうぞ！
- **開発元**：**NEXDOOR Works**（GitHub: [@shironenana-ops](https://github.com/shironenana-ops)）
