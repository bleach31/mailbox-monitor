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
    def send(item):
        request = urllib.request.Request(url, data=(item["event"] + " " + item["slot"]).encode(),
            headers={"Authorization": "Bearer " + token, "Title": "Mailbox Monitor", "Click": dashboard},
            method="POST")
        with opener.open(request, timeout=10) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError("notification failed")
    return send

