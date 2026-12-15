# Mailbox Monitor

郵便受けを開けに行かなくても、スマホで中の写真を確認できるシステム。

> **現在はPoC（試作）段階。** サーバーの自動テストは通過済みだが、実機と各公開環境の受入確認は必要。[CI](https://github.com/bleach31/mailbox-monitor/actions)で使用するコミットの結果を確認してから書き込むこと。

## 何ができる？

```mermaid
flowchart LR
  M["郵便受け<br/>Timer Camera F"] -->|"Wi-Fi / HTTPS<br/>写真を送信"| S["Linuxサーバー<br/>保存・判定"]
  S --> W["スマホ<br/>写真・撮影履歴"]
  S --> N["ntfy<br/>投函・異常通知"]
```

| 確認できること | 現状 |
|---|---|
| 最新写真・30日間の履歴 | 実装済み |
| 1日8回の定期撮影 | 実装済み、実機未確認 |
| 2回連続未着の通知 | 実装済み |
| 郵便物の有無・追加投函 | 認識実装済み、実画像による校正待ち |
| 電池電圧・Wi-Fi電波強度 | 実装済み、実機未確認 |
| 電池残量・低下通知 | 電圧カーブの実測待ち |

**撮影時刻（JST）：08:00 / 10:00 / 12:00 / 14:00 / 16:00 / 18:00 / 20:00 / 21:00**

照明なし、夜間は休止。認識が未校正・判定不能の場合は、郵便物なしと表示しない。

## 初めて導入する

**[導入ガイド：最初から運用開始まで →](docs/getting-started.md)**

既存HTTPS環境へのサーバー導入は `python3 deploy/setup.py` で対話式に設定できる。[セットアップ手順](deploy/README.md#推奨対話式セットアップ)

```mermaid
flowchart TD
  A["1. サーバー起動・通知準備"] --> B["2. HTTPS・ログイン確認"]
  B --> C["3. Timer Camera Fを書き込み"]
  C --> D["4. 写真が届くことを確認"]
  D --> E["5. ホルダーを印刷・設置"]
  E --> F["6. 監視を有効化"]
  F --> G["7. 実画像で認識を校正"]
```

## 用途別ドキュメント

| やりたいこと | 読む資料 |
|---|---|
| 初めて使う | [導入ガイド](docs/getting-started.md) |
| 日常の確認・充電・トラブル解決 | [使い方・メンテナンス](docs/user-guide.md) |
| サーバーを設置・更新・停止 | [サーバー導入手順](deploy/README.md) |
| ntfyを設定 | [通知の導入手順](deploy/ntfy/README.md) |
| カメラを設定・書き込み | [ファームウェア導入手順](firmware/README.md) |
| ケースを印刷 | [ホルダーの印刷・着脱](hardware/README.md) |
| 自動判定を有効化 | [認識校正手順](docs/calibration.md) |

<details>
<summary>開発者向け資料</summary>

- [要求仕様](docs/requirements.md)
- [アーキテクチャ](docs/architecture.md)
- [脅威モデル](docs/threat-model.md)
- [API契約](contracts/openapi.yaml)
- [検証状況](docs/verification.md)
- [実機検証](docs/hardware-verification.md)
- [レビュー記録](docs/review-log.md)

サーバーテスト: `cd server && python -m pip install -r requirements-dev.txt && python -m pytest`  
スケジュールテスト: `g++ -std=c++17 firmware/tests/schedule.cpp -o /tmp/mailbox-schedule && /tmp/mailbox-schedule`。

</details>

ドキュメントは日本語を正本とする。コード・API・設定名・要求IDは英語表記。認証情報、実画像、実際の接続先は公開Gitに含めない。
