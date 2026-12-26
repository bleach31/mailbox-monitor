# Mailbox Monitor

郵便受けの写真をスマホで確認する、バッテリー駆動の見守りシステム。

![Timer Camera F・3Dプリントケース Rev.N](docs/images/timercam-rev-n.webp)

*Rev.N組立写真*

## Web UI イメージ

![Mailbox Monitor Web UI（構成イメージ）](docs/images/webui-preview.svg)

*開発中の画面構成イメージ（サンプルデータ）。実際の稼働画面を撮影したスクリーンショットではありません。*

**[導入ガイド](docs/getting-started.md)** ｜ [日常操作](docs/user-guide.md)

## システム構成

```mermaid
flowchart TB
    subgraph BOX["郵便受け内：電池駆動"]
        RTC["RTC・定時起動"] --> CAM["M5Stack Timer Camera F"]
        CAM -->|"GPIO13"| LED["外付け白色LED（抵抗値は要確認）"]
        CAM --> SLEEP["撮影後に休止"]
    end
    CAM -->|"Wi-Fi / HTTPS：JPEG・電圧・RSSI"| PROXY
    subgraph CLOUD["Oracle Cloud A1（ARM64）"]
        PROXY["HTTPSリバースプロキシ"] --> API["Mailbox API・WebUI"]
        API --> DB[("SQLite：画像・状態・履歴")]
        API --> DET["郵便物の有無判定（任意）"]
        DET --> API
        MON["未着・電池低下監視"] --> DB
        DB --> OUT["通知Outbox"]
    end
    OUT -->|"HTTPS"| NTFY["非公開ntfy（任意）"]
    NTFY -->|"投函・通信・充電通知"| PHONE["スマートフォン"]
    PHONE <-->|"HTTPS：写真・履歴閲覧"| PROXY
```

- 撮影時刻（JST）：8・10・12・14・16・18・20・21時。
- 撮影時のみGPIO13で外付けLEDを点灯し、画像取得後は消灯して休止。照明は白色LEDへ変更。LEDの電気仕様と抵抗値は実機に合わせて確認する。
- 写真は30日間保存。WebUIで電池電圧、Wi-Fi RSSI、撮影履歴を確認。
- 通知と自動認識は任意。自動認識には実環境での校正が必要。

試作段階。実機で撮影・通信を確認してから設置する。

## ドキュメント

[サーバー設定・更新](deploy/README.md) ｜ [カメラ設定](firmware/README.md) ｜ [LED回路図](hardware/grove-led.md) ｜ [ホルダー](hardware/README.md) ｜ [認識校正](docs/calibration.md) ｜ [アーキテクチャ詳細](docs/architecture.md)
