# ntfy通知の導入手順

[初回導入ガイド](../../docs/getting-started.md)

```mermaid
flowchart LR
 B["Mailboxサーバー"] -->|"送信用トークン<br/>書き込みのみ"| T["非公開<br/>mailbox-events"]
 T -->|"購読用ユーザー<br/>読み取りのみ"| U["スマホのntfy"]
 X["未認証利用者"] -.拒否.-> T
```

通常は[対話式セットアップ](../README.md#推奨対話式セットアップ)で通知を選ぶだけでよい。同一ホストのルートが明示的に404の場合は追加DNS・証明書不要。以下は手動設定用。既存の非公開ntfyを使う場合は新規コンテナの起動を省略し、専用トピック・権限を設定する。

## 1. Linuxサーバーにntfyを起動

実行場所はリポジトリの deploy/ntfy/。UID/GID 10001の初期設定を使用する場合：

```bash
sudo install -d -m 0700 -o 10001 -g 10001 data
umask 077
cp -n .env.example .env
chmod 600 .env
nano .env
```

NTFY_BASE_URLに実際の専用HTTPSオリジンを設定する。次に起動する。

```bash
sudo docker compose -p mailbox-ntfy up -d
sudo docker compose -p mailbox-ntfy ps
curl -fsS http://127.0.0.1:18081/v1/health
```

専用ホスト名と有効な証明書を用意し、対象のHTTPS serverブロックに [ntfy用設定](../reverse-proxy/ntfy-location.conf) の内容を追加する。既存location / があれば重複させず置き換える。sudo nginx -t && sudo systemctl reload nginx で反映する。

## 2. 権限を設定する

```bash
sudo docker compose -p mailbox-ntfy exec ntfy ntfy user add mailbox-publisher
sudo docker compose -p mailbox-ntfy exec ntfy ntfy user add mailbox-reader
sudo docker compose -p mailbox-ntfy exec ntfy ntfy access mailbox-publisher mailbox-events wo
sudo docker compose -p mailbox-ntfy exec ntfy ntfy access mailbox-reader mailbox-events ro
```

送信用トークンの発行は[Mailboxのサーバー導入手順](../README.md#1-2-通知も使う場合任意)で行う。発行は1回でよい。

## 3. スマホで受信確認

ntfyアプリの購読画面でカスタムサーバーURLを指定し、mailbox-readerでログイン、mailbox-eventsを購読する。アプリの版により表示名は異なる。

サーバーまたはPCで次を実行（実URLへ変更。curlがパスワードを対話入力する）：

```bash
curl -u mailbox-publisher -d 'Mailbox 通知テスト' https://ntfy.example.invalid/mailbox-events
```

**成功条件：** スマホに試験通知が届く。Mailbox起動・設定反映後は、さらに[実際のMailboxコンテナからの試験通知](../README.md#試験通知をスマホで確認する)を実行し、受信を確認する。匿名の送信・購読、購読者の送信、送信者の購読は拒否されることを確認。確認後、[Mailbox側の設定](../README.md#1-2-通知も使う場合任意)へ進む。

<details>
<summary>詳細：公開前確認、権限、バックアップ</summary>

参考：[設定](https://docs.ntfy.sh/config/)、[インストール](https://docs.ntfy.sh/install/)。確認済みリリースを固定する。初期候補はv2.38.4（本番公開前にARM64マニフェスト・脆弱性を確認）。Mailboxのサブパスではなく別のHTTPSオリジンを使う。既存の非公開ntfyがあれば再利用する。

./data をUID/GID 10001、権限0700で作成し、.env.example を .env にコピーして実際の外部HTTPSオリジンを設定する。`sudo docker compose -p mailbox-ntfy up -d` で起動する。ループバック18081のみで待ち受ける。既存プロキシは別途設定し、自動変更しない。WebSocket・ストリーミング接続を維持し、信頼できるプロキシヘッダー、TLS、適切なレート制限を設定する。18081を直接公開しない。

## ユーザー・ACL

独立した非管理者ユーザーとACLを対話式コマンドで作成する。

```sh
sudo docker compose -p mailbox-ntfy exec ntfy ntfy user add mailbox-publisher
sudo docker compose -p mailbox-ntfy exec ntfy ntfy user add mailbox-reader
sudo docker compose -p mailbox-ntfy exec ntfy ntfy access mailbox-publisher mailbox-events wo
sudo docker compose -p mailbox-ntfy exec ntfy ntfy access mailbox-reader mailbox-events ro
```

リリースで構文が変わった場合はCLIヘルプを確認する。送信用トークンは[サーバー導入手順のステップ1](../README.md#1-2-通知も使う場合任意)で発行し、Mailboxサーバーの非公開環境設定だけに保管する。閲覧者はntfyアプリにログインして mailbox-events を購読する。購読者に送信権限を、送信者に購読権限を与えない。デフォルト拒否を必須とし、添付キャッシュを有効にしない。私的な画像・住所を送信しない。

## 受入試験

未認証送信・購読、購読者の送信、送信者の購読を拒否し、送信者から購読者への通知が成功することを確認する。合成テキストのみで試験する。イベント時刻、リンク、復帰通知、通常再送で重複しないことを確認する。プロキシが偽造された転送ヘッダーを除去することを確認する。

Androidではバックグラウンド受信に電池最適化の除外が必要な場合がある。スマホへの配送は別途運用確認する。上流プッシュ中継は無効。iOS追加時は配送・プライバシー条件を見直す。

認証・キャッシュDBを安全にバックアップし、Gitに含めない。ロールバックは独立したComposeプロジェクトのみ停止し、Mailbox・既存サービスには影響させない。

</details>
