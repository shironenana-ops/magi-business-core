# Business Context Core v0.1（業務用「空の運用骨格」テンプレート）

> **利用者向け注意書き（必読）**
> - 本テンプレートは **業務用途の統合AIワークフロー** 向けに設計された、中身が空のクリーンルーム版骨格です。
> - 開発者の実運用データ・私的記録・認証情報は一切含まれておらず、本テンプレート単体で外部秘匿ストアへ接続されることはありません。
> - 実運用時は、個人情報（PII）・認証鍵・未承認の機密情報をAIプロンプトや共有メモへ直接投入せず、**最小開示レイヤ（制約＋解除条件のみ）** を通して利用してください。
> - 通信途絶・二重通知・状態不整合など **結果不明の状態が発生した場合は、盲目的な再送や再実行を行わず即座に `HOLD`（安全停止）** とする運用を前提としています。

---

## 1. 役割と権限境界（Role & Boundary）
- `role_id`: `<例: planner_a / reviewer_b / executor_c>`
- `allowed_scope`: `<例: 業務手順の確認、ドラフト作成、照合>`
- `prohibited_actions`:
  - 正本ドキュメント（`MASTER_READ_ONLY`）の直接編集・上書き・削除
  - 未確認事実（`UNKNOWN` / `NOT_OBSERVED`）の推測補完
  - 権限外の外部送信・再送・無断実行

## 2. 最小開示コンテキスト（Minimum-Disclosure Handoff Schema）
担当AIが交代する際、依頼人の生データや不要な個人事情は渡さず、**業務判断に必要な「制約」と「解除トリガ」のみ** を構造化して引き継ぎます。

```json
{
  "handoff_id": "HO-YYYYMMDD-001",
  "task_id": "TASK-001",
  "active_constraints": [
    {
      "constraint_id": "C-01",
      "rule": "階段のないルートを優先する",
      "scope": "同行者ありの移動フェーズ",
      "revocation_trigger": "同行者の有無または移動条件の更新通知を受領した場合に再評価",
      "source_revision": 1,
      "pii_included": false
    }
  ],
  "redacted_fields_count": 1,
  "updated_at": "YYYY-MM-DDTHH:MM:SS+09:00"
}
```

## 3. 正本保護と追記専用差分（Read-Only Master + Append-Only Delta）
- **正本レイヤ（`MASTER_READ_ONLY`）**：参照専用。AIによる直接書換を禁止。
- **差分レイヤ（`DELTA_INBOX`）**：完了事実・決定事項・更新根拠のみを新規ファイルとして追記（既存ファイルの上書き・削除禁止）。
- **証拠分離ルール**：
  - `FACT_OBSERVED`（実測・読取済み）
  - `HTTP_ACCEPTED_ONLY`（受付2xxのみ・受け手実行は未確認）
  - `EXECUTION_CONFIRMED`（相関ID一致の実行証拠あり）
  - `UNKNOWN` / `HOLD`（結果不明・要人手確認）

## 4. 障害・競合時の停止規律（Fail-Closed HOLD Rules）
1. 送信またはUI操作の結果がタイムアウト等で不明な場合、**盲目的再送・再押下を禁止し `HOLD`** に遷移する。
2. 同一 `(task_id, step_no)` に対する重複通知・再起動・並行競合は、永続台帳の一意制約で最大1回に抑止する。
3. 送信内容・応答・ログのいずれかに機密カナリアまたは禁止PIIパターンを検知した場合、即座に **`HOLD_CANARY_LEAK_DETECTED`** として送出を遮断する。
