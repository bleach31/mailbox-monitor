#!/usr/bin/env python3
"""Interactive Ubuntu/Debian setup. Conservative Nginx integration, no data deletion."""
import base64
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

DEPLOY = Path(__file__).resolve().parent
PROXY = DEPLOY / "reverse-proxy"
LIMITS = "/etc/nginx/conf.d/mailbox-limits.conf"
MAIL = "/etc/nginx/mailbox-location.conf"
NTFY = "/etc/nginx/mailbox-ntfy-location.conf"
HOST_RE = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
TOKEN = re.compile(r"""#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[{};]|[^\s{};#]+""")
HEADER = re.compile(r"^# configuration file (.+):$", re.M)
class Stop(Exception):
    pass

def run(*args, capture=False, data=None, cwd=DEPLOY):
    r = subprocess.run(args, cwd=cwd, input=data, text=True,
                       stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.PIPE if capture else None)
    if r.returncode:
        # Do not echo captured output; some commands handle credentials.
        raise Stop(f"{args[0]} command failed ({r.returncode})")
    return r.stdout if capture else ""

def ask(label, default=""):
    return input(f"{label}" + (f" [{default}]" if default else "") + ": ").strip() or default

def yes(label, default=False):
    return ask(label + " (y/n)", "y" if default else "n").lower() == "y"

def password(label, old=None, minimum=24):
    if old and not yes(label + "を変更する"):
        return old
    while True:
        p = getpass.getpass(label + f"（{minimum}文字以上）: ")
        if len(p) >= minimum and len(p.encode()) <= 72 and not any(c in p for c in "\r\n\0'\\"):
            if p == getpass.getpass("確認: "):
                return p
        print("入力が一致しないか、使用できない文字が含まれています。改行・一重引用符・バックスラッシュは使えません（最大72バイト）。")

def read_env(path):
    if path.is_symlink():
        raise Stop(f"環境設定がシンボリックリンクです: {path}")
    if not path.exists():
        return "", {}
    raw = path.read_text()
    values = {}
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", line)
        if not m or m[1] in values:
            raise Stop(f"複雑または重複した環境設定: {path}")
        value = m[2]
        if value.startswith("'") and value.endswith("'") and "'" not in value[1:-1] and "\\" not in value:
            value = value[1:-1]
        elif re.fullmatch(r"[A-Za-z0-9_./:@+,\[\]-]*", value):
            pass
        else:
            raise Stop(f"自動解釈できない環境変数 {m[1]}: 手動設定を使用")
        values[m[1]] = value
    return raw, values

def env_text(raw, updates):
    remaining = dict(updates)
    out = []
    for line in raw.splitlines():
        k = line.split("=", 1)[0]
        if k in remaining:
            v = remaining.pop(k)
            if v is not None:
                out.append(k + "='" + v + "'")
        else:
            out.append(line)
    out.extend(k + "='" + v + "'" for k, v in remaining.items() if v is not None)
    return "\n".join(out) + "\n"

def save_env(path, raw, updates):
    new = env_text(raw, updates)
    if new == raw:
        return
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".env.setup-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(new)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)

def tokens(s):
    return [m for m in TOKEN.finditer(s) if not m.group().startswith("#")]

def blocks(s):
    """Return top-level directives with source spans and child text."""
    ts = tokens(s)
    i = 0
    while i < len(ts):
        first = i
        while i < len(ts) and ts[i].group() not in ("{", "}", ";"):
            i += 1
        if i == len(ts) or ts[i].group() == "}" or i == first:
            raise Stop("Nginx構文を自動解釈できません")
        words = [t.group() for t in ts[first:i]]
        start = ts[first].start()
        if ts[i].group() == ";":
            yield words, start, ts[i].end(), None
            i += 1
            continue
        body_start = ts[i].end()
        depth = 1
        i += 1
        while i < len(ts) and depth:
            depth += (ts[i].group() == "{") - (ts[i].group() == "}")
            i += 1
        if depth:
            raise Stop("Nginxブロックが閉じていません")
        yield words, start, ts[i-1].end(), (body_start, ts[i-1].start())

