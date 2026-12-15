"""Destructive fixture for a disposable GitHub Actions VM only.

Only interactive input is simulated. Nginx, TLS, Docker, SQLite and ntfy
are real. Never run this script on a workstation or production server.
"""
import base64
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("mailbox_setup", Path(__file__).with_name("setup.py"))
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
HOST = "mailbox-ci.test"
ORIGIN = "https://" + HOST
SITE = "/etc/nginx/sites-enabled/mailbox-ci"
AVAILABLE = "/etc/nginx/sites-available/mailbox-ci"
VIEWER = "ci-viewer"
PASSWORD = "ci-only-viewer-password-12345678"
READER = VIEWER
READER_PASSWORD = PASSWORD
DEVICE = "d" * 32
LEGACY = """location = /mailbox { return 301 /mailbox/; }
location = /mailbox/login {
 limit_req zone=mailbox_login burst=5 nodelay;
 limit_req_status 429;
 client_max_body_size 4k;
 client_body_timeout 5s;
 proxy_pass http://127.0.0.1:18080;
}
location = /mailbox/api/v1/captures {
 limit_req zone=mailbox_capture burst=6 nodelay;
 limit_req_status 429;
 client_max_body_size 512k;
 client_body_timeout 10s;
 proxy_pass http://127.0.0.1:18080;
}
location /mailbox/ { client_max_body_size 512k; proxy_pass http://127.0.0.1:18080; }
"""
BASE = """server {
    listen 80;
    server_name mailbox-ci.test;
    location / { return 301 https://$host$request_uri; }
}
server {
    listen 443 ssl default_server;
    server_name mailbox-ci.test;
    ssl_certificate /etc/nginx/mailbox-ci.crt;
    ssl_certificate_key /etc/nginx/mailbox-ci.key;
    location /existing/ { proxy_pass http://127.0.0.1:18082/; }
    location / { return 404; }
}
"""

def write_root(path, text):
    subprocess.run(["sudo", "tee", path], input=text, text=True, stdout=subprocess.DEVNULL, check=True)

def reload():
    setup.run("sudo", "nginx", "-t")
    setup.run("sudo", "systemctl", "reload", "nginx")

def request(path, data=None, headers=None):
    req=urllib.request.Request(ORIGIN+path, data=data, headers=headers or {})
    opener=urllib.request.build_opener(setup.NoRedirect())
    # The installer and migration test also consume the real login rate limit
    # (5 requests/minute, burst 5). Pace only rejected login requests; do not
    # weaken production Nginx limits or retry other unexpected failures.
    for attempt in range(3):
        try:
            with opener.open(req, timeout=10) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as exc:
            result=exc.code, exc.headers, exc.read()
        if path!="/mailbox/login" or result[0]!=429 or attempt==2:
            return result
        print("Login rate limit reached (429); allowing one request slot to replenish",flush=True)
        time.sleep(13)

def existing_ok():
    setup.wait_http(ORIGIN+"/existing/", 200)
    code, _, body=request("/existing/")
    assert code==200 and b"EXISTING SERVICE FIXTURE" in body

def files():
    return setup.dump_files(setup.run("sudo","nginx","-T",capture=True))

def run_setup(*, existing=False, notifications=True, managed=False, expect_stop=None):
    # Exercise actual prompt order and default handling; no mocked system calls.
    answers=[HOST, VIEWER]
    passwords=[]
    if existing:
        answers.append("n")
    else:
        passwords.extend([PASSWORD,PASSWORD])
    if not managed:
        answers.append("y" if notifications else "n")
    answers.append("y")
    with patch("builtins.input",side_effect=answers), patch.object(setup.getpass,"getpass",side_effect=passwords):
        try:
            setup.main()
        except setup.Stop as e:
            if expect_stop is None or expect_stop not in str(e):
                raise
        else:
            assert expect_stop is None, "setup should have refused the fixture"

def login():
    data=urllib.parse.urlencode({"user":VIEWER,"password":PASSWORD}).encode()
    code, h, _=request("/mailbox/login",data,{"Origin":ORIGIN})
    assert code==303, f"login returned {code}"
    cookie=h["Set-Cookie"].split(";",1)[0]
    assert request("/mailbox/",headers={"Cookie":cookie})[0]==200
    return cookie

