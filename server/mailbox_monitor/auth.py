"""Viewer sessions; opaque bearer cookies with server-side revocation."""
import hashlib
import hmac
import secrets
from datetime import timedelta
from urllib.parse import urlsplit

COOKIE = "__Secure-mailbox_session"
SESSION_TTL = timedelta(hours=12)

def same(a, b):
    return hmac.compare_digest(a.encode(), b.encode())

def validate_origin(value):
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.password is not None or url.path or url.query or url.fragment):
        raise ValueError("PUBLIC_ORIGIN must be an HTTPS origin without a path")
    return value

def digest(token, key):
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()

class ViewerSessions:
    def __init__(self, store, user, password, clock):
        self.store, self.user, self.password, self.clock = store, user, password, clock
        # Changing viewer credentials also invalidates previous session cookies.
        # Length-delimited credentials avoid ambiguous concatenation.
        self.key = hashlib.sha256((str(len(user))+":"+user+password).encode()).digest()
        self.fingerprint = hmac.new(self.key,b"mailbox-viewer-generation-v1",hashlib.sha256).hexdigest()
        self.store.configure_viewer(self.fingerprint)

    def login(self, user, password):
        if not (same(user, self.user) & same(password, self.password)):
            return None
        token = secrets.token_urlsafe(32)
        now = self.clock()
        self.store.create_session(digest(token, self.key), now, now + SESSION_TTL, self.fingerprint)
        return token

    def valid(self, token):
        return bool(token and len(token) == 43 and token.isascii() and
                    self.store.session_valid(digest(token, self.key), self.clock(), self.fingerprint))

    def revoke(self, token):
        if token and len(token) == 43 and token.isascii():
            self.store.revoke_session(digest(token, self.key))
