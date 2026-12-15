# Linuxサーバーの導入・運用

[初回導入ガイド](../docs/getting-started.md)

**どれか1つから始める。** [初回（対話式）](#推奨対話式セットアップ) ｜ [稼働中の更新](#更新前のバックアップ) ｜ [手動設定](#1-サーバーを起動する)

## 推奨：対話式セットアップ

Ubuntu/Debianの既存HTTPSサイトへ `/mailbox/` を追加する。SSH・sudo、Git、Python 3.9以上、Docker Compose v2、Nginx、curl、ss、有効なDNSと証明書が前提。DNSや証明書は新設しない。

| 目的 | 通知の質問への回答 | 必要なもの |
|---|---|---|
| まず写真を見る | **n** | 公開ホスト名、閲覧ユーザー名とパスワード（24文字以上）。既存の `/` は変更しない |
| 同じホストにntfyを新設 | **y** | 上記に加え、ntfy購読用のユーザー名と別パスワード（12文字以上）。既存の `location / { return 404; }` をntfyに置き換えてよい場合のみ |
| 既存の非公開ntfyを使う | **n** で写真を確認してから [既存ntfyの接続](#1-2-通知も使う場合任意) | トピックURLと送信用トークン。設定済みの通知先は再実行時に維持される |

```bash
git clone https://github.com/bleach31/mailbox-monitor.git
cd mailbox-monitor
python3 deploy/setup.py
```

1. 公開ホスト名は候補から選び、`https://` やパスを付けない。Web閲覧とntfy購読は別アカウント。新設時のデバイス用・通知送信用トークンは自動生成される。
2. 差分で **対象ホスト・既存の経路・変更する範囲** を確認して承認する。複数名の `server`、入れ子、未知のinclude、経路競合などで止まったら、既存設定を削除せず [手動設定](#2-httpsでアクセスする) の前に対象ホストを切り分ける。同一ホストの別パス同士はブラウザーで隔離されない。すべてのサービスを同等に信頼できるまでは個人情報のない試験画像だけを扱う。
3. 最後に出るURLから [ログイン確認](#2-3-ログインを確認する) へ。通知ありならスマホで購読後に [試験通知](#試験通知をスマホで確認する) を1回送る。**以下の手動設定は繰り返さない。** [カメラ設定へ戻る](../docs/getting-started.md#3-カメラを設定する)

Nginxの反映・疎通確認で失敗した場合はその変更を復元するが、作成済みの環境設定やコンテナ、DBは残る。再clone・トークン再発行は不要。状態を確認し、同じリポジトリのルートで `python3 deploy/setup.py` を再実行する。**更新時は必ず [バックアップ](#更新前のバックアップ) を先に行う。**

## 1. サーバーを起動する

**手動設定の場合のみ。** Linuxサーバー（Oracle A1など）にSSH接続する。Nginx以外を使う場合は対応するプロキシ設定を行う。既存の手動ntfyデータ・複雑な環境設定・Composeの追加設定がある場合は自動設定を使わない。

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

通知なしなら [起動](#1-3-起動する) へ。設定済みの値は再入力しない。

- **既存の非公開ntfyを使う**：ntfyの新設やNginx変更は不要。専用トピック、送信専用のトークンと購読専用のアカウントを用意する。スマホで既存のサーバーURLと購読用アカウントを指定してトピックを購読する。
- **別ホストで新設する**：[ntfyの手動設定](ntfy/README.md) で発行・購読まで済ませる。トークンは一度だけ発行する。

`deploy/.env` に以下を設定する。`NTFY_URL` は **トピック名まで含める**。ブラウザーの `/mailbox/` やカメラ送信先とは別。秘密情報はGitやチャットに貼らない。

```dotenv
NTFY_URL=https://ntfy.example.invalid/mailbox-events
NTFY_TOKEN=ここに発行された送信用トークン
```

起動済みなら [更新前のバックアップ](#更新前のバックアップ) を先に確認し、変更後に [再作成](#更新方法) → [スマホ受信確認](#試験通知をスマホで確認する) へ。既存のMailbox経路は再設定しない。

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

スマホやPCで `https://ホスト名/mailbox/` を開き、閲覧用のユーザー名（既定値 `viewer`）とパスワードを入力する。ログアウト後は再度ログインが必要なこと、未認証の画像アクセスが拒否されること、既存サービスが動作することを確認する。

**写真のみなら [カメラ設定へ](../docs/getting-started.md#3-カメラを設定する)。** 通知を新設した場合は、最後に表示されたサーバーURL・トピックと自分で決めた購読用の認証情報をntfyアプリに登録する。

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

Referrer-Policyはsame-originが正常。旧版のno-referrerではブラウザーのフォームPOSTのOriginがnullになり得る。Origin検証は無効化せず、修正版をビルドする。更新は [バックアップ](#更新前のバックアップ) → [再作成](#更新方法) の順に行う。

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

### 更新前のバックアップ

**旧版から更新すると初回起動でDBがv2になり、v1のアプリでは開けなくなる。** Nginxの自動復元はDBを元に戻さない。稼働中の版・イメージ・設定・校正データを保管し、次の操作でDBを退避する。作業中のソース変更がある場合は上書きせず先に整理する。

以下は稼働中の標準構成（DBは `/data/mailbox.sqlite`）の場合。`deploy/` で実行する。別のDBパスや停止中の環境ではそのまま実行しない。

```bash
(
  set -eu
  umask 077
  git status --short
  dest=$(mktemp -d "$HOME/mailbox-backup.XXXXXXXX")
  tmp="/tmp/$(basename "$dest").sqlite"
  sudo docker compose -p mailbox-monitor exec -T mailbox python - /data/mailbox.sqlite "$tmp" < backup.py
  sudo docker compose -p mailbox-monitor exec -T mailbox cat "$tmp" > "$dest/mailbox.sqlite"
  python3 - "$dest/mailbox.sqlite" <<'PY'
import pathlib, sqlite3, sys
db = sqlite3.connect(pathlib.Path(sys.argv[1]).as_uri() + "?mode=ro", uri=True)
if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
    raise SystemExit("DB検査失敗")
db.execute("SELECT 1 FROM capture LIMIT 1")
print("DB退避完了:", sys.argv[1], "版:", db.execute("PRAGMA user_version").fetchone()[0])
PY
)
```

「DB退避完了」が出なければ更新を止める。写真・セッションを含むためバックアップは非公開で保管し、別の検証用ボリュームで復元を確認する。`.env`、校正データ、ntfyのDBやNginx設定はこのDBコピーに含まれない。

### 更新方法

使用するコミットとCI結果を確認し、更新済みの `deploy/` で実行する。既存のNginx設定を変更しない通常の更新では対話式セットアップは不要。

- **未校正**：`sudo docker compose -p mailbox-monitor up -d --build mailbox`
- **校正済み**：下の2ファイルを指定する。
- 起動後は [ログイン](#2-3-ログインを確認する)・以前の写真・監視状態を確認。通知ありなら [試験通知](#試験通知をスマホで確認する) も確認する。
- 異常時はMailboxだけを停止し、更新前のイメージ・設定と互換バックアップの組で戻す。新しいDBを上書きしない。セッション再利用を防ぐため閲覧パスワードを変える。Nginxを変更した場合のみバックアップを戻し、構文検査後にreloadする。`down -v` は使わない。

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

<details>
<summary>運用者向け：公開前の安全確認</summary>

Nginxの設定断片はパスを保持して127.0.0.1:18080へ転送し、ログイン4 KiB、撮影512 KiB、レート・同時接続・本文待ち時間を制限する。Originヘッダーは書き換えない。CDNの背後では信頼済みプロキシに限り接続元IPの扱いを別途設定する。TLS、認証、非rootボリューム権限、バックアップ、対象アーキテクチャのビルドを検証する。別オリジンまたは共用サービスの信頼条件が未解決なら私的画像を公開しない。

PUBLIC_ORIGINに外部HTTPSオリジンを指定する。サーバー側の不透明なセッション、12時間の有効期限、Secure/HttpOnly/SameSite=Strict Cookie、厳格なOrigin検証を採用する。侵害が疑われる場合はアプリを停止し、viewer_sessionの行を削除、認証情報を更新して再起動する。認証情報の変更で既存セッションを失効する。

スキーマ初期化はトランザクション内で行い、未対応の新スキーマは起動拒否する。サーバー同時処理上限は32。プロキシ側の制限も必要。

</details>
