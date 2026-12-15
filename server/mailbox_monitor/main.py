"""HTTP presentation and composition root."""
import asyncio
import html
import logging
import os
import urllib.request
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit, parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response, RedirectResponse
from starlette.concurrency import run_in_threadpool
from .application import CaptureService
from .auth import COOKIE, SESSION_TTL, ViewerSessions, same, validate_origin
from .domain import next_slot, slot_key, parse_slot
from .imaging import MAX_BYTES, detect, validate_jpeg
from .storage import Store

log = logging.getLogger(__name__)
PREFIX = "/mailbox"

def create_app(store, device_token, viewer_password, viewer_user="viewer", clock=lambda: datetime.now(timezone.utc), notify=None, public_origin="https://testserver"):
    if min(len(device_token), len(viewer_password)) < 24 or same(device_token, viewer_password):
        raise ValueError("distinct credentials of at least 24 characters required")
    public_origin = validate_origin(public_origin)
    sessions = ViewerSessions(store, viewer_user, viewer_password, clock)
    service = CaptureService(store, validate_jpeg, detect, clock)

    async def worker():
        while True:
            for label, operation in (("monitor", store.monitor), ("retention", store.retain)):
                try:
                    await run_in_threadpool(operation, clock())
                except Exception:
                    log.warning("%s operation failed", label)
            if notify:
                try:
                    item = await run_in_threadpool(store.pending)
                    if item:
                        await run_in_threadpool(notify, item)
                        await run_in_threadpool(store.mark_sent, item["id"])
                except Exception:
                    log.warning("notification operation failed")
            await asyncio.sleep(60)

    @asynccontextmanager
    async def lifespan(_app):
        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    async def viewer(request):
        if not await run_in_threadpool(sessions.valid, request.cookies.get(COOKIE)):
            raise HTTPException(401, "authentication required")

    def require_origin(request):
        # Strict Origin check for browser state-changing operations (including login).
        if request.headers.get("origin") != public_origin:
            raise HTTPException(403, "invalid origin")

    @app.get(PREFIX + "/login")
    async def login_page():
        return HTMLResponse("""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Mailbox Login</title>
<h1>Mailbox Monitor</h1><form action="/mailbox/login" method="post">
<label>ユーザー名 <input name="user" autocomplete="username" required></label><br>
<label>パスワード <input name="password" type="password" autocomplete="current-password" required></label><br>
<button type="submit">ログイン</button></form></html>""")

    @app.post(PREFIX + "/login")
    async def login(request: Request):
        require_origin(request)
        if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
            raise HTTPException(415, "form required")
        data = bytearray()
        try:
            async with asyncio.timeout(5):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > 4096:
                        raise HTTPException(413, "form too large")
                    data.extend(chunk)
            fields = parse_qs(data.decode("utf-8"), max_num_fields=2, strict_parsing=True, errors="strict")
            if set(fields) != {"user", "password"} or any(len(v)!=1 for v in fields.values()):
                raise ValueError("invalid form")
            token = await run_in_threadpool(sessions.login, fields["user"][0], fields["password"][0])
        except TimeoutError:
            raise HTTPException(408, "form deadline exceeded")
        except (ValueError, UnicodeError):
            raise HTTPException(400, "invalid login request")
        if token is None:
            raise HTTPException(401, "authentication failed")
        await run_in_threadpool(sessions.revoke, request.cookies.get(COOKIE))
        response = RedirectResponse(PREFIX + "/", status_code=303)
        response.set_cookie(COOKIE, token, max_age=int(SESSION_TTL.total_seconds()),
                            secure=True, httponly=True, samesite="strict", path=PREFIX+"/")
        return response

    @app.post(PREFIX + "/logout")
    async def logout(request: Request):
        require_origin(request)
        await run_in_threadpool(sessions.revoke, request.cookies.get(COOKIE))
        response = RedirectResponse(PREFIX + "/login", status_code=303)
        response.delete_cookie(COOKIE, path=PREFIX+"/", secure=True, httponly=True, samesite="strict")
        return response

    @app.post(PREFIX + "/api/v1/captures")
    async def capture(request: Request):
        if not same(request.headers.get("authorization", ""), "Bearer " + device_token):
            raise HTTPException(401, "authentication required")
        if request.headers.get("content-type", "").split(";")[0].lower() != "image/jpeg":
            raise HTTPException(415, "JPEG required")
        data = bytearray()
        try:
            async with asyncio.timeout(10):
                async for chunk in request.stream():
                    if len(data) + len(chunk) > MAX_BYTES:
                        raise HTTPException(413, "image too large")
                    data.extend(chunk)
        except TimeoutError:
            raise HTTPException(408, "upload deadline exceeded")
        def optional_int(name, lo, hi):
            value = request.headers.get(name)
            if value is None:
                return None
            n = int(value)
            if not lo <= n <= hi:
                raise ValueError("invalid metadata")
            return n
        try:
            result = await run_in_threadpool(service.receive, request.headers.get("x-capture-slot", ""),
                bytes(data), optional_int("x-battery-mv", 0, 6000), optional_int("x-rssi", -127, 0))
        except (ValueError, OverflowError):
            raise HTTPException(422, "invalid capture")
        if result in {"conflict", "stale"}:
            raise HTTPException(409, "slot already contains different image")
        return {"status": result}

    @app.get(PREFIX + "/")
    async def dashboard(request: Request):
        if not await run_in_threadpool(sessions.valid, request.cookies.get(COOKIE)):
            return RedirectResponse(PREFIX + "/login", status_code=303)
        state, rows = await run_in_threadpool(store.snapshot)
        e = lambda value: html.escape(str(value if value is not None else "—"))
        latest = rows[0] if rows else None
        image = f'<img alt="Latest capture" src="{PREFIX}/images/{quote(latest["slot"], safe="")}">' if latest and latest["has_image"] else "<p>No image</p>"
        history = "".join(f'<li>{e(r["slot"])} — {e(r["occupancy"])} ' +
            (f'<a href="{PREFIX}/images/{quote(r["slot"], safe="")}">image</a>' if r["has_image"] else "") + "</li>" for r in rows)
        return HTMLResponse(f"""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Mailbox Monitor</title>
<style>body{{font:16px system-ui;max-width:720px;margin:2rem auto;padding:0 1rem}}img{{max-width:100%;height:auto}}li{{margin:.5rem 0}}</style>
<h1>Mailbox Monitor</h1><form action="/mailbox/logout" method="post"><button>ログアウト</button></form><p>状態: {e(state['occupancy'])} / 通信: {e(state['health'])}</p>
<p>最終正常判定: {e(state['last_known'])} / 次回: {e(slot_key(next_slot(clock())))}</p>
{image}<p>最終撮影: {e(latest['slot'] if latest else None)} / 電圧 mV: {e(latest['battery'] if latest else None)} / RSSI: {e(latest['rssi'] if latest else None)}</p>
<h2>撮影履歴</h2><ul>{history}</ul></html>""")

    @app.get(PREFIX + "/images/{key}")
    async def get_image(request: Request, key: str):
        await viewer(request)
        data = await run_in_threadpool(store.image, key, clock())
        if data is None:
            raise HTTPException(404, "not found")
        return Response(data, media_type="image/jpeg")
    return app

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

def from_env():
    clock = lambda: datetime.now(timezone.utc)
    token, password = os.environ["DEVICE_TOKEN"], os.environ["VIEWER_PASSWORD"]
    url = os.environ.get("NTFY_URL")
    send = notifier(url, os.environ["NTFY_TOKEN"], os.environ["DASHBOARD_URL"]) if url else None
    path = Path(os.environ.get("DB_PATH", "/data/mailbox.sqlite"))
    activation = os.environ.get("MONITOR_START_SLOT")
    start = parse_slot(activation) if activation else None
    return create_app(Store(path, start), token, password, os.environ.get("VIEWER_USER", "viewer"), clock, send,
                      public_origin=os.environ["PUBLIC_ORIGIN"])