def dump_files(dump):
    markers = list(HEADER.finditer(dump))
    return {m[1]: dump[m.end()+1:markers[i+1].start() if i+1 < len(markers) else len(dump)].rstrip() + "\n"
            for i, m in enumerate(markers)}

def sites(files):
    found = []
    for path, content in files.items():
        if not path.startswith("/etc/nginx/"):
            continue
        for words, _, _, body in blocks(content):
            if words != ["server"] or body is None:
                continue
            children = list(blocks(content[body[0]:body[1]]))
            if not any(w[0] == "listen" and "ssl" in w and (w[1] == "443" or w[1].endswith(":443")) for w, *_ in children):
                continue
            for w, *_ in children:
                if w[0] == "server_name":
                    found.extend((h, path, body) for h in w[1:] if HOST_RE.fullmatch(h))
    return found

def normalized(s):
    return [t.group() for t in tokens(s)]

def compatible_mail(s):
    """Recognize only our current or original documented snippets."""
    current = (PROXY / "mailbox-location.conf").read_text()
    if normalized(s) == normalized(current):
        return True
    legacy = current.replace("return 308", "return 301")
    legacy = re.sub(r"^\s*limit_conn mailbox_connections 10;\n", "", legacy, flags=re.M)
    # Original guide: generic route had only a body size and proxy_pass.
    legacy = legacy.replace("location /mailbox/ {\n    client_max_body_size 4k;\n    client_body_timeout 5s;", "location /mailbox/ {\n    client_max_body_size 512k;")
    return normalized(s) == normalized(legacy)

def plan_proxy(files, host, local_ntfy):
    matches = [(p,b) for h,p,b in sites(files) if h == host]
    if len(matches) != 1:
        raise Stop("対象HTTPS serverを一意に特定できません。手動設定を使用してください。")
    path, (a,b) = matches[0]
    full = files[path]
    body = full[a:b]
    # A server block is shared by every server_name, even wildcard/regex names.
    names = [n for w, *_ in blocks(body) if w[0]=="server_name" for n in w[1:]]
    if names != [host]:
        raise Stop("複数ホスト名を持つHTTPS serverは自動変更しません。手動設定を使用してください。")
    edits = []
    changes = {}
    includes = set()
    root = None
    for w, start, end, child in blocks(body):
        if w[0] in ("rewrite", "return", "if", "auth_request", "auth_basic", "proxy_set_header"):
            raise Stop("対象serverに一括適用される特殊な設定があります")
        if w[0] == "include":
            if len(w) != 2 or w[1] not in (MAIL, NTFY):
                raise Stop("未知のserver内includeがあります")
            includes.add(w[1])
        if w[0] != "location":
            continue
        if child is None or len(w) not in (2,3) or (len(w)==3 and w[1] not in ("=", "^~")):
            raise Stop("正規表現・名前付きlocation等は手動確認が必要")
        # Nested locations and includes can hide existing routes or apply
        # inherited directives; refuse rather than attempt to flatten them.
        if any(n[0] in ("location", "include") or nested is not None
               for n, _, _, nested in blocks(body[child[0]:child[1]])):
            raise Stop("入れ子のlocation・include・ブロックは手動確認が必要です")
        loc = w[-1]
        if loc == "/" and len(w) == 2:
            root = (start, end, body[child[0]:child[1]])
        elif loc.startswith("/mailbox") or "/mailbox/".startswith(loc):
            raise Stop("既存のMailbox経路と競合します")
        elif local_ntfy and (not loc.startswith("/") or any(loc.startswith(p) or p.startswith(loc) for p in ("/v1/", "/mailbox-events", "/static/", "/app", "/config.js", "/docs", "/login", "/signup", "/settings", "/account"))):
            raise Stop("既存の通知関連経路と競合する可能性があります")
    if MAIL in includes and (MAIL not in files or not compatible_mail(files[MAIL])):
        raise Stop("既存Mailbox includeが既知の設定と異なります")
    if NTFY in includes and (NTFY not in files or normalized(files[NTFY]) != normalized((PROXY/"ntfy-location.conf").read_text())):
        raise Stop("既存ntfy includeが既知の設定と異なります")
    desired_limits = (PROXY / "nginx.example.conf").read_text()
    if LIMITS in files:
        previous = normalized(files[LIMITS])
        current = normalized(desired_limits)
        if previous not in (current, current[:current.index("limit_conn_zone")]):
            raise Stop("既存レート制限設定と競合します")
    if MAIL not in includes:
        if MAIL in files:
            raise Stop("別の仮想ホストがMailbox設定を使用しています")
        edits.append((len(body),len(body),"\n    include " + MAIL + ";\n"))
    changes[MAIL] = (PROXY/"mailbox-location.conf").read_text()
    changes[LIMITS] = desired_limits
    if local_ntfy:
        if NTFY not in includes:
            if root is None or normalized(root[2]) != ["return","404",";"]:
                raise Stop("ntfyには明示的な未使用ルート (location / { return 404; }) が必要です。既存経路は変更しません。")
            if NTFY in files:
                raise Stop("他の仮想ホストがntfy設定を使用しています")
            edits.append((root[0], root[1], "include " + NTFY + ";"))
        changes[NTFY] = (PROXY/"ntfy-location.conf").read_text()
    for x,y,v in sorted(edits,reverse=True):
        body=body[:x]+v+body[y:]
    changes[path]=full[:a]+body+full[b:]
    return {p:s for p,s in changes.items() if p not in files or normalized(files[p]) != normalized(s)}

