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
                page.get_by_role("button",name="監視を開始").click()
                expect(page.get_by_role("button",name="監視を停止")).to_be_visible()
                page.get_by_role("button",name="監視を停止").click()
                expect(page.get_by_role("button",name="監視を開始")).to_be_visible()
                no_horizontal_overflow()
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
