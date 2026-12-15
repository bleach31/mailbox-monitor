# ntfy通知の導入手順

[初回導入ガイド](../../docs/getting-started.md)

```mermaid
flowchart LR
 B["Mailboxサーバー"] -->|"送信用トークン<br/>書き込みのみ"| T["非公開<br/>mailbox-events"]
 T -->|"購読用ユーザー<br/>読み取りのみ"| U["スマホのntfy"]
 X["未認証利用者"] -.拒否.-> T
```

**対話式で通知を設定できた場合は [スマホで試験通知を受け取る](../README.md#試験通知をスマホで確認する) だけ。** このページでの再設定やトークンの再発行は不要。

| 構成 | 進む先 |
|---|---|
| Mailboxと同じHTTPSホストで新設 | [対話式セットアップ](../README.md#推奨対話式セットアップ)。`location / { return 404; }` が明示され、他の経路と競合しない場合だけ |
| 既存の非公開ntfyを使う | [送信先の設定](../README.md#1-2-通知も使う場合任意)。既存サービス・Nginxを変更しない |
| 別のHTTPSホストに手動で新設 | 下の手順1から。既存サービスが使う `/` は置き換えない |

## 1. Linuxサーバーにntfyを起動

実行場所はリポジトリの deploy/ntfy/。UID/GID 10001の初期設定を使用する場合：

```bash
sudo install -d -m 0700 -o 10001 -g 10001 data
umask 077
cp -n .env.example .env
chmod 600 .env
nano .env
```

`NTFY_BASE_URL` は専用HTTPSホストのURL（例 `https://ntfy.example.invalid`）。`/mailbox/` やトピック名を付けない。次に起動する。

```bash
sudo docker compose -p mailbox-ntfy up -d
sudo docker compose -p mailbox-ntfy ps
curl -fsS http://127.0.0.1:18081/v1/health
```

専用ホスト名と有効な証明書を用意し、そのHTTPS serverブロックへ [ntfy用設定](../reverse-proxy/ntfy-location.conf) を追加する。`location /` が既にある場合は作業を止め、未使用のホストを選ぶ。設定を退避し、`sudo nginx -t && sudo systemctl reload nginx` で反映する。18081を外部公開しない。

## 2. 権限を設定する

```bash
sudo docker compose -p mailbox-ntfy exec ntfy ntfy user add mailbox-publisher
sudo docker compose -p mailbox-ntfy exec ntfy ntfy user add mailbox-reader
sudo docker compose -p mailbox-ntfy exec ntfy ntfy access mailbox-publisher mailbox-events wo
sudo docker compose -p mailbox-ntfy exec ntfy ntfy access mailbox-reader mailbox-events ro
```

送信用トークンを1回だけ発行し、安全な場所に保管する。スマホには入力しない。

```bash
sudo docker compose -p mailbox-ntfy exec ntfy ntfy token add mailbox-publisher
```

## 3. スマホで受信確認

ntfyアプリの購読画面でカスタムサーバーURLを指定し、mailbox-readerでログイン、mailbox-eventsを購読する。アプリの版により表示名は異なる。

[Mailbox側の送信先設定](../README.md#1-2-通知も使う場合任意) に戻り、先ほどのトークンとトピック名を含むURLを設定する。Mailbox起動後は [実際のMailboxコンテナから試験通知](../README.md#試験通知をスマホで確認する) を送信する。スマホで受信し、リンクからWeb UIが開ければ成功。

<details>
<summary>詳細：公開前確認、権限、バックアップ</summary>

参考：[設定](https://docs.ntfy.sh/config/)、[インストール](https://docs.ntfy.sh/install/)。確認済みリリースを固定する。初期候補はv2.38.4（本番公開前にARM64マニフェスト・脆弱性を確認）。専用プロキシではWebSocket・ストリーミング接続を維持し、信頼できるプロキシヘッダー、TLS、適切なレート制限を設定する。デフォルト拒否を必須とし、添付キャッシュを有効にしない。私的な画像・住所を送信しない。

## 受入試験

未認証送信・購読、購読者の送信、送信者の購読を拒否し、送信者から購読者への通知が成功することを確認する。合成テキストのみで試験する。イベント時刻、リンク、復帰通知、通常再送で重複しないことを確認する。プロキシが偽造された転送ヘッダーを除去することを確認する。

Androidではバックグラウンド受信に電池最適化の除外が必要な場合がある。スマホへの配送は別途運用確認する。上流プッシュ中継は無効。iOS追加時は配送・プライバシー条件を見直す。

認証・キャッシュDBを安全にバックアップし、Gitに含めない。ロールバックは独立したComposeプロジェクトのみ停止し、Mailbox・既存サービスには影響させない。

</details>
