# ntfy通知

通常は [セットアップ](../README.md#セットアップ) で通知を y にするだけ。Web画面と同じユーザー名・パスワードでスマホから購読し、[試験通知](../README.md#試験通知をスマホで確認する) を確認する。

## 既存のntfyを使う場合

非公開トピック、送信専用トークン、購読用アカウントを用意する。deploy/.env に設定する。

```dotenv
NTFY_URL=https://ntfy.example.invalid/mailbox-events
NTFY_TOKEN=送信用トークン
```

[更新手順](../README.md#更新) で反映し、スマホで購読する。トークンはスマホに登録しない。
