# Linuxサーバーの導入・運用

[初回導入ガイド](../docs/getting-started.md)

## 推奨：対話式セットアップ

Ubuntu/Debian系のLinuxサーバーで、Docker Compose・Python 3・Nginx・有効なHTTPS仮想ホストが既にある場合は以下だけで開始できる。

```bash
git clone https://github.com/bleach31/mailbox-monitor.git
cd mailbox-monitor
python3 deploy/setup.py
```

既に導入済みなら再cloneせず、更新済みリポジトリのルートで最後のコマンドだけを実行する。sudoはスクリプト内で必要な操作に使用する。

入力は公開ホスト名（Nginxから候補を表示）、閲覧ユーザー名・パスワード（既存値を維持可能、24文字以上）、通知の有無。通知を新設する場合は購読用ユーザー名とパスワードも指定する。内部トークン、URL、設定ファイル、コンテナ起動は自動処理する。

同一ホストのルートが明示的に404を返す場合、通知用経路を追加できる。複数ホスト名を持つserver、入れ子のlocation、未知のinclude・正規表現、既存経路の競合がある場合は自動反映せず停止する。Nginxの差分を確認して承認するまで書き換えない。バックアップ、構文検査、reload、ローカルHTTPS疎通確認を行い、失敗時はNginx変更を復元する。既存の通知設定やデータは維持する。途中で中断した場合、作成済みの環境設定やコンテナは残るので再実行できる。既存の手動ntfyデータ・複雑な環境設定・Composeの追加設定がある場合は手動手順を使用する。証明書やDNSの新設は対象外。

