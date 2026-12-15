# アーキテクチャ

[利用者向け導入ガイド](getting-started.md)

## 全体構成

```mermaid
flowchart TB
 subgraph Edge[Timer Camera F]
  RTC[RTC・スケジュール] --> CAP[撮影・電源管理]
  CAP --> TLS[HTTPS送信]
 end
 TLS --> PROXY[HTTPSリバースプロキシ]
 subgraph Server[Oracle A1 / Mailbox]
  PROXY --> API[認証付きデバイスAPI]
  PROXY --> UI[認証付きWeb UI]
  API --> APP[撮影受信ユースケース]
  APP --> DET[認識アダプター]
  APP --> DB[(SQLite)]
  MON[サーバー監視] --> DB
  UI --> DB
  DB --> OUT[Outbox配送]
 end
 OUT --> N[非公開ntfy]
 N --> PHONE[スマホ]
 PHONE --> PROXY
```

## 状態の関係

```mermaid
stateDiagram-v2
 state "郵便物なし" as EMPTY
 state "郵便物あり" as OCCUPIED
 state "判定不能" as UNKNOWN
 EMPTY --> OCCUPIED: 投函通知
 OCCUPIED --> OCCUPIED: 追加投函の可能性・通知
 OCCUPIED --> EMPTY: 回収・通知なし
 EMPTY --> UNKNOWN: 判定不能
 OCCUPIED --> UNKNOWN: 判定不能
 UNKNOWN --> EMPTY: 正常判定へ
 UNKNOWN --> OCCUPIED: 正常判定へ
```

UNKNOWNでも最後の正常判定を保持する。認識状態と通信状態は独立。認識校正変更時には比較基準をリセットする。

```mermaid
stateDiagram-v2
 state "正常" as NORMAL
 state "1回未着" as DEGRADED
 state "通信途絶" as OFFLINE
 NORMAL --> DEGRADED: 1枠未着
 DEGRADED --> OFFLINE: 2枠連続未着・通知
 DEGRADED --> NORMAL: 受信
 OFFLINE --> NORMAL: 受信・復帰通知
```

## 実装詳細

ARM64サーバーはモジュラーモノリス、エッジは時間制限付きの撮影・送信状態機械とする。

ドメイン層はスケジュールと状態判定ポリシーを担当し、アプリケーション層がユースケースを制御する。SQLite、画像デコード、ntfyはアダプター、HTTPはプレゼンテーション層とする。依存方向は内側へ向ける。

初期実装ではサイズ制限付きJPEGをSQLiteのBLOBに格納し、画像とメタデータ、通知Outboxを同一トランザクションで確定する。公開静的画像ディレクトリは設けない。初期構成はアプリケーション1プロセス、監視・Outbox処理各1系統とし、複数ワーカーは未対応。将来の拡張にはリース・取得権管理が必要となる。

ブラウザーのセキュリティ境界はオリジンである。同じオリジン内の兄弟パスは他サービスのスクリプトから隔離されない。専用HTTPSホスト名を使うか、すべての兄弟サービスを同等に信頼できることを確認する。

## デバイスAPI v1

`POST /mailbox/api/v1/captures` にJPEGを直接送信する。Bearerトークンを使用し、X-Capture-Slotには正規形式のJST ISO-8601（+09:00）、X-Battery-MvとX-Rssiには任意の整数を指定する。認証情報がデバイスを識別する（初期は単一デバイス）。

受信は撮影予定時刻から5分未満の区間のみ許可する。同じ画像の再送は成功、内容の異なる再送は409とする。v1では過去の撮影枠への補完送信は行わない。時刻はサーバー時計に照らして検証する。詳細は[API契約](../contracts/openapi.yaml)を参照。

## Web UI・監視

閲覧専用UIは独立した認証情報とサーバー側の不透明なセッショントークンを使用する。有効期限12時間、ログアウト、変更操作の厳格なOrigin確認、Secure/HttpOnly/SameSite=Strict Cookieを採用する。設定変更機能は後工程とする。

撮影スケジュールは固定し、契約とファームウェアとの一致をテストする。MONITOR_START_SLOT（正規JST撮影枠）によって運用開始を明示し、DBに永続化する。未設定の新規DBでは監視を無効とする。開始前の枠は監視対象外。画像未着と認識不能は別状態である。

初期認識は意図的にUNKNOWNとする。校正に実画像が必要であり、検証前に有無判定の精度を保証しない。電圧は生値で送信し、残量・20%警告には校正が必要。保持期限・バックアップは本番前に検証する。既存リバースプロキシへの統合は運用者が行い、HTTPS、本文サイズ・レート制限、アプリケーションポートの非公開を確保する。既存サービスは変更しない。

HTML生成はdashboard.py、通知HTTP通信はntfy.pyに分離する。閲覧認証情報の変更で既存Cookieを無効化する。ダッシュボードはページ分割された履歴と独立して最新画像を表示し、運用開始時刻とサーバー時刻に基づき予定・期限切れ枠を表示する。

運用開始前の撮影画像は閲覧できるが、運用中の比較基準や通知の発生源にはしない。受信時は復帰前に期限切れ枠を同一トランザクションで評価し、監視処理の遅延で途絶が消えないようにする。Outboxは未送信を含め1年で期限切れとする。