def install_nginx(changes, expected, verify=lambda: None):
    if not changes:
        verify()
        return
    # Read actual files, not the formatted nginx -T dump, before replacement.
    snapshots = {}
    for p in changes:
        actual = subprocess.run(["sudo","test","-e",p]).returncode == 0
        raw = run("sudo","cat",p,capture=True) if actual else None
        if (p in expected) != actual or (raw is not None and raw.rstrip()!=expected[p].rstrip()):
            raise Stop("Nginx設定が検査後に変更されました")
        snapshots[p]=raw
    backup = "/etc/nginx/mailbox-setup-backup-" + secrets.token_hex(5)
    run("sudo","install","-d","-m","0700",backup)
    for i,(p,raw) in enumerate(snapshots.items()):
        if raw is not None:
            run("sudo","cp","-L","--preserve=mode,ownership,timestamps",p,f"{backup}/{i}")
    print("Webサーバーの設定を反映します。")
    applied=[]
    def put(p, s):
        # Resolve sites-enabled symlinks without replacing the symlink itself.
        target = run("sudo","readlink","-f",p,capture=True).strip() if snapshots[p] is not None else p
        if not target.startswith("/etc/nginx/"):
            raise Stop("Nginxファイルが管理対象外です")
        with tempfile.NamedTemporaryFile(mode="w") as f:
            f.write(s)
            f.flush()
            mode,uid,gid = run("sudo","stat","-Lc","%a %u %g",target,capture=True).split() if snapshots[p] is not None else ("0644","0","0")
            run("sudo","install","-m",mode,"-o",uid,"-g",gid,f.name,target)
    try:
        for p,s in changes.items():
            applied.append(p)
            put(p,s)
        run("sudo","nginx","-t")
        run("sudo","systemctl","reload","nginx")
        verify()
    except BaseException:
        print("Webサーバーの設定を元に戻します。")
        for i,p in reversed(list(enumerate(snapshots))):
            if p not in applied:
                continue
            if snapshots[p] is None:
                run("sudo","rm","-f",p)
            else:
                target=run("sudo","readlink","-f",p,capture=True).strip()
                run("sudo","cp","--preserve=mode,ownership,timestamps",f"{backup}/{i}",target)
        run("sudo","nginx","-t")
        run("sudo","systemctl","reload","nginx")
        raise

def compose(*args, ntfy=False, capture=False, data=None):
    return run("sudo","docker","compose","-p","mailbox-ntfy" if ntfy else "mailbox-monitor",*args,
               cwd=DEPLOY/"ntfy" if ntfy else DEPLOY,capture=capture,data=data)

