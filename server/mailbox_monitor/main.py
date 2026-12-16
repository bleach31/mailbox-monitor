"""HTTP presentation and composition root."""
import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response, RedirectResponse
from starlette.concurrency import run_in_threadpool
from .application import CaptureService
from .delivery import deliver_one
from .auth import COOKIE, SESSION_TTL, ViewerSessions, same, validate_origin
from .domain import parse_slot
from .imaging import MAX_BYTES, validate_jpeg, brighten_jpeg
from .detector import UncalibratedDetector, load_detector
from .battery import load_curve
from .storage import Store, StaleReference
from .ntfy import notifier
from .dashboard import render_dashboard, render_login, render_settings_error

log = logging.getLogger(__name__)
PREFIX = "/mailbox"

def create_app(store, device_token, viewer_password, viewer_user="viewer", clock=lambda: datetime.now(timezone.utc), notify=None, public_origin="https://testserver", detector=None):
    if min(len(device_token), len(viewer_password)) < 24 or same(device_token, viewer_password):
        raise ValueError("distinct credentials of at least 24 characters required")
    public_origin = validate_origin(public_origin)
    sessions = ViewerSessions(store, viewer_user, viewer_password, clock)
    detector = detector or UncalibratedDetector()
    service = CaptureService(store, validate_jpeg, detector, clock)
    observation_enabled = isinstance(detector, UncalibratedDetector)

    async def maintenance():
        while True:
            for label, operation in (("monitor", store.monitor), ("retention", store.retain)):
                try:
                    await run_in_threadpool(operation, clock())
                except Exception:
                    log.warning("%s operation failed", label)
            await asyncio.sleep(60)

    async def delivery():
        while True:
            try:
                await run_in_threadpool(deliver_one, store, notify, clock)
            except Exception:
                log.warning("notification operation failed")
            await asyncio.sleep(15)

    @asynccontextmanager
    async def lifespan(_app):
        tasks = [asyncio.create_task(maintenance())]
        if notify:
            tasks.append(asyncio.create_task(delivery()))
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan, redirect_slashes=False)

    @app.get(PREFIX, include_in_schema=False)
    async def mailbox_root():
        return RedirectResponse(PREFIX + "/", status_code=308)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        # no-referrer can make a native browser POST send Origin: null.
        # same-origin preserves same-origin form POSTs without cross-origin referrers.
        response.headers["Referrer-Policy"] = "same-origin"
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
        return HTMLResponse(render_login())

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
            return HTMLResponse(render_login(error=True), status_code=401)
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
            mode = request.headers.get("x-capture-mode", "scheduled")
            raw_slot = request.headers.get("x-capture-slot", "")
            battery, rssi = optional_int("x-battery-mv", 0, 6000), optional_int("x-rssi", -127, 0)
            if mode == "manual" and not raw_slot:
                result = await run_in_threadpool(service.receive_manual, bytes(data), battery, rssi)
            elif mode == "scheduled":
                result = await run_in_threadpool(service.receive, raw_slot, bytes(data), battery, rssi)
            else:
                raise ValueError("invalid capture mode")
        except (ValueError, OverflowError):
            raise HTTPException(422, "invalid capture")
        if result in {"conflict", "stale"}:
            raise HTTPException(409, "slot already contains different image")
        return {"status": result}

    @app.get(PREFIX + "/")
    async def dashboard(request: Request):
        if not await run_in_threadpool(sessions.valid, request.cookies.get(COOKIE)):
            return RedirectResponse(PREFIX + "/login", status_code=303)
        try:
            page = int(request.query_params.get("page", "1"))
            if not 1 <= page <= 100:
                raise ValueError
        except ValueError:
            raise HTTPException(400, "invalid page")
        now = clock()
        state, latest, today, rows, more = await run_in_threadpool(store.dashboard, now, page)
        manual = await run_in_threadpool(store.latest_manual, now)
        return HTMLResponse(render_dashboard(state, latest, today, rows, more, now, page,
                                             store.battery_curve.estimate(latest["battery"]) if latest and store.battery_curve else None, manual=manual, observation_enabled=observation_enabled, notification_configured=bool(notify)))

    @app.post(PREFIX + "/monitor/{mode}")
    async def monitor_setting(request: Request, mode: str):
        await viewer(request)
        require_origin(request)
        if mode not in {"start","stop"}:
            raise HTTPException(404,"unknown mode")
        await run_in_threadpool(store.configure_monitor,mode=="start",clock)
        return RedirectResponse(PREFIX+"/#settings",status_code=303)

    @app.post(PREFIX + "/notifications/test")
    async def test_notification(request: Request):
        await viewer(request)
        require_origin(request)
        if not notify:
            raise HTTPException(409,"ntfy not configured")
        try:
            await run_in_threadpool(store.queue_test,clock)
        except ValueError:
            return HTMLResponse(render_settings_error("試験通知は60秒に1回送信できます。"),status_code=429)
        return RedirectResponse(PREFIX+"/#notifications",status_code=303)

    async def reference_form(request, max_fields):
        if request.headers.get("content-type","").split(";")[0]!="application/x-www-form-urlencoded":
            raise HTTPException(415,"form required")
        data=bytearray()
        try:
            async with asyncio.timeout(5):
                async for chunk in request.stream():
                    if len(data)+len(chunk)>512:
                        raise HTTPException(413,"form too large")
                    data.extend(chunk)
            fields=parse_qs(data.decode("utf-8"),max_num_fields=max_fields,strict_parsing=True)
            if any(len(v)!=1 for v in fields.values()) or "revision" not in fields:
                raise ValueError("invalid form")
            flat={k:v[0] for k,v in fields.items()}
            return flat.pop("revision"),flat
        except TimeoutError:
            raise HTTPException(408,"form deadline exceeded")

    def stale_response():
        return HTMLResponse(render_settings_error("別の画面で基準画像または設定が変更されました。最新画面から操作してください。"),status_code=409)

    @app.post(PREFIX + "/reference/roi")
    async def set_roi(request: Request):
        await viewer(request)
        require_origin(request)
        if not observation_enabled:
            raise HTTPException(409,"legacy calibrated detector enabled")
        try:
            revision,fields=await reference_form(request,5)
            names=("left","top","right","bottom")
            if set(fields)!=set(names):
                raise ValueError("invalid ROI")
            roi=tuple(int(fields[k]) for k in names)
            await run_in_threadpool(store.configure_roi,roi,revision)
        except StaleReference:
            return stale_response()
        except (ValueError,UnicodeError,OverflowError):
            return HTMLResponse(render_settings_error("範囲は0〜100%で幅・高さ各10%以上、明暗差のある範囲を指定してください。"),status_code=422)
        return RedirectResponse(PREFIX+"/#reference",status_code=303)

    @app.post(PREFIX + "/reference/set/{key}")
    async def set_reference(request: Request, key: str):
        await viewer(request)
        require_origin(request)
        if not observation_enabled:
            raise HTTPException(409, "legacy calibrated detector enabled")
        try:
            revision,fields=await reference_form(request,2)
            if fields!={"confirm":"yes"}:
                raise ValueError("confirmation required")
            parse_slot(key)
            await run_in_threadpool(store.set_empty_reference, key, clock,revision)
        except StaleReference:
            return stale_response()
        except (ValueError,UnicodeError):
            return HTMLResponse(render_settings_error("写真が保存期間外、または暗すぎる・明暗差が小さいため基準画像にできません。"),status_code=422)
        return RedirectResponse(PREFIX + "/", status_code=303)

    @app.post(PREFIX + "/reference/notification")
    async def configure_reference_notification(request: Request):
        await viewer(request)
        require_origin(request)
        if not observation_enabled:
            raise HTTPException(409, "legacy calibrated detector enabled")
        try:
            revision,fields=await reference_form(request,3)
            if fields == {"mode":"off"}:
                threshold = None
            elif set(fields)=={"mode","threshold"} and fields["mode"]=="on":
                threshold=float(fields["threshold"])
            else:
                raise ValueError("invalid form")
            await run_in_threadpool(store.configure_difference,threshold,revision)
        except StaleReference:
            return stale_response()
        except (ValueError, UnicodeError, OverflowError):
            return HTMLResponse(render_settings_error("基準画像を登録し、0.1〜100%の閾値を入力してください。"),status_code=422)
        return RedirectResponse(PREFIX + "/", status_code=303)

    @app.post(PREFIX + "/reference/clear")
    async def clear_reference(request: Request):
        await viewer(request)
        require_origin(request)
        if not observation_enabled:
            raise HTTPException(409, "legacy calibrated detector enabled")
        try:
            revision,fields=await reference_form(request,2)
            if fields!={"confirm":"yes"}:
                raise ValueError("confirmation required")
            await run_in_threadpool(store.clear_empty_reference,revision)
        except StaleReference:
            return stale_response()
        except (ValueError,UnicodeError):
            return HTMLResponse(render_settings_error("解除の確認が必要です。"),status_code=422)
        return RedirectResponse(PREFIX + "/", status_code=303)

    @app.get(PREFIX + "/images/{key}")
    async def get_image(request: Request, key: str):
        await viewer(request)
        if request.query_params.get("view")=="difference":
            if not observation_enabled:
                raise HTTPException(404,"difference unavailable")
            data=await run_in_threadpool(store.difference_view,key,clock())
            if data is None:
                raise HTTPException(404,"difference unavailable")
            return Response(data,media_type="image/png")
        data = await run_in_threadpool(store.image, key, clock())
        if data is None:
            raise HTTPException(404, "not found")
        if request.query_params.get("view") == "bright":
            data = await run_in_threadpool(brighten_jpeg, data)
        return Response(data, media_type="image/jpeg")
    return app

def from_env():
    clock = lambda: datetime.now(timezone.utc)
    token, password = os.environ["DEVICE_TOKEN"], os.environ["VIEWER_PASSWORD"]
    public_origin = validate_origin(os.environ["PUBLIC_ORIGIN"])
    url = os.environ.get("NTFY_URL")
    send = notifier(url, os.environ["NTFY_TOKEN"], public_origin + PREFIX + "/") if url else None
    path = Path(os.environ.get("DB_PATH", "/data/mailbox.sqlite"))
    activation = os.environ.get("MONITOR_START_SLOT")
    start = parse_slot(activation) if activation else None
    return create_app(Store(path, start, load_curve(os.environ.get("BATTERY_CURVE"))), token, password, os.environ.get("VIEWER_USER", "viewer"), clock, send,
                      public_origin=public_origin, detector=load_detector(os.environ.get("CALIBRATION_DIR")))
