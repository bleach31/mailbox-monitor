# サーバーの設定

[導入ガイド](../docs/getting-started.md)

Ubuntu/Debian、Git、Python 3.9以上、Docker Compose、Nginx、curl、ss、有効なHTTPSホスト名・証明書があることが前提。

## セットアップ

```bash
git clone https://github.com/bleach31/mailbox-monitor.git
cd mailbox-monitor
python3 deploy/setup.py
```

既にclone済みなら、そのディレクトリで最後のコマンドだけ実行する。

画面の質問に答える。

- 公開ホスト名：表示された候補から選ぶ（https:// は付けない）。
- 閲覧ユーザー名・パスワード：自分で決める（パスワードは24文字以上）。
- 通知：使うなら y、写真だけなら n。y の場合はntfy購読用ユーザー名・パスワード（12文字以上）も決める。
- Nginxの差分を確認して承認する。

同じホストのルートが404の場合にntfyを新設できる。既存経路と競合した場合は自動変更せず停止する。共用するWebサービスを信頼できることを確認する。設定済みの認証情報は再利用できる。

表示されたWebUIのURLをスマホで開いてログインする。次は [カメラ設定](../firmware/README.md) へ。

## 試験通知をスマホで確認する

通知を設定した場合だけ実施する。ntfyアプリで表示されたサーバーURL、トピック（mailbox-events）、購読用ユーザー名・パスワードを登録する。

サーバーのリポジトリ内 deploy/ で実行する。

```bash
sudo docker compose -p mailbox-monitor exec -T mailbox python -m mailbox_monitor.test_notification
```

スマホに試験通知が届けばOK。

## 3. カメラ準備後に監視を有効にする

最初の写真が届いたら、deploy/.env に次の撮影予定枠を設定する。日時は実際の次回枠に合わせる。

```dotenv
MONITOR_START_SLOT=2026-12-16T08:00:00+09:00
```

deploy/ で実行する（校正済みの場合は下記の2ファイル指定）。

```bash
sudo docker compose -p mailbox-monitor up -d
```

監視開始時刻は一度設定するとDBに保持される。

## 更新

リポジトリのルートで実行する。

```bash
git pull --ff-only
cd deploy
sudo docker compose -p mailbox-monitor up -d --build mailbox
```

ログインと写真を確認する。大切な撮影履歴を残したい場合のみ、必要に応じて [バックアップ](advanced.md#更新前のバックアップ) を参照する。

### 校正済み環境の更新・再作成

自動認識の校正を有効にした場合だけ、更新・再作成にはこちらを使う。

```bash
sudo docker compose -p mailbox-monitor -f compose.yaml -f calibration.compose.yaml up -d --build
```

## 日常操作

deploy/ で実行する。

| 操作 | コマンド |
|---|---|
| 状態 | `sudo docker compose -p mailbox-monitor ps` |
| ログ | `sudo docker compose -p mailbox-monitor logs --tail=100 mailbox` |
| 停止 | `sudo docker compose -p mailbox-monitor stop` |
| 再開 | `sudo docker compose -p mailbox-monitor start` |

## ログインできない場合

まず正しいHTTPS URL・認証情報とコンテナの状態を確認する。通知が来ない場合は試験通知を実行する。

[詳細設定・トラブル対応](advanced.md) ｜ [既存ntfyの利用・手動設定](ntfy/README.md)
