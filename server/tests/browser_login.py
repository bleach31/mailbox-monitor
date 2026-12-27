"""Native browser forms over HTTPS: no fabricated Origin header."""
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime,timedelta
from io import BytesIO
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mailbox_monitor.domain import JST,slots,slot_key
from mailbox_monitor.storage import Store
from mailbox_monitor.imaging import validate_jpeg

from playwright.sync_api import expect, sync_playwright


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cert, key = root / "cert.pem", root / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048",
                        "-nodes", "-keyout", str(key), "-out", str(cert),
                        "-days", "1", "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        origin = f"https://localhost:{port}"
        password = secrets.token_hex(32)
        env = {**os.environ, "DEVICE_TOKEN": secrets.token_hex(32),
               "VIEWER_USER": "viewer", "VIEWER_PASSWORD": password,
               "PUBLIC_ORIGIN": origin, "DB_PATH": str(root / "mailbox.sqlite")}
        for name in ("NTFY_URL", "NTFY_TOKEN", "MONITOR_START_SLOT",
                     "CALIBRATION_DIR", "BATTERY_CURVE"):
            env.pop(name, None)
        server = subprocess.Popen([sys.executable, "-m", "uvicorn",
                                   "mailbox_monitor.main:from_env", "--factory",
                                   "--host", "127.0.0.1", "--port", str(port),
                                   "--ssl-certfile", str(cert), "--ssl-keyfile", str(key),
                                   "--no-access-log"], env=env)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("test server stopped")
                try:
                    with urllib.request.urlopen(origin + "/mailbox/login", timeout=1,
                                                context=ssl._create_unverified_context()) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("test server not ready")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                context = browser.new_context(ignore_https_errors=True,viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
                page = context.new_page()
                page.goto(origin + "/mailbox/")
                expect(page).to_have_url(origin + "/mailbox/login")
                assert context.request.get(origin + "/mailbox/images/unknown").status == 401

                def no_horizontal_overflow():
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

                no_horizontal_overflow()
                page.locator('input[name="user"]').fill("viewer")
                page.locator('input[name="password"]').fill("wrong")
                page.get_by_role("button",name="ログイン").click()
                expect(page.get_by_role("alert")).to_be_visible()

                def login():
                    page.locator('input[name="user"]').fill("viewer")
                    page.locator('input[name="password"]').fill(password)
                    with page.expect_response(lambda r: r.url == origin + "/mailbox/login"
                                              and r.request.method == "POST") as pending:
                        page.get_by_role("button", name="ログイン").click()
                    response = pending.value
                    assert response.request.all_headers().get("origin") == origin
                    assert response.status == 303
                    expect(page).to_have_url(origin + "/mailbox/")
                    expect(page.get_by_role("button", name="ログアウト")).to_be_visible()
                    no_horizontal_overflow()

                login()
                expect(page.locator(".occupancy-grid .occupancy-cell")).to_have_count(56)
                expect(page.locator(".delivery-bars .delivery-bar")).to_have_count(8)
                expect(page.get_by_role("heading",name="電池電圧")).to_be_visible()
                assert page.locator(".occupancy-grid .delivery-bars").count() == 0
                page.get_by_role("button",name="監視を開始").click()
                expect(page.get_by_role("button",name="監視を停止")).to_be_visible()
                page.get_by_role("button",name="監視を停止").click()
                expect(page.get_by_role("button",name="監視を開始")).to_be_visible()
                no_horizontal_overflow()
                # Seed an actual asymmetric photograph in the server DB, then
                # exercise native authenticated form submissions on mobile.
                now=datetime.now(JST)
                candidates=[s for d in (now.date()-timedelta(days=1),now.date()) for s in slots(d) if s<=now]
                slot=max(candidates)
                photo=Image.new("RGB",(64,48),(40,5,2))
                photo.paste((100,10,5),(0,0,32,24))
                buf=BytesIO()
                photo.save(buf,"JPEG")
                Store(root/"mailbox.sqlite").ingest(slot,now,"browser-photo",validate_jpeg(buf.getvalue()),4010,-89,"UNKNOWN","detector_not_calibrated")
                page.goto(origin+"/mailbox/")
                latest=page.locator("#latest")
                latest.get_by_text("基準画像に設定",exact=True).click()
                latest.get_by_label("空の郵便受けであることを確認").check()
                latest.get_by_role("button",name="この画像を空の基準画像に設定").click()
                expect(page.get_by_text("基準撮影:",exact=False)).to_be_visible()
                page.get_by_text("判定範囲（ROI）",exact=True).click()
                page.locator('input[name="right"]').fill("90")
                page.get_by_role("button",name="判定範囲を保存").click()
                page.get_by_role("button",name="差分判定・通知を有効化").click()
                expect(page.get_by_text("差分判定有効（試験運用）",exact=False)).to_be_visible()
                latest=page.locator("#latest")
                latest.get_by_text("差分画像を表示",exact=True).click()
                expect(latest.get_by_alt_text("差分画像",exact=True)).to_be_visible()
                page.wait_for_function("document.querySelector(\'#latest img[alt=\"差分画像\"]\').complete && document.querySelector(\'#latest img[alt=\"差分画像\"]\').naturalWidth>0")
                no_horizontal_overflow()
                page.get_by_role("button",name="投函判定・通知を停止").click()
                expect(page.get_by_text("差分判定・投函通知は停止中（差分値の観測のみ）",exact=False)).to_be_visible()
                page.get_by_label("基準画像を解除する").check()
                page.get_by_role("button",name="解除",exact=True).click()
                expect(page.get_by_text("未登録。空の写真を選択してください。")).to_be_visible()
                with page.expect_response(lambda r: r.url == origin + "/mailbox/logout"
                                          and r.request.method == "POST") as pending:
                    page.get_by_role("button", name="ログアウト").click()
                response = pending.value
                assert response.request.all_headers().get("origin") == origin
                assert response.status == 303
                expect(page).to_have_url(origin + "/mailbox/login")
                page.goto(origin + "/mailbox/")
                expect(page).to_have_url(origin + "/mailbox/login")
                assert context.request.get(origin + "/mailbox/images/unknown").status == 401
                login()
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
