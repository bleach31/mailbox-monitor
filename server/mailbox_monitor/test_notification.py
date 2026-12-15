"""Send one labelled test using the deployed container's real notification route."""
import os
from datetime import datetime, timezone
from .auth import validate_origin
from .domain import slot_key
from .ntfy import notifier

def send_test(env, clock=lambda: datetime.now(timezone.utc)):
    origin = validate_origin(env["PUBLIC_ORIGIN"])
    send = notifier(env["NTFY_URL"], env["NTFY_TOKEN"], origin + "/mailbox/")
    send({"event": "test", "slot": slot_key(clock())})

def main():
    try:
        send_test(os.environ)
    except Exception:
        # Avoid leaking the destination, credentials or response body.
        raise SystemExit("試験通知の送信失敗。通知設定・コンテナからのDNS/HTTPS接続を確認してください。")
    print("試験通知を送信しました。スマホで受信できたことを確認してください。")

if __name__ == "__main__":
    main()
