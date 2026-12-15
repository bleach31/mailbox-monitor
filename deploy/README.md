# Oracle A1 サーバー導入・運用手順

[初回導入ガイド](../docs/getting-started.md)

## 1. サーバーを起動する

**実行場所：A1のSSH端末。** Docker Engine / Compose v2とGitが導入済みであること。インストール方法はOSに合わせる。

```bash
uname -m
docker version
docker compose version
git clone -b feat/initial-poc https://github.com/bleach31/mailbox-monitor.git
cd mailbox-monitor
git rev-parse --short HEAD
cd deploy
```

A1なら通常 aarch64。既存のサービスとポートが競合しないことを確認する。

```bash
sudo ss -ltnp | grep -E ':(18080|18081)\b' || true
umask 077
cp -n .env.example .env
chmod 600 .env
openssl rand -hex 32
openssl rand -hex 32
nano .env
```

2つの乱数をそれぞれ別の認証情報として使用する。秘密情報を履歴・Git・Issueに貼らない。

| .envの項目 | 入力内容 |
|---|---|
| DEVICE_TOKEN | 1つ目の乱数。カメラと共有 |
| VIEWER_PASSWORD | 2つ目の乱数。閲覧用 |
| VIEWER_USER | viewer または任意のユーザー名 |
| PUBLIC_ORIGIN | 実際のHTTPSオリジン（末尾に /mailbox/ を付けない） |
| MONITOR_START_SLOT | 最初はコメントのまま |
| NTFY_URL / NTFY_TOKEN / DASHBOARD_URL | 最初はコメントのまま |
| CALIBRATION_DIR / BATTERY_CURVE | 最初はコメントのまま |

```bash
docker compose -p mailbox-monitor up -d --build
docker compose -p mailbox-monitor ps
curl -fsS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18080/mailbox/login
```

**成功条件：** コンテナが稼働中でHTTP 200が返る。この時点では外部公開されず、HTTPSログインは次の手順で確認する。

## 2. HTTPSでアクセスする

```mermaid
flowchart LR
    C["スマホ・カメラ"] -->|"HTTPS :443"| P["既存リバースプロキシ"]
    P -->|"既存経路"| M["Minecraft（変更なし）"]
    P -->|"/mailbox/"| B["127.0.0.1:18080<br/>Mailbox"]
    P -->|"別ホスト名"| N["127.0.0.1:18081<br/>ntfy"]
    B --> V[("永続SQLite")]
```

専用HTTPSオリジンを推奨。同じホストの /minecraft/ と /mailbox/ はブラウザー上で隔離されない。既存サービスを含むオリジンの信頼条件を確認するまで実際の郵便物画像を公開しない。

Nginxの場合は[設定例](reverse-proxy/nginx.example.conf)を参考に、既存の設定をバックアップして必要なlocationだけを追加する。limit_req_zoneはhttpスコープ、locationは該当TLS serverスコープに配置する。既存設定や証明書を置き換えない。別のプロキシを使用している場合は同等の設定に読み替える。

| 設定 | 必須条件 |
|---|---|
| 転送先 | http://127.0.0.1:18080 |
| パス | /mailbox/ を維持 |
| TLS | 有効なHTTPS証明書 |
| 最大本文 | 画像512 KiB、ログイン4 KiB |
| 制限 | ログイン・画像送信のレート、接続数、本文時間 |
| 公開ポート | 443のみ。18080/18081を外部へ公開しない |

Nginxの例（管理方式がsystemdの場合）：

```bash
sudo nginx -t
# 設定検査成功時だけ実行
sudo systemctl reload nginx
```

スマホで実際のHTTPSオリジンに /mailbox/ を付けて開き、閲覧用認証情報でログインする。ログアウトして再度アクセスできないこと、既存Minecraftが正常なことを確認する。公開URL、既存プロキシ製品、証明書取得方式は環境依存で、実際の構成は未確認。

## 3. 通知と監視を有効にする

[ntfy導入手順](ntfy/README.md)に従って非公開トピックを用意する。deploy/.envに以下を設定する。例示ドメインは実際の値に置換。

```dotenv
NTFY_URL=https://ntfy.example.invalid/mailbox-events
NTFY_TOKEN=発行した送信用トークン
DASHBOARD_URL=https://mailbox.example.invalid/mailbox/
MONITOR_START_SLOT=2026-12-16T08:00:00+09:00
```

監視開始時刻はこれから迎える実際の撮影枠に変更する。カメラ準備前には設定しない。一度DBへ記録された開始時刻は環境変数だけで変更できない。