完了後に表示されるWebUIをスマホで開き、ログイン・ログアウトを確認する。通知を設定した場合はntfyアプリに表示されたサーバー・トピック・購読用認証情報を設定する。通知設定後は必ず[コンテナからの試験通知](#試験通知をスマホで確認する)を1回実行する。スマホで受信できるまで通知の導入は未完了。監視開始はカメラ準備後に行う（[ステップ3](#3-カメラ準備後に監視を有効にする)）。

同一オリジンを共用する場合は、既存Webサービスの信頼条件を確認するまで私的画像を扱わない。

## 1. サーバーを起動する

Linuxサーバー（Oracle A1など）にSSH接続する。Docker Engine、Docker Compose、Git、Nginx、有効なHTTPS証明書を準備済みとする。Nginx以外を使う場合は対応するプロキシ設定を行う。

### 1-1. アプリと認証情報を準備する

```bash
git clone https://github.com/bleach31/mailbox-monitor.git
cd mailbox-monitor/deploy
sudo docker compose version
sudo ss -ltnp | grep -E ':(18080|18081)\b' || true
umask 077
cp -n .env.example .env
chmod 600 .env
openssl rand -hex 32
openssl rand -hex 32
nano .env
```

既にインストール済みなら再clone・秘密情報の再生成は不要。初回のみ、表示された2つの乱数を以下に入力する。例示ドメインは自分のHTTPSホスト名に置き換える。

```dotenv
DEVICE_TOKEN=1つ目の乱数
VIEWER_PASSWORD=2つ目の乱数
VIEWER_USER=viewer
PUBLIC_ORIGIN=https://mailbox.example.invalid
```

PUBLIC_ORIGINに末尾のスラッシュや /mailbox/ は付けない。この値からWeb UIのURLと通知のクリック先が自動的に決まる。DEVICE_TOKENは後でカメラ設定に使用する。秘密情報を公開しない。

### 1-2. 通知も使う場合（任意）

通知が不要ならこの項目を飛ばす。既存の非公開ntfyがある場合は新規起動不要。

新設する場合は [ntfyの準備](ntfy/README.md) に従い、起動・HTTPS接続・ユーザー作成・スマホの購読まで済ませる。送信用ユーザーを作った後、トークンは以下で発行する（deploy/から実行）。

```bash
cd ntfy
sudo docker compose -p mailbox-ntfy exec ntfy ntfy token add mailbox-publisher
cd ..
nano .env
```

出力された送信用トークンをコピーして、次の2項目を追加する（ntfyを新設した場合は、その専用ホスト名を使用）。URLはntfyサーバーのトピックURLであり、MailboxのURLとは別物。既存ntfyを使う場合はその管理者が発行した送信用トークンを使用する。

```dotenv
NTFY_URL=https://ntfy.example.invalid/mailbox-events
NTFY_TOKEN=ここに発行されたトークン
```

DASHBOARD_URLの入力は不要。旧版から更新する場合は既存のDASHBOARD_URL行を削除してよい（新コードでは参照しない）。MONITOR_START_SLOTはカメラの準備が完了するまで未設定にする。認識校正・電池残量設定も初回は不要。

### 1-3. 起動する

```bash
sudo docker compose -p mailbox-monitor up -d --build
sudo docker compose -p mailbox-monitor ps
curl -i http://127.0.0.1:18080/mailbox/
```

**成功条件：** コンテナが稼働中で、curlが303と Location: /mailbox/login を返す。まだ外部には直接公開されない。

## 2. HTTPSでアクセスする

### 2-1. 既存のNginx設定を調べる

専用HTTPSホスト名を推奨する。同じオリジンの別パスはブラウザー上で隔離されない。共用するなら全サービスの信頼条件を確認するまで個人情報を含まない試験画像だけを使用する。

```bash
sudo nginx -T
```

出力から対象ホスト名に対応するHTTPS（listen 443 ssl）の設定ファイルを特定する。以下はUbuntu/Debian系のNginxで、証明書とHTTPS仮想ホストが既に設定されている場合。

### 2-2. 設定ファイルを追加する

deploy/で以下を実行。SITEは実際の設定ファイルに置き換える。既にMailboxの設定を追加している場合は重複登録せず、既存ファイルを比較してバックアップしてから更新する。

```bash
SITE=/etc/nginx/sites-enabled/example-site
sudo cp -L "$SITE" "/etc/nginx/mailbox-site.bak-$(date +%Y%m%d-%H%M%S)"
sudo install -m 0644 reverse-proxy/nginx.example.conf /etc/nginx/conf.d/mailbox-limits.conf
sudo install -m 0644 reverse-proxy/mailbox-location.conf /etc/nginx/mailbox-location.conf
sudo nano "$SITE"
```

HTTPS側の server { } の内側に次の1行だけを追加する。既存のlocationや証明書は変更しない。

```nginx
include /etc/nginx/mailbox-location.conf;
```

保存して閉じ、以下を実行。

```bash
sudo nginx -t && sudo systemctl reload nginx
```

設定検査に失敗した場合はreloadしない。追加したincludeと設定ファイルを戻して再検査する。18080/18081の外部開放は不要。既存のHTTPリダイレクトや証明書更新経路は維持する。

### 2-3. ログインを確認する

スマホやPCで `PUBLIC_ORIGIN + /mailbox/` を開き、.envのVIEWER_USER（既定値viewer）とVIEWER_PASSWORDでログインする。ログアウト後、再びダッシュボードを開くとログイン画面が表示されること、未認証の画像アクセスが拒否されること、既存サービスが動作することを確認する。

### 試験通知をスマホで確認する

ntfyアプリで購読用ユーザーとトピックを設定した後、deploy/ で実行する。

```bash
sudo docker compose -p mailbox-monitor exec -T mailbox python -m mailbox_monitor.test_notification
```

稼働中のMailboxコンテナから、実運用と同じ送信用トークン・URL・TLS証明書検証で、試験通知を1回送信する。DBや監視状態は変更しない。コマンドの成功はntfyへの送信成功であり、スマホ受信の保証ではない。スマホに「試験通知（監視イベントではありません）」が届き、リンクからWeb UIを開ければ合格。失敗時はコンテナのDNS、外部HTTPS経路、証明書、通知権限、スマホの購読・バックグラウンド設定を確認する。TLS検証を無効化しない。通知不要なら省略する。

### ログインできない場合

| 症状 | 確認すること |
|---|---|
| 502 Bad Gateway | コンテナの稼働と18080の待ち受け |
| 403 invalid origin | PUBLIC_ORIGINとブラウザーのURL、Referrer-Policy |
| 401 authentication failed | 閲覧用ユーザー名・パスワード |
| service "mailbox" is not running | Composeプロジェクト名（mailbox-monitor） |

```bash
grep '^PUBLIC_ORIGIN=' .env
sudo docker compose -p mailbox-monitor exec mailbox printenv PUBLIC_ORIGIN
# 以下のURLは実際のURLに置き換える
curl -sS -D - -o /dev/null https://mailbox.example.invalid/mailbox/login
```

Referrer-Policyはsame-originが正常。旧版のno-referrerではブラウザーのフォームPOSTのOriginがnullになり得る。Origin検証は無効化せず、修正版をビルドする。コードや.env変更を反映する場合（未校正のみ。校正済みなら下記の校正維持コマンドを使用）：

```bash
sudo docker compose -p mailbox-monitor up -d --build --force-recreate mailbox
```

## 3. カメラ準備後に監視を有効にする

カメラから実際に写真が届くことを確認してから、deploy/.envを編集する。通知設定済みなら再入力は不要。校正済みの場合、下の起動コマンドの代わりに[校正済み環境の更新・再作成](#校正済み環境の更新再作成)の2ファイル指定を使用する。

```bash
nano .env
```

```dotenv
# 例。これから迎える実際の撮影予定枠に変更
MONITOR_START_SLOT=2026-12-16T08:00:00+09:00
```

```bash
sudo docker compose -p mailbox-monitor up -d
sudo docker compose -p mailbox-monitor ps
```

監視開始時刻は一度DBに記録されると環境変数だけでは変更できない。認識と電池残量は[校正手順](../docs/calibration.md)を参照。

## 4. 日常の管理・停止

### 校正済み環境の更新・再作成

校正済みの場合は、以下のように **毎回2つのComposeファイルを指定**する。通常の `up`、環境変数変更、再作成、更新、ロールバックに共通。校正済みコンテナにベースファイルだけで `up` を実行するとマウントが失われる。対話式セットアップは追加Composeファイル付き環境の自動更新を拒否するので、こちらの手順を使う。

```bash
# deploy/ で実行（更新時は事前にDB・校正データをバックアップ）
sudo docker compose -p mailbox-monitor -f compose.yaml -f calibration.compose.yaml up -d --build
sudo docker compose -p mailbox-monitor -f compose.yaml -f calibration.compose.yaml exec -T mailbox python -c 'import os; from mailbox_monitor.detector import load_detector; d=load_detector(os.environ["CALIBRATION_DIR"]); assert d.revision.startswith("reference-v1:"); print(d.revision)'
```

.env変更・強制再作成でも同じ2ファイルを指定する。停止済みの既存コンテナを単に再開する場合は `start` を使えば再作成しない。

| 操作 | コマンド（deploy/内） |
|---|---|
| 状態確認 | `sudo docker compose -p mailbox-monitor ps` |
| ログ確認 | `sudo docker compose -p mailbox-monitor logs --tail=100 mailbox` |
| 停止 | `sudo docker compose -p mailbox-monitor stop` |
| 再開（停止済みコンテナ） | `sudo docker compose -p mailbox-monitor start` |

更新前にバックアップし、使用するコミットとCI結果を確認する。通信途絶の取消状態を保持するDBスキーマv2への更新後は、v1のアプリにそのDBを接続できない。旧版へのロールバックには互換性のある更新前バックアップが必要。未校正の更新はベースCompose、校正済みの更新は上記2ファイル指定を使用する。

<details>
<summary>運用者向け：安全性・バックアップ・ロールバック</summary>

Nginxの設定断片はパスを保持して127.0.0.1:18080へ転送し、ログイン4 KiB、撮影512 KiB、レート・同時接続・本文待ち時間を制限する。Originヘッダーは書き換えない。CDNの背後では信頼済みプロキシに限り接続元IPの扱いを別途設定する。TLS、認証、非rootボリューム権限、バックアップ、対象アーキテクチャのビルドを検証する。別オリジンまたは共用サービスの信頼条件が未解決なら私的画像を公開しない。

PUBLIC_ORIGINに外部HTTPSオリジンを指定する。サーバー側の不透明なセッション、12時間の有効期限、Secure/HttpOnly/SameSite=Strict Cookie、厳格なOrigin検証を採用する。侵害が疑われる場合はアプリを停止し、viewer_sessionの行を削除、認証情報を更新して再起動する。認証情報の変更で既存セッションを失効する。

backup.pyのSQLiteバックアップAPIで整合したバックアップを取得し、アクセス制限・外部保管時の暗号化・保持期限を設定する。別のステージングボリュームで復元を検証し、スキーマ更新前にはバックアップする。古いDBの復元時は閲覧認証情報を変更して過去のセッション再利用を防ぐ。

承認済み校正データは `sudo docker compose -p mailbox-monitor -f compose.yaml -f calibration.compose.yaml up -d` で読み取り専用マウントする。calibration/は非公開。

ロールバックはMailboxだけを停止し、以前の確認済みイメージと互換DBを復元する。未確認の新スキーマに古いコードを接続しない。Nginx設定はバックアップから復元して構文検査後にreloadする。データのある環境でcompose down -vを使用しない。既存サービスを再確認する。

スキーマ初期化はトランザクション内で行い、未対応の新スキーマは起動拒否する。サーバー同時処理上限は32。プロキシ側の制限も必要。

</details>
