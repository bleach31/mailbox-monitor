import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("mailbox_setup", Path(__file__).with_name("setup.py"))
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
SITE = "/etc/nginx/sites-enabled/test-site"
HOST = "mailbox.example.invalid"
BASE = """server {
    listen 80;
    server_name mailbox.example.invalid;
    location / { return 301 https://$host$request_uri; }
}
server {
    listen 443 ssl default_server;
    server_name mailbox.example.invalid;
    ssl_certificate /etc/example/cert.pem;
    ssl_certificate_key /etc/example/key.pem;
    location /existing/ { proxy_pass http://127.0.0.1:8080/; }
    location / { return 404; }
}
"""

class SetupTests(unittest.TestCase):
    def test_empty_ntfy_directory_allowed(self):
        with tempfile.TemporaryDirectory() as t:
            directory=Path(t)
            (directory/"data").mkdir()
            with patch.object(setup,"run",return_value=""):
                setup.check_ntfy_data(directory)
            with patch.object(setup,"run",return_value=str(directory/"data"/"user.db")):
                with self.assertRaises(setup.Stop):
                    setup.check_ntfy_data(directory)

    def test_fresh_and_rerun(self):
        files={SITE:BASE}
        changes=setup.plan_proxy(files,HOST,True)
        self.assertIn("location /existing/ { proxy_pass http://127.0.0.1:8080/; }",changes[SITE])
        self.assertIn("return 301 https://$host$request_uri;",changes[SITE])
        self.assertIn("include "+setup.MAIL+";",changes[SITE])
        self.assertIn("include "+setup.NTFY+";",changes[SITE])
        self.assertEqual(setup.plan_proxy({**files,**changes},HOST,True),{})
    def test_no_notification_keeps_root(self):
        changes=setup.plan_proxy({SITE:BASE},HOST,False)
        self.assertIn("location / { return 404; }",changes[SITE])
        self.assertNotIn(setup.NTFY,changes)
    def test_existing_root_not_overwritten(self):
        busy=BASE.replace("return 404;","proxy_pass http://127.0.0.1:9000;")
        with self.assertRaises(setup.Stop):
            setup.plan_proxy({SITE:busy},HOST,True)
        self.assertIn("proxy_pass http://127.0.0.1:9000;",setup.plan_proxy({SITE:busy},HOST,False)[SITE])
    def test_conflicting_paths(self):
        for loc in ("location /mailbox/ { return 200; }",
                    "location ~ /anything { return 200; }",
                    "include /etc/nginx/unknown.conf;",
                    "location /v1/ { return 200; }"):
            with self.subTest(loc=loc), self.assertRaises(setup.Stop):
                setup.plan_proxy({SITE:BASE.replace("location / { return 404; }",loc+" location / { return 404; }")},HOST,True)
    def test_legacy_migration(self):
        legacy="""location = /mailbox { return 301 /mailbox/; }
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
        limits=(setup.PROXY/"nginx.example.conf").read_text().split("limit_conn_zone")[0]
        site=BASE.replace("location / { return 404; }","include "+setup.MAIL+"; location / { return 404; }")
        changes=setup.plan_proxy({SITE:site,setup.MAIL:legacy,setup.LIMITS:limits},HOST,True)
        self.assertEqual(changes[SITE].count("include "+setup.MAIL+";"),1)
        self.assertIn("limit_conn_zone",changes[setup.LIMITS])
    def test_env_preservation(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/".env"
            old="DEVICE_TOKEN=existing-token\nMONITOR_START_SLOT=2026-12-16T08:00:00+09:00\n# keep\nDASHBOARD_URL=https://old.invalid/\n"
            p.write_text(old)
            setup.save_env(p,old,{"VIEWER_PASSWORD":"a $ literal # password", "DASHBOARD_URL":None})
            raw,values=setup.read_env(p)
            self.assertEqual(values["DEVICE_TOKEN"],"existing-token")
            self.assertEqual(values["MONITOR_START_SLOT"],"2026-12-16T08:00:00+09:00")
            self.assertEqual(values["VIEWER_PASSWORD"],"a $ literal # password")
            self.assertNotIn("DASHBOARD_URL",values)
            self.assertIn("# keep",raw)
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
            self.assertEqual(list(p.parent.glob(".env.backup-*")),[])
    def test_ambiguous_host(self):
        with self.assertRaises(setup.Stop):
            setup.plan_proxy({SITE:BASE,SITE+"2":BASE},HOST,False)
    def test_shared_server_names_refused(self):
        for extra in ("other.example.invalid", "*.example.invalid", "~^alias"):
            for local_ntfy in (False,True):
                with self.subTest(extra=extra,ntfy=local_ntfy), self.assertRaises(setup.Stop):
                    site=BASE.replace("server_name mailbox.example.invalid;", "server_name mailbox.example.invalid "+extra+";")
                    setup.plan_proxy({SITE:site},HOST,local_ntfy)
    def test_nested_routes_refused(self):
        for nested in ("location /mailbox/ { return 200; }",
                       "include /etc/nginx/unknown.conf;"):
            site=BASE.replace("location / { return 404; }","location / { "+nested+" return 404; }")
            for local_ntfy in (False,True):
                with self.subTest(nested=nested,ntfy=local_ntfy), self.assertRaises(setup.Stop):
                    setup.plan_proxy({SITE:site},HOST,local_ntfy)
    def test_unknown_include_not_overwritten(self):
        site=BASE.replace("location / { return 404; }","include "+setup.MAIL+"; location / { return 404; }")
        with self.assertRaises(setup.Stop):
            setup.plan_proxy({SITE:site,setup.MAIL:"location /mailbox/ { return 200; }"},HOST,False)

if __name__=="__main__":
    unittest.main()