def check_port(port, project, service, directory):
    listeners=run("sudo","ss","-H","-ltn",f"sport = :{port}",capture=True)
    project_ids=run("sudo","docker","ps","-aq","--filter",f"label=com.docker.compose.project={project}",capture=True).split()
    for cid in project_ids:
        info=json.loads(run("sudo","docker","inspect",cid,capture=True))[0]
        labels=info["Config"]["Labels"]
        if labels.get("com.docker.compose.project.working_dir")!=str(directory) or labels.get("com.docker.compose.project.config_files")!=str(directory/"compose.yaml") or labels.get("com.docker.compose.service")!=service:
            raise Stop("既存Composeプロジェクトの構成が異なります。手動で更新してください。")
    if not listeners.strip():
        return
    ids=run("sudo","docker","ps","-q","--filter",f"publish={port}",capture=True).split()
    if len(ids)!=1:
        raise Stop(f"ポート{port}は別プロセスが使用しています")
    info=json.loads(run("sudo","docker","inspect",ids[0],capture=True))[0]
    labels=info["Config"]["Labels"]
    bindings=info["NetworkSettings"]["Ports"]
    if labels.get("com.docker.compose.project")!=project or labels.get("com.docker.compose.service")!=service or labels.get("com.docker.compose.project.working_dir")!=str(directory) or any(v["HostIp"]!="127.0.0.1" for vs in bindings.values() if vs for v in vs if v["HostPort"]==str(port)):
        raise Stop(f"ポート{port}は別構成が使用しています")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def status(url, data=None, headers=None):
    req=urllib.request.Request(url,data=data,headers=headers or {})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code

def wait_http(url, code):
    for _ in range(30):
        try:
            if status(url)==code:
                return
        except OSError:
            pass
        time.sleep(1)
    raise Stop("起動確認に失敗: "+url)

def check_ntfy_data(directory):
    marker=directory/".env.setup-managed"
    data=directory/"data"
    if marker.is_symlink() or data.is_symlink():
        raise Stop("ntfyの設定フォルダーがリンクになっています。")
    if data.exists() and not data.is_dir():
        raise Stop("ntfyのデータ保存先がフォルダーではありません。")
    if data.exists() and not marker.exists():
        entries=run("sudo","find",str(data),"-mindepth","1","-maxdepth","1","-print","-quit",capture=True)
        if entries.strip():
            raise Stop("以前のntfyデータが残っています。既存データは変更していません。sudo ls -la deploy/ntfy/data で確認してください。")