```bash
docker compose -p mailbox-monitor up -d
docker compose -p mailbox-monitor ps
```

認識・電池残量は[校正手順](../docs/calibration.md)を参照。

## 4. 日常の管理・停止

| 操作 | コマンド（deploy/ 内） |
|---|---|
| 状態確認 | `docker compose -p mailbox-monitor ps` |
| ログ確認 | `docker compose -p mailbox-monitor logs --tail=100 mailbox` |
| 停止 | `docker compose -p mailbox-monitor stop` |
| 再開 | `docker compose -p mailbox-monitor up -d` |

更新前にバックアップし、使用するコミットとCI結果を確認する。無条件に最新コミットを導入しない。

<details>
<summary>詳細：バックアップ、ロールバック、認証・安全性</summary>

.env.example を .env にコピーし、独立したランダムな認証情報（24文字以上、例：`openssl rand -hex 32`）を設定する。deploy/ から `docker compose up --build` を実行する。ホストのループバック18080で待ち受ける。

既存プロキシは /mailbox/ のパスを維持し、HTTPS、本文512 KiB以下、リクエスト時間制限・レート制限を適用する。18080を直接公開せず既存経路を変更しない。認証、経路、非rootボリューム権限、TLS、バックアップ、ARM64ビルドを確認する。ntfyのACL・トークンは別設定とし、画像添付は行わない。検証完了まで本番導入手順とはしない。

ステージングでは MONITOR_START_SLOT を未設定にする。監視開始時は最初の予定枠を正規JST形式で指定し再起動する。開始時刻はDBに永続化され、環境変数だけを変更しても既存設定は変わらない。同じホストの兄弟パスは別オリジンではないため、専用ホスト名を使うか全サービスを監査してから私的画像を公開する。バックアップ保持期限は別設定とする。

PUBLIC_ORIGIN に外部HTTPSオリジンを指定する（/mailbox/ なし）。不透明なサーバー側セッション、12時間有効期限、ログアウト、Secure/HttpOnly/SameSite=Strict Cookie、厳格なOrigin検証を使用する。プロキシのログインレート制限は必須。侵害が疑われる場合はアプリを停止し、viewer_session の行を削除、認証情報を更新して再起動する。ユーザー名・パスワード変更で既存セッションCookieは無効になる。期限切れ行は自動削除される。

## 段階導入とロールバック

1. 既存リバースプロキシ・空きポートを確認する。独立したComposeプロジェクト名と可能なら専用オリジンを選ぶ。既存設定をバックアップし、上書きしない。ディスク空き容量とARM64イメージを確認する。
2. `docker compose -p mailbox-monitor up -d --build` で起動。プロキシ追加前にループバック待ち受け・認証付きUIを確認する。reverse-proxy/ のNginx例は現状確認後に適用する。オリジン分離・信頼条件が解決するまで私的画像を公開しない。
3. [ntfy手順](ntfy/README.md)に従い新設または既存の非公開ntfyを利用する。合成テキストでACL・配送を試験する。NTFY_URL、NTFY_TOKEN、DASHBOARD_URLを設定し、Mailboxだけを再起動する。
4. backup.py のPython SQLiteバックアップAPIで整合したバックアップを取得する。アクセスを制限し、外部保管時は暗号化・独立の保持期限を設定する。別のステージングボリュームで復元を確認し、スキーマ更新前にはバックアップする。
5. デバイス準備後に MONITOR_START_SLOT を明示する。認識は初期状態UNKNOWN。承認済み校正データは `docker compose -p mailbox-monitor -f compose.yaml -f calibration.compose.yaml up -d` でマウントする。calibration/ は非公開、コンテナから読み取り専用。
6. ロールバック時はMailboxだけを停止し、以前の確認済みイメージと互換DBバックアップを復元する。未確認の新スキーマに古い実行コードを接続しない。専用プロキシ設定を以前の内容に戻し、構文確認後に再読み込みする。データがある環境で `compose down -v` を使用しない。既存Minecraftサービスが変更前後に利用可能であることを確認する。

実際のサーバー接続・導入は未実施。ホスト名、TLS証明書、プロキシ実装、秘密情報は運用者が設定する。

スキーマ初期化はトランザクション内で実行し、未対応の新しいスキーマは起動拒否する。認証情報世代管理への初回更新で旧セッションを失効させる。以前のパスワードに戻した場合も認証情報変更で永続的にセッションを失効する。古いDBを復元した場合は閲覧認証情報を変更し、バックアップ内のセッション再利用を防ぐ。サーバー同時処理上限は32。プロキシのリクエスト・レート・接続数制限は引き続き必要。

</details>