def auth_tests():
    assert request("/mailbox/")[0]==303
    assert request("/mailbox/images/unknown")[0]==401
    assert request("/mailbox/login",b"user=x&password=y",{"Origin":"null"})[0]==403
    code,headers,_=request("/mailbox/login")
    assert code==200, f"login page returned {code}"
    assert headers["Referrer-Policy"]=="same-origin", "unexpected login Referrer-Policy"
    cookie=login()
    assert request("/mailbox/logout",b"",{"Cookie":cookie,"Origin":ORIGIN})[0]==303
    assert request("/mailbox/",headers={"Cookie":cookie})[0]==303

def notify_tests(values):
    assert values["NTFY_URL"]==ORIGIN+"/mailbox-events"
    pub={"Authorization":"Bearer "+values["NTFY_TOKEN"]}
    sub={"Authorization":"Basic "+base64.b64encode((READER+":"+READER_PASSWORD).encode()).decode()}
    topic="/mailbox-events"
    assert request("/v1/health")[0]==200
    assert request(topic,b"anonymous")[0] in (401,403)
    assert request(topic+"/json?poll=1")[0] in (401,403)
    assert request(topic,b"reader",sub)[0] in (401,403)
    assert request(topic+"/json?poll=1",headers=pub)[0] in (401,403)
    assert request(topic,b"publisher",pub)[0]==200
    code,_,body=request(topic+"/json?poll=1&since=all",headers=sub)
    assert code==200 and b"publisher" in body

def real_container_notification(values):
    # The fixture's DNS/CA exists only on the runner. Explicitly make that
    # synthetic hostname and trusted CA reachable inside the real app container.
    cid=setup.compose("ps","-q","mailbox",capture=True).strip()
    info=json.loads(setup.run("sudo","docker","inspect",cid,capture=True))[0]
    gateway=next(iter(info["NetworkSettings"]["Networks"].values()))["Gateway"]
    # Docker mounts /etc/hosts read-only for a read_only container. In the
    # disposable runner only, add the fixture hostname to Docker's host-side
    # file; keep the application non-root and its filesystem read-only.
    hosts_path=info["HostsPath"]
    assert hosts_path.startswith("/") and hosts_path.endswith("/hosts")
    setup.run("sudo","tee","-a",hosts_path,capture=True,data=f"\n{gateway} {HOST}\n")
    setup.compose("exec","-T","mailbox","python","-c",
                  "import socket,sys; assert socket.gethostbyname(sys.argv[1])==sys.argv[2]",HOST,gateway)
    cert=setup.run("sudo","cat","/etc/nginx/mailbox-ci.crt",capture=True)
    setup.compose("exec","-T","mailbox","sh","-c","cat > /tmp/mailbox-ci-ca.pem",data=cert)
    setup.compose("exec","-T","-e","SSL_CERT_FILE=/tmp/mailbox-ci-ca.pem",
                  "mailbox","python","-m","mailbox_monitor.test_notification")
    sub={"Authorization":"Basic "+base64.b64encode((READER+":"+READER_PASSWORD).encode()).decode()}
    code,_,body=request("/mailbox-events/json?poll=1&since=all",headers=sub)
    messages=[json.loads(line) for line in body.splitlines() if line]
    assert code==200 and any("試験通知" in m.get("message","") and m.get("click")==ORIGIN+"/mailbox/" for m in messages)


def env():
    return setup.read_env(setup.DEPLOY/".env")[1]

def seed_image():
    # Seed a synthetic JPEG into the real persisted DB, without depending on
    # the wall clock being inside a five-minute capture window.
    code="""from datetime import datetime, timedelta, timezone
from io import BytesIO
from PIL import Image
from mailbox_monitor.storage import Store
from mailbox_monitor.domain import slots, slot_key, JST
now=datetime.now(timezone.utc)
slot=slots(now.astimezone(JST).date()-timedelta(days=1))[0]
out=BytesIO()
Image.new("RGB",(32,32),"blue").save(out,"JPEG")
Store("/data/mailbox.sqlite").ingest(slot,slot,"ci-image",out.getvalue(),None,None,"UNKNOWN","ci")
print(slot_key(slot))
"""
    return setup.compose("exec","-T","mailbox","python","-c",code,capture=True).strip()

def image(cookie,key):
    code,headers,body=request("/mailbox/images/"+urllib.parse.quote(key,safe=""),headers={"Cookie":cookie})
    assert code==200 and headers["Content-Type"]=="image/jpeg" and body.startswith(b"\xff\xd8")
    return body