def provision_ntfy(origin, raw, old, reader, reader_password):
    directory=DEPLOY/"ntfy"
    file=directory/".env"
    nraw,nold=read_env(file)
    marker=directory/".env.setup-managed"
    check_ntfy_data(directory)
    fresh = not marker.exists()
    if marker.exists() and nold.get("NTFY_BASE_URL",origin)!=origin:
        raise Stop("既存ntfyのホスト名変更は手動で行ってください。")
    previous_reader = marker.read_text().strip() if marker.exists() else reader
    if not marker.exists():
        marker.write_text(reader+"\n")
    save_env(file,nraw,{"NTFY_BASE_URL":origin,"NTFY_UID":"10001","NTFY_GID":"10001"})
    if fresh or not (directory/"data").exists():
        run("sudo","install","-d","-m","0700","-o","10001","-g","10001",str(directory/"data"))
    compose("up","-d",ntfy=True)
    wait_http("http://127.0.0.1:18081/v1/health",200)
    # CLI supports NTFY_PASSWORD. Send it via stdin, not process arguments.
    for user,pw in (("mailbox-publisher",secrets.token_hex(32)),(reader,reader_password)):
        listing=compose("exec","-T","ntfy","ntfy","user","list",ntfy=True,capture=True)
        existing=bool(re.search(r"(?m)^\s*user\s+"+re.escape(user)+r"\s+\(",listing))
        if existing and user=="mailbox-publisher":
            continue
        command="change-pass" if existing else "add"
        compose("exec","-T","ntfy","sh","-c",
                'IFS= read -r NTFY_PASSWORD; export NTFY_PASSWORD; exec ntfy user "$1" "$2"',
                "sh",command,user,ntfy=True,capture=True,data=pw+"\n")
    compose("exec","-T","ntfy","ntfy","access","mailbox-publisher","mailbox-events","wo",ntfy=True,capture=True)
    compose("exec","-T","ntfy","ntfy","access",reader,"mailbox-events","ro",ntfy=True,capture=True)
    token=old.get("NTFY_TOKEN") if old.get("NTFY_URL")==origin+"/mailbox-events" else None
    state=directory/".env.setup-token"
    if not token and state.exists():
        token=state.read_text().strip()
    if not token:
        out=compose("exec","-T","ntfy","ntfy","token","add","mailbox-publisher",ntfy=True,capture=True)
        found=re.findall(r"(?<![-_A-Za-z0-9])tk_[-_A-Za-z0-9]{29}(?![-_A-Za-z0-9])",out)
        if len(set(found))!=1:
            raise Stop("送信用トークンの取得に失敗")
        token=found[0]
        fd=os.open(state,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:
            f.write(token+"\n")
    local="http://127.0.0.1:18081/mailbox-events"
    basic="Basic "+base64.b64encode((reader+":"+reader_password).encode()).decode()
    if status(local,b"setup test") not in (401,403) or status(local+"/json?poll=1") not in (401,403):
        raise Stop("ntfy匿名アクセスが拒否されません")
    if status(local,b"setup test",{"Authorization":basic}) not in (401,403):
        raise Stop("ntfy購読者の送信が拒否されません")
    if status(local+"/json?poll=1",headers={"Authorization":"Bearer "+token}) not in (401,403):
        raise Stop("ntfy送信者の購読が拒否されません")
    if status(local,b"Mailbox setup test",{"Authorization":"Bearer "+token})!=200 or status(local+"/json?poll=1",headers={"Authorization":basic})!=200:
        raise Stop("ntfy送受信テストに失敗")
    # The dedicated ntfy instance has one managed reader. Retire the previous
    # reader only after the shared credentials and publisher token work.
    if previous_reader != reader:
        listing=compose("exec","-T","ntfy","ntfy","user","list",ntfy=True,capture=True)
        if previous_reader and previous_reader != "mailbox-publisher" and re.search(r"(?m)^\s*user\s+"+re.escape(previous_reader)+r"\s+\(",listing):
            compose("exec","-T","ntfy","ntfy","user","del",previous_reader,ntfy=True,capture=True)
        marker.write_text(reader+"\n")
    save_env(DEPLOY/".env",raw,{"NTFY_URL":origin+"/mailbox-events","NTFY_TOKEN":token})
    return reader

def main():
    if os.geteuid()==0:
        raise Stop("sudoなしで python3 deploy/setup.py を実行してください")
    os.umask(0o077)
    raw,old=read_env(DEPLOY/".env")
    dump=run("sudo","nginx","-T",capture=True)
    files=dump_files(dump)
    candidates=sorted({h for h,_,_ in sites(files)})
    if not candidates:
        raise Stop("既存のHTTPS仮想ホストが見つかりません。DNSと証明書を先に準備してください。")
    print("HTTPSホスト候補:",", ".join(candidates))
    host=ask("公開ホスト名",old.get("PUBLIC_ORIGIN","").removeprefix("https://") or (candidates[0] if len(candidates)==1 else ""))
    if not HOST_RE.fullmatch(host) or host not in candidates:
        raise Stop("表示されたHTTPSホスト名から選んでください。")
    origin="https://"+host
    user=ask("閲覧ユーザー名",old.get("VIEWER_USER","viewer"))
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,64}",user):
        raise Stop("ユーザー名は英数字と ._@- のみ")
    pw=password("閲覧パスワード",old.get("VIEWER_PASSWORD"))
    device=old.get("DEVICE_TOKEN") or secrets.token_hex(32)
    if len(pw)<24 or len(device)<24 or pw==device:
        raise Stop("独立した24文字以上の認証情報が必要")
    local_ntfy=False
    keep=bool(old.get("NTFY_URL") and old.get("NTFY_TOKEN"))
    reader=user
    managed=DEPLOY/"ntfy"/".env.setup-managed"
    if keep and managed.exists():
        if old.get("NTFY_URL")!=origin+"/mailbox-events":
            raise Stop("管理済みntfyのホスト変更は手動で行ってください")
        local_ntfy=True
        print("既存の通知設定を使います。")
    elif keep:
        print("既存の通知設定を使います。")
    elif yes("スマホへの通知も設定しますか？"):
        local_ntfy=True
    if local_ntfy and (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}",reader) or reader.lower() in ("mailbox-publisher","everyone")):
        raise Stop("通知を使う場合は、閲覧ユーザー名を英数字・._- にしてください（先頭は英数字または_）。mailbox-publisher と everyone は使えません。")
    if local_ntfy and len(pw.encode())>72:
        raise Stop("通知を使う場合は閲覧パスワードを72バイト以内にしてください。")
    changes=plan_proxy(files,host,local_ntfy)
    check_port(18080,"mailbox-monitor","mailbox",DEPLOY)
    if local_ntfy:
        check_port(18081,"mailbox-ntfy","ntfy",DEPLOY/"ntfy")
        check_ntfy_data(DEPLOY/"ntfy")
    print("\n設定内容:")
    print("  Web画面:",origin+"/mailbox/")
    print("  通知:", "このホストで有効" if local_ntfy else "既存設定を使用" if keep else "なし")
    if local_ntfy:
        print("  Web画面と通知は同じユーザー名・パスワードを使います。")
    print("  Nginx:", "郵便受け"+("・通知" if local_ntfy else "")+"の設定を更新" if changes else "変更なし")
    if local_ntfy and NTFY in changes:
        print("  未使用のトップページを通知用に使います。")
    print("既存のWebサービスの経路は維持します。同じホスト名を使うサービスはすべて信頼できるものにしてください。")
    if not yes("この内容でセットアップしますか？"):
        raise Stop("設定を変更していません")
    save_env(DEPLOY/".env",raw,{"PUBLIC_ORIGIN":origin,"VIEWER_USER":user,"VIEWER_PASSWORD":pw,"DEVICE_TOKEN":device,"DASHBOARD_URL":None})
    if local_ntfy:
        raw,old=read_env(DEPLOY/".env")
        provision_ntfy(origin,raw,old,reader,pw)
    compose("up","-d","--build","mailbox")
    wait_http("http://127.0.0.1:18080/mailbox/login",200)
    def verify():
        for endpoint in ["/mailbox/login"] + (["/v1/health"] if local_ntfy else []):
            # A successful reload is asynchronous; old workers may still answer briefly.
            for _ in range(10):
                try:
                    code=run("curl","--silent","--show-error","--max-time","3","--resolve",host+":443:127.0.0.1","-o","/dev/null","-w","%{http_code}",origin+endpoint,capture=True)
                    if code=="200":
                        break
                except Stop:
                    pass
                time.sleep(1)
            else:
                raise Stop("HTTPS応答の確認に失敗: "+endpoint)
    install_nginx(changes,files,verify)
    print("\n=== サーバーのセットアップ完了 ===")
    print("\n1. Web画面を確認する")
    print("   スマホまたはPCで次のURLを開いてログインしてください。")
    print("   URL:",origin+"/mailbox/")
    print("   ユーザー名:",user)
    print("   パスワード: 閲覧用に設定したもの")
    step=2
    if keep or local_ntfy:
        print("\n2. スマホで通知を受け取る")
        if local_ntfy:
            print("   ntfyアプリを開き、以下の内容で購読してください。")
            print("   サーバー:",origin)
            print("   トピック: mailbox-events")
            print("   ユーザー名:",reader)
            print("   パスワード: Web画面と同じもの")
        else:
            print("   既存のntfyサーバー・購読設定を使用してください。")
        print("\n   購読できたら、このサーバーで次の2行を実行してください。")
        print("   cd",DEPLOY)
        print("   sudo docker compose exec -T mailbox python -m mailbox_monitor.test_notification")
        print("   スマホに試験通知が届けばOKです。")
        step=3
    print(f"\n{step}. カメラを設定する")
    print("   Windows PCでカメラ設定マニュアルに従って書き込んでください。")
    print("   https://github.com/bleach31/mailbox-monitor/tree/main/firmware")
    print("   カメラ送信先:",origin+"/mailbox/api/v1/captures")
    print("   デバイストークン: 次のコマンドで確認できます（他人に公開しないでください）。")
    print("   grep '^DEVICE_TOKEN='",DEPLOY/".env")
    print("   最初の写真がWeb画面に表示されればOKです。")

if __name__=="__main__":
    try:
        main()
    except (Stop, OSError, KeyboardInterrupt) as exc:
        raise SystemExit(f"セットアップ中断: {exc}\n既存データは削除しません。設定を確認して再実行してください。")
