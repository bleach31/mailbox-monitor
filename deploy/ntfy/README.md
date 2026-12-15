# 非公開ntfy導入（ステージング）

参考：[設定](https://docs.ntfy.sh/config/)、[インストール](https://docs.ntfy.sh/install/)。確認済みリリースを固定する。初期候補はv2.38.4（本番公開前にARM64マニフェスト・脆弱性を確認）。Mailboxのサブパスではなく別のHTTPSオリジンを使う。既存の非公開ntfyがあれば再利用する。

./data をUID/GID 10001、権限0700で作成し、.env.example を .env にコピーして実際の外部HTTPSオリジンを設定する。`docker compose up -d` で起動する。ループバック18081のみで待ち受ける。既存プロキシは別途設定し、自動変更しない。WebSocket・ストリーミング接続を維持し、信頼できるプロキシヘッダー、TLS、適切なレート制限を設定する。18081を直接公開しない。

## ユーザー・ACL

独立した非管理者ユーザーとACLを対話式コマンドで作成する。

```sh
docker compose exec ntfy ntfy user add mailbox-publisher
docker compose exec ntfy ntfy user add mailbox-reader
docker compose exec ntfy ntfy access mailbox-publisher mailbox-events wo
docker compose exec ntfy ntfy access mailbox-reader mailbox-events ro
docker compose exec ntfy ntfy token add mailbox-publisher
```

リリースで構文が変わった場合はCLIヘルプを確認する。送信用トークンはMailboxサーバーの非公開環境設定だけに保管する。閲覧者はntfyアプリにログインして mailbox-events を購読する。購読者に送信権限を、送信者に購読権限を与えない。デフォルト拒否を必須とし、添付キャッシュを有効にしない。私的な画像・住所を送信しない。

## 受入試験

未認証送信・購読、購読者の送信、送信者の購読を拒否し、送信者から購読者への通知が成功することを確認する。合成テキストのみで試験する。イベント時刻、リンク、復帰通知、通常再送で重複しないことを確認する。プロキシが偽造された転送ヘッダーを除去することを確認する。

Androidではバックグラウンド受信に電池最適化の除外が必要な場合がある。スマホへの配送は別途運用確認する。上流プッシュ中継は無効。iOS追加時は配送・プライバシー条件を見直す。

認証・キャッシュDBを安全にバックアップし、Gitに含めない。ロールバックは独立したComposeプロジェクトのみ停止し、Mailbox・Minecraftには影響させない。
