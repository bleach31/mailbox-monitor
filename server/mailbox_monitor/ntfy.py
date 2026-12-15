"""Notification transport adapter; never follows redirects with a credential."""
import urllib.request
from urllib.parse import urlsplit

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def notifier(url, token, dashboard):
    if urlsplit(url).scheme != "https" or not token or urlsplit(dashboard).scheme != "https":
        raise ValueError("HTTPS ntfy and dashboard URLs and token required")
    opener = urllib.request.build_opener(NoRedirect)
    messages = {"arrival":"郵便物を検知しました","addition":"追加投函の可能性があります",
                "unknown":"郵便物を判定できません","offline":"定期撮影が2回連続で未着です",
                "recovered":"通信が復帰しました","low_battery":"電池電圧または残量が低下しました。充電してください。",
                "test":"試験通知（監視イベントではありません）"}
    def send(item):
        message=messages.get(item["event"],item["event"])
        request = urllib.request.Request(url, data=(message + "\n" + item["slot"]).encode("utf-8"),
            headers={"Authorization": "Bearer " + token, "Title": "Mailbox Monitor", "Click": dashboard,
                     "Priority": "high" if item["event"] in {"offline","low_battery"} else "default"},
            method="POST")
        with opener.open(request, timeout=10) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError("notification failed")
    return send

