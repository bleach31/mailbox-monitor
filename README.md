# Mailbox Monitor

バッテリー駆動のM5Stack Timer Camera FとARM64サーバーを使用し、郵便受けを定期撮影するプライベート見守りシステム。通知にはntfyを使用する。

現在はPoC段階であり、本番公開前の検証が必要。公開リポジトリには実際の認証情報、画像、ホスト名を格納しない。

ドキュメントは日本語を正本とする。コード、API、設定名、要求IDは英語表記を維持する。

## ドキュメント

- [要求仕様](docs/requirements.md)
- [アーキテクチャ](docs/architecture.md)
- [脅威モデル](docs/threat-model.md)
- [検証状況](docs/verification.md)
- [レビュー記録](docs/review-log.md)
- [認識の校正](docs/calibration.md)
- [実機検証](docs/hardware-verification.md)
- [サーバー導入手順](deploy/README.md)
- [ntfy導入手順](deploy/ntfy/README.md)
- [ファームウェア](firmware/README.md)
- [3Dプリント用ホルダー](hardware/README.md)

## テスト

サーバー: `cd server && python -m pip install -r requirements-dev.txt && python -m pytest`。

ファームウェアのスケジュール: `g++ -std=c++17 firmware/tests/schedule.cpp -o /tmp/mailbox-schedule && /tmp/mailbox-schedule`。
