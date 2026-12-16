# 導入ガイド

Linuxサーバー、Windows PC（VS Code + PlatformIO IDE）、Timer Camera F、2.4GHz Wi-Fi、スマホを用意する。

## 1. サーバーを設定

[セットアップ](../deploy/README.md#セットアップ) を実行する。ホスト名・閲覧ユーザー名・パスワードを設定し、通知を使う場合は y を選ぶ。

表示されたWebUIをスマホで開いてログインする。通知ありなら [試験通知](../deploy/README.md#試験通知をスマホで確認する) も確認する。

## 2. カメラを書き込む

[PlatformIOでカメラ設定・書き込み](../firmware/README.md) に従い、Wi-Fi、カメラ送信先、deploy/.env の DEVICE_TOKEN、CA証明書を設定してUSBで書き込む。

## 3. 最初の写真を確認

PWRボタン長押しで起動し、WebUIの「手動撮影（テスト）」を確認する（USB書き込み直後・RESETでも可）。次の定時撮影（JST：8・10・12・14・16・18・20・21時）も確認する。未校正なら「判定不能」で正常。

## 4. 設置

暗所撮影用の[外付けLED](../hardware/grove-led.md)を接続する。郵便受けに仮置きし、扉を閉じた状態でWi-Fi、画角、照明効果を確認する。[ホルダー](../hardware/README.md) は必要に応じて印刷する。

WebUIの運用設定で監視を開始し、通知欄から試験通知を確認する。郵便物通知を使う場合は、空の写真を基準登録して差分判定を有効にする。[自動認識の校正](calibration.md) を参照。