def refusal_tests():
    # Real occupied port, no config or application writes.
    listener=subprocess.Popen([sys.executable,"-m","http.server","18080","--bind","127.0.0.1"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        setup.wait_http("http://127.0.0.1:18080/",200)
        before=files()
        run_setup(notifications=False,expect_stop="ポート18080")
        assert files()==before and not (setup.DEPLOY/".env").exists()
    finally:
        listener.terminate()
        listener.wait(timeout=10)
    # Existing root is occupied: no automatic takeover.
    write_root(AVAILABLE,BASE.replace("return 404;","return 200 'existing root';"))
    reload()
    setup.wait_http(ORIGIN+"/",200)
    before=files()
    run_setup(expect_stop="未使用ルート")
    assert files()==before and not (setup.DEPLOY/".env").exists()
    existing_ok()
    write_root(AVAILABLE,BASE)
    reload()
    setup.wait_http(ORIGIN+"/",404)

def rollback_tests():
    original=files()
    # Actual nginx -t failure, followed by a separate successful reload
    # with a deliberately failing acceptance check.
    for replacement, verify in (
        (BASE.replace("return 404;","unknown_directive invalid;"),lambda:None),
        (BASE.replace("return 404;","return 200;"),lambda:(_ for _ in ()).throw(setup.Stop("fixture acceptance failure"))),
    ):
        try:
            setup.install_nginx({SITE:replacement},original,verify)
        except setup.Stop:
            pass
        else:
            raise AssertionError("rollback expected")
        assert files()==original
        assert Path(SITE).is_symlink()
        setup.wait_http(ORIGIN+"/",404)
        existing_ok()

def main():
    if os.getenv("GITHUB_ACTIONS")!="true" or os.getenv("MAILBOX_DISPOSABLE_VM")!="yes":
        raise RuntimeError("refusing to run outside explicitly marked CI VM")
    scenario=sys.argv[1]
    assert scenario in ("fresh","migration")
    assert not (setup.DEPLOY/".env").exists()
    assert not Path(AVAILABLE).exists()
    dummy=subprocess.Popen([sys.executable,"-m","http.server","18082","--bind","127.0.0.1","--directory",os.environ["RUNNER_TEMP"]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        (Path(os.environ["RUNNER_TEMP"])/"index.html").write_text("EXISTING SERVICE FIXTURE")
        write_root(AVAILABLE,BASE)
        setup.run("sudo","ln","-s",AVAILABLE,SITE)
        reload()
        existing_ok()
        refusal_tests()
        rollback_tests()
        if scenario=="migration":
            write_root(setup.MAIL,LEGACY)
            write_root(setup.LIMITS,(setup.PROXY/"nginx.example.conf").read_text().split("limit_conn_zone")[0])
            write_root(AVAILABLE,BASE.replace("location / { return 404; }","include "+setup.MAIL+"; location / { return 404; }"))
            reload()
            setup.save_env(setup.DEPLOY/".env","",{"DEVICE_TOKEN":DEVICE,"VIEWER_USER":VIEWER,"VIEWER_PASSWORD":PASSWORD,"PUBLIC_ORIGIN":ORIGIN,"DASHBOARD_URL":ORIGIN+"/mailbox/"})
            setup.compose("up","-d","--build","mailbox")
            setup.wait_http(ORIGIN+"/mailbox/login",200)
            cookie=login()
            key=seed_image()
            original_image=image(cookie,key)
            run_setup(existing=True)
            assert env()["DEVICE_TOKEN"]==DEVICE
            assert "DASHBOARD_URL" not in env()
            assert image(cookie,key)==original_image
        else:
            run_setup()
            cookie=login()
            key=seed_image()
            original_image=image(cookie,key)
        existing_ok()
        notify_tests(env())
        saved=env()
        nginx=files()
        if scenario=="migration":
            raw,values=setup.read_env(setup.DEPLOY/".env")
            setup.provision_ntfy(ORIGIN,raw,values,"legacy-reader","ci-only-old-reader-password")
        run_setup(existing=True,managed=True)
        if scenario=="migration":
            old_auth="Basic "+base64.b64encode(b"legacy-reader:ci-only-old-reader-password").decode()
            assert request("/mailbox-events/json?poll=1",headers={"Authorization":old_auth})[0] in (401,403)
            assert (setup.DEPLOY/"ntfy"/".env.setup-managed").read_text().strip()==VIEWER
        assert env()==saved and files()==nginx
        assert image(cookie,key)==original_image
        existing_ok()
        notify_tests(env())
        auth_tests()
        real_container_notification(env())
        print("PASS:",scenario,"fresh/migration, rerun, existing service, image, TLS, auth, notification ACL, conflicts and rollback")
    finally:
        dummy.terminate()
        dummy.wait(timeout=10)

if __name__=="__main__":
    main()
