"""HTML rendering only; no storage, authentication or external services."""
from datetime import datetime
from html import escape
from urllib.parse import quote
from .observation import DEFAULT_COMPONENT_THRESHOLD
from .domain import JST, GRACE, slots, slot_key, next_slot

CSS = """
:root{color-scheme:light dark;--bg:#f3f5f8;--card:#fff;--text:#182333;--muted:#526276;--line:#dce3eb;--accent:#126c70;--accentText:#fff;--soft:#e7f3f2;--warn:#a13b26;--shadow:0 5px 22px #1723320b;font:16px/1.55 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
@media(prefers-color-scheme:dark){:root{--bg:#10171e;--card:#1b252f;--text:#eef4fa;--muted:#a6b8c8;--line:#394958;--accent:#88d5ce;--accentText:#102c2b;--soft:#233b3b;--warn:#ffb29d;--shadow:none}}
*{box-sizing:border-box}body{max-width:960px;margin:auto;padding:clamp(14px,3vw,32px);background:var(--bg);color:var(--text)}header{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:20px}h1{font-size:clamp(1.3rem,4vw,1.85rem);letter-spacing:-.04em;margin:0}h2{font-size:1.15rem;margin:26px 0 10px}h3{font-size:1rem;margin:12px 0}p{margin:.65em 0}a{color:var(--accent);text-underline-offset:3px}.panel{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:clamp(14px,3vw,22px);margin:12px 0;box-shadow:var(--shadow)}.image{width:100%;height:auto;max-height:65vh;object-fit:contain;border-radius:12px;display:block;background:#151b22}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.grid>div{padding:12px;background:var(--bg);border-radius:12px}.slots{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}.slot{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 5px;text-align:center;font-size:.9rem;font-weight:650}.slot[data-status="受信済"]{background:var(--soft);border-color:var(--accent)}.slot[data-status="未着"]{color:var(--warn)}.label,small{display:block;color:var(--muted);font-size:.83rem;font-weight:400}.value{font-size:1.15rem;font-weight:650;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}ul{padding:0;list-style:none;margin:0}li{padding:14px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}li:last-child{border:0}button,input{font:inherit}button,.button{display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:10px 16px;border:1px solid transparent;border-radius:11px;background:var(--accent);color:var(--accentText);font-weight:650;cursor:pointer;text-decoration:none;max-width:100%;text-align:center}button.secondary,.compact button,header button{background:transparent;color:var(--text);border-color:var(--line)}button.danger{background:transparent;color:var(--warn);border-color:var(--line)}button:disabled{opacity:.5;cursor:not-allowed}button:focus-visible,input:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid var(--accent);outline-offset:3px}input:not([type=checkbox]):not([type=hidden]){display:block;width:100%;min-height:44px;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--bg);color:var(--text);margin-top:6px}input[type=checkbox]{accent-color:var(--accent);width:18px;height:18px;vertical-align:middle}label{display:block;margin:12px 0}nav,.actions{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}.tabs{justify-content:flex-start;margin-bottom:18px}.tabs a{padding:8px 12px;background:var(--card);border:1px solid var(--line);border-radius:999px;text-decoration:none;color:var(--text);font-size:.88rem}.compact{margin:8px 0}.compact label{font-size:.85rem;color:var(--muted)}details{margin:12px 0}summary{cursor:pointer;font-weight:650;color:var(--accent);padding:8px 0}.login{max-width:420px;margin:clamp(30px,12vh,120px) auto 0}.login .panel{padding:28px}.login button{width:100%;margin-top:12px}.brandmark{background:var(--soft);color:var(--accent);width:52px;height:52px;border-radius:15px;display:grid;place-items:center;font-weight:800;font-size:24px;margin-bottom:20px}.chart{width:100%;height:auto;display:block;color:var(--muted)}.chart text{font-size:10px;fill:currentColor}.chart path{stroke:var(--accent);stroke-width:2.2;fill:none;stroke-linecap:round;stroke-linejoin:round}.chart circle{fill:var(--accent)}.chart line{stroke:var(--line)}.roi-preview{position:relative;width:fit-content;max-width:100%;margin:auto}.roi-preview img{display:block;width:auto;max-width:100%;height:auto;border-radius:10px}.roi-box{position:absolute;border:2px solid #67e8d0;box-shadow:0 0 0 1px #111;pointer-events:none}.badge{display:inline-block;padding:4px 10px;background:var(--soft);color:var(--accent);border-radius:99px;font-size:.8rem;font-weight:650}.notice{color:var(--warn)}.history{background:var(--card);border-radius:16px;border:1px solid var(--line);padding:0 16px}.history .compact{margin:0}.occupancy-grid{display:grid;grid-template-columns:46px repeat(8,minmax(0,1fr));gap:4px;align-items:center}.occupancy-cell{height:27px;border-radius:5px;background:var(--bg);border:1px solid var(--line)}.occupancy-cell[data-state="EMPTY"]{background:#3f9a80;border-color:#3f9a80}.occupancy-cell[data-state="OCCUPIED"]{background:#d69b40;border-color:#d69b40}.occupancy-cell[data-state="UNKNOWN"]{background:repeating-linear-gradient(45deg,var(--bg),var(--bg) 4px,var(--line) 4px,var(--line) 6px)}.occupancy-legend{display:flex;flex-wrap:wrap;gap:12px;margin:10px 0}.occupancy-legend span{display:inline-flex;align-items:center;gap:5px}.occupancy-key{display:inline-block;width:13px;height:13px;border-radius:3px}.delivery-bars{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:7px;align-items:end;height:115px;border-bottom:1px solid var(--line)}.delivery-bar{display:flex;align-items:center;justify-content:end;flex-direction:column;height:100%;gap:3px}.delivery-bar .bar{width:70%;min-height:0;background:var(--accent);border-radius:4px 4px 0 0}.delivery-hours{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:7px;text-align:center;font-size:.75rem;color:var(--muted)}@media(max-width:400px){.grid{gap:8px}.grid>div{padding:9px}.value{font-size:1rem}.slot{font-size:.8rem}header button{padding:8px 10px}}
"""

# These describe the last capture, never the current configuration.
REASONS = {
    "detector_not_calibrated": "自動判定は未校正です。写真を確認してください。",
    "too_dark": "暗すぎるため判定できません。",
    "low_contrast": "明暗の差が小さく判定できません。",
    "geometry_changed": "基準写真と画像サイズが違います。",
    "matches_empty_reference": "空の基準写真に近い写りです。",
    "ambiguous_difference": "空かどうか判別できません。写真を確認してください。",
    "differs_from_empty_reference": "空の基準写真と違いがあります。",
    "prior_image_unusable": "前回の写真と比較できず、追加投函は不明です。",
    "possible_addition": "追加投函の可能性があります。",
    "red_difference_empty": "基準画像との差分が小さい。",
    "red_difference_occupied": "基準画像との差分が設定閾値以上。",
    "red_difference_addition": "追加投函の可能性があります。",
    "red_difference_ambiguous": "差分が中間領域のため判定保留。",
    "component_difference_empty": "まとまった変化領域が設定閾値未満。",
    "component_difference_occupied": "最大連結領域の面積率が設定閾値以上。",
    "component_difference_addition": "まとまった新規変化領域を検出。",
    "red_difference_unusable": "画像が暗い、低コントラスト、またはサイズ不一致。",
}

def esc(v):
    return escape(str(v if v is not None else "—"))

def local_time(iso):
    return datetime.fromisoformat(iso).astimezone(JST).strftime("%Y/%m/%d %H:%M")

def page(title, body):
    return f'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style>{body}</html>'

def render_settings_error(message):
    return page("Mailbox Monitor", f'<main class="login"><div class="panel"><h1>設定を変更できませんでした</h1><p role="alert">{esc(message)}</p><a class="button" href="/mailbox/#settings">設定へ戻る</a></div></main>')

def render_login(error=False):
    message = '<p class="notice" role="alert">ユーザー名またはパスワードが違います。</p>' if error else ""
    return page("Mailbox Login", f"""<main class="login"><div class="panel"><div class="brandmark" aria-hidden="true">M</div><h1>Mailbox Monitor</h1><p class="label">郵便受けの見守りダッシュボード</p>{message}<form action="/mailbox/login" method="post">
<label>ユーザー名 <input name="user" autocomplete="username" autocapitalize="none" required></label>
<label>パスワード <input name="password" type="password" autocomplete="current-password" required></label>
<button type="submit">ログイン</button></form></div><p class="label">Private mailbox · HTTPS</p></main>""")

def img_url(row):
    return "/mailbox/images/" + quote(row["slot"], safe="")

def render_dashboard(state, latest, today, rows, more, now, number, battery_percent=None, manual=None, observation_enabled=False, notification_configured=False):
    local = now.astimezone(JST)
    activated = datetime.fromisoformat(state["activated"]) if state["activated"] else None
    received = {r["slot"] for r in today}
    tiles = []
    for slot in slots(local.date()):
        if slot_key(slot) in received:
            status = "受信済"
        elif activated is None or slot < activated:
            status = "監視対象外"
        elif now < slot:
            status = "予定"
        elif now < slot + GRACE:
            status = "受信待ち"
        else:
            status = "未着"
        tiles.append(f'<div class="slot" data-status="{status}">{slot:%H:%M}<span class="label">{status}</span></div>')
    occupancy = {"EMPTY":"郵便物なし","OCCUPIED":"郵便物あり","UNKNOWN":"判定不能"}
    health = {"NORMAL":"正常","DEGRADED":"1回未着","OFFLINE":"通信途絶","UNKNOWN":"未確定"}
    if not latest:
        image = "<p>まだ写真が届いていません。撮影時刻の後にページを更新してください。</p>"
    elif not latest["has_image"]:
        image = "<p>閲覧可能な画像なし（写真の保存期間は30日です）</p>"
    else:
        url = img_url(latest)
        image = f'<img class="image" alt="最新撮影画像（カラー輝度補正・向き補正）" src="{url}?view=bright"><p class="label">カラー・向き補正 · <a href="{url}">補正前の画像（元の向き）</a></p>'
    observation = state.get("observation") if observation_enabled else None
    revision=esc(observation["revision"] if observation else "none")
    version_field=f'<input type="hidden" name="revision" value="{revision}">'
    def reference_form(row):
        if not observation_enabled or not row or not row["has_image"]:
            return ""
        key = quote(row["slot"], safe="")
        return (f'<details class="compact"><summary>基準画像に設定</summary><form method="post" action="/mailbox/reference/set/{key}">{version_field}'
                '<label><input type="checkbox" name="confirm" value="yes" required> 空の郵便受けであることを確認</label>'
                '<button>この画像を空の基準画像に設定</button></form></details>')
    def score_text(row):
        if not observation or not row or not row["has_image"]:
            return ""
        metrics = observation["metrics"].get(row["slot"])
        if metrics is None:
            return " · 現在の基準との差分率：計測不能"
        return (f" · 現在の基準との差分：最大連結領域 {metrics.largest:.2f}%"
                f" / 差分率 {metrics.raw:.2f}%（ノイズ除去後 {metrics.cleaned:.2f}%）")
    if observation_enabled:
        image += f'<p>{esc(score_text(latest))}</p>' + reference_form(latest)
        if observation and latest and observation["scores"].get(latest["slot"]) is not None:
            image += f'<details><summary>差分画像を表示</summary><img loading="lazy" class="image" alt="差分画像" src="{img_url(latest)}?view=difference"><p class="label">赤色：判定に使う最大連結領域 / 黄土色：その他の差分画素</p></details>'
    reference_panel = ""
    if observation_enabled:
        detail = '<p>未登録。空の写真を選択してください。</p>'
        if observation:
            detail = (f'<p>基準撮影: {esc(local_time(observation["slot"]))}</p>'
                      '<img class="image" alt="空の基準画像" src="/mailbox/images/reference?view=bright">'
                      f'<form method="post" action="/mailbox/reference/clear">{version_field}<label><input type="checkbox" name="confirm" value="yes" required> 基準画像を解除する</label><button class="danger">解除</button></form>')
        mode = "差分率観測のみ"
        if observation:
            left,top,right,bottom = observation["roi"]
            coords = "".join(f'<label>{label} (%)<input type="number" name="{name}" min="0" max="100" step="1" value="{v}" required></label>'
                             for name,label,v in zip(("left","top","right","bottom"),("左端","上端","右端","下端"),(left,top,right,bottom)))
            detail += (f'<details><summary>判定範囲（ROI）</summary><div class="roi-preview"><img alt="判定範囲" src="/mailbox/images/reference?view=bright">'
                       f'<div class="roi-box" style="left:{left}%;top:{top}%;width:{right-left}%;height:{bottom-top}%"></div></div>'
                       '<p class="label">補正表示の左上が0%、右下が100%。変更すると投函通知を停止します。</p>'
                       f'<form method="post" action="/mailbox/reference/roi">{version_field}<div class="grid">{coords}</div><button>判定範囲を保存</button></form></details>')
            threshold = observation["threshold"]
            mode = "差分判定有効（試験運用）" if threshold is not None else "差分判定・投函通知は停止中（差分値の観測のみ）"
            value = threshold if threshold is not None else DEFAULT_COMPONENT_THRESHOLD
            if threshold is None:
                detail += ('<p class="notice" role="status"><strong>現在、自動判定は無効です。</strong>'
                           '差分が小さくても「郵便物なし」にはならず、「判定不能」と記録されます。'
                           '下の4.0%は初期入力値であり、まだ適用されていません。'
                           '「差分判定・通知を有効化」を押すと判定を開始します。</p>')
            detail += (f'<form method="post" action="/mailbox/reference/notification">{version_field}'
                       f'<label>投函判定の最大連結領域の面積率 (%) <input type="number" name="threshold" min="0.1" max="100" step="0.1" value="{esc(value)}" required></label>'
                       '<p>ノイズ除去後の最大連結領域が設定値未満は郵便物なし、設定値以上は郵便物あり。差分率全体は参考値。4%は試験運用の初期値です。最新画像は即時再判定し、通知は次の定時撮影から。</p>'
                       '<button name="mode" value="on">差分判定・通知を有効化</button></form>'
                       f'<form method="post" action="/mailbox/reference/notification">{version_field}<button class="secondary" name="mode" value="off">投函判定・通知を停止</button></form>')
        transport = "ntfy設定済み" if notification_configured else "ntfy未設定（スマホ通知なし）"
        reference_panel = f'<h3 id="reference">空の基準画像</h3><div class="panel"><p>{mode} / {transport}</p>' + detail + '</div>'
    reason = REASONS.get(latest["reason"], latest["reason"]) if latest else None
    configured_revision = observation["revision"] if observation and observation["threshold"] is not None else "uncalibrated-v1"
    if latest and state["occupancy"]=="UNKNOWN" and state["last_known"]=="UNKNOWN" and (
            latest["occupancy"]!="UNKNOWN"
            or (observation_enabled and latest.get("detector_revision")!=configured_revision)
            or (activated and latest["slot"]<slot_key(activated))):
        reason = "設定変更後の定時撮影を待っています。"
    display_occupancy=state["occupancy"]
    preview_label=""
    if observation and observation.get("latest_preview"):
        preview=observation["latest_preview"]
        if latest.get("detector_revision")!=configured_revision or state["occupancy"]!=latest["occupancy"]:
            display_occupancy=preview["occupancy"]
            reason=REASONS.get(preview["reason"],preview["reason"])
            preview_label='<p class="label">現在の設定で再判定した結果です。過去の判定記録・通知は変更せず、次回の定時撮影から通常の通知処理を行います。</p>'
    history = "".join(f'<li>{esc(local_time(r["slot"]))} — 撮影時: {esc(occupancy.get(r["occupancy"],r["occupancy"]))} '+
                      (f'<a href="{img_url(r)}?view=bright">補正表示</a> / <a href="{img_url(r)}">補正前</a>' if r["has_image"] else "")+esc(score_text(r))+
                      (f' / <a href="{img_url(r)}?view=difference">差分画像</a>' if observation and observation["scores"].get(r["slot"]) is not None else "")+
                      reference_form(r)+"</li>" for r in rows)
    prev = f'<a href="/mailbox/?page={number-1}">前へ</a>' if number>1 else "<span></span>"
    nxt = f'<a href="/mailbox/?page={number+1}">次へ</a>' if more else "<span></span>"
    def stat(label,value):
        return f'<div><span class="label">{esc(label)}</span><span class="value">{esc(value)}</span></div>'
    values = "".join((stat("最終撮影 (JST)",local_time(latest["slot"]) if latest else None),
                      stat("次回撮影 (JST)",next_slot(now).strftime("%Y/%m/%d %H:%M")),
                      stat("電池電圧 (mV)",latest["battery"] if latest else None),
                      stat("推定残量 (%)",battery_percent),
                      stat("Wi-Fi RSSI (dBm)",latest["rssi"] if latest else None)))
    manual_panel = ""
    if manual:
        manual_values = "".join((stat("受信時刻 (JST)",local_time(manual["received"])),stat("電池電圧 (mV)",manual["battery"]),stat("Wi-Fi RSSI (dBm)",manual["rssi"])))
        manual_panel = f'<h3>手動撮影（テスト）</h3><div class="panel"><p>定時撮影・郵便物判定・未着監視には反映しません。低電圧の充電警告のみ通知します。</p><img class="image" alt="手動撮影画像（カラー輝度補正・向き補正）" src="/mailbox/images/manual?view=bright"><p class="label">カラー・向き補正 · <a href="/mailbox/images/manual">補正前の画像（元の向き）</a></p><div class="grid">{manual_values}</div></div>'
    battery_warning = '<p class="panel">電池電圧低下：充電してください。</p>' if state.get("battery_health")=="LOW" else ""
    extras = operations_panel(state,now,notification_configured)
    monitor_label = "停止中" if activated is None else "有効" if now>=activated else "開始予定"
    return page("Mailbox Monitor", f"""<header><h1>Mailbox Monitor</h1><form action="/mailbox/logout" method="post"><button>ログアウト</button></form></header><nav class="tabs"><a href="#latest">最新</a><a href="#statistics">統計</a><a href="#history">履歴</a><a href="#settings">設定</a></nav>
<div class="panel" id="latest"><span class="label">最後の画像による判定</span><span class="value">{esc(occupancy.get(display_occupancy))}</span>{preview_label}
<p>通信: {esc(health.get(state["health"]))} / 監視: {monitor_label}</p>
<p>定時撮影時の最終正常判定: {esc(occupancy.get(state["last_known"]))} / 判定理由: {esc(reason)}</p>
{image}<div class="grid">{values}</div></div>
{battery_warning}<h2>本日の撮影状況 (JST)</h2><div class="slots">{"".join(tiles)}</div>
{extras[0]}<h2 id="history">撮影履歴 (30日)</h2><ul class="history">{history}</ul><nav>{prev}<span>{number}</span>{nxt}</nav>
<section id="settings"><h2>設定</h2>{extras[1]}{reference_panel}{manual_panel}{extras[2]}</section>""")

def trend_chart(series, key, unit, now):
    from datetime import timedelta
    start=now-timedelta(days=7)
    points=[(datetime.fromisoformat(r["slot"]),r[key]) for r in series if r[key] is not None]
    if not points:
        return '<p class="label">データなし</p>'
    low=min(v for _,v in points)
    high=max(v for _,v in points)
    pad=max(1, (high-low)*.08)
    lo,hi=low-pad,high+pad
    def xy(t,v):
        return (42+max(0,min(1,(t-start).total_seconds()/604800))*266, 100-(v-lo)/(hi-lo)*82)
    coords=[xy(t,v) for t,v in points]
    path=""
    for i,(x,y) in enumerate(coords):
        cmd="M" if i==0 or next_slot(points[i-1][0]) != points[i][0] else "L"
        path+=f"{cmd}{x:.1f} {y:.1f} "
    dots="".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.5"/>' for x,y in coords)
    return (f'<p class="label">最新 {points[-1][1]} {unit} · 最小 {low} / 最大 {high}</p>'
            f'<svg class="chart" viewBox="0 0 320 125" role="img" aria-label="{esc(unit)} 7日間の推移"><line x1="42" y1="100" x2="308" y2="100"/>'
            f'<line x1="42" y1="18" x2="308" y2="18"/><text x="2" y="22">{hi:.0f}</text><text x="2" y="100">{lo:.0f}</text>'
            f'<path d="{path}"/>{dots}<text x="42" y="118">7日前</text><text x="282" y="118">現在</text></svg>')


def occupancy_charts(data, now):
    """Historical capture decisions only: never reinterpret UNKNOWN as EMPTY."""
    from datetime import timedelta
    hours = (8, 10, 12, 14, 16, 18, 20, 21)
    start = now.astimezone(JST).date() - timedelta(days=6)
    by_slot = {r["slot"]: r["occupancy"] for r in data.get("occupancy_series", [])}
    header = '<div class="occupancy-grid"><span></span>' + ''.join(
        f'<span class="label" style="text-align:center">{h:02d}</span>' for h in hours)
    cells = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        cells.append(f'<span class="label">{day:%m/%d}</span>')
        for h in hours:
            slot = slot_key(datetime(day.year, day.month, day.day, h, tzinfo=JST))
            status = by_slot.get(slot)
            if status not in ("EMPTY", "OCCUPIED", "UNKNOWN"):
                status = "MISSING"
            label = {"EMPTY":"郵便物なし","OCCUPIED":"郵便物あり",
                     "UNKNOWN":"判定不能","MISSING":"未撮影"}[status]
            cells.append(f'<span class="occupancy-cell" data-state="{status}" '
                         f'title="{day:%m/%d} {h:02d}:00 {label}" '
                         f'aria-label="{day:%m/%d} {h:02d}:00 {label}"></span>')
    legend = ('<div class="occupancy-legend label">'
              '<span><i class="occupancy-key" style="background:#3f9a80"></i>郵便物なし</span>'
              '<span><i class="occupancy-key" style="background:#d69b40"></i>郵便物あり</span>'
              '<span>斜線：判定不能 / 空白：未撮影</span></div>')
    timeline = ('<h3>郵便物の有無（直近7日）</h3>'
                '<div role="group" aria-label="直近7日間の撮影時刻別郵便物状態">'
                + header + ''.join(cells) + '</div></div>' + legend)
    counts = {h: 0 for h in hours}
    previous = None
    for row in data.get("occupancy_30d", []):
        current = row["occupancy"]
        if (previous is not None and current == "OCCUPIED"
                and previous["occupancy"] == "EMPTY"
                and previous["detector_revision"] == row["detector_revision"]
                and next_slot(datetime.fromisoformat(previous["slot"])) ==
                    datetime.fromisoformat(row["slot"])):
            hour = datetime.fromisoformat(row["slot"]).astimezone(JST).hour
            if hour in counts:
                counts[hour] += 1
        previous = row
    maximum = max(counts.values(), default=0)
    bars = ''.join(
        f'<div class="delivery-bar" title="{h:02d}時検出 {counts[h]}回">'
        f'<span class="label">{counts[h]}</span>'
        f'<div class="bar" style="height:{(counts[h]/maximum*78 if maximum else 0):.1f}px"></div></div>'
        for h in hours)
    labels = ''.join(f'<span>{h:02d}</span>' for h in hours)
    distribution = ('<h3>投函を検出した時間帯（直近30日）</h3>'
                    '<div class="delivery-bars" role="img" aria-label="時間帯別投函検出回数">'
                    + bars + '</div><div class="delivery-hours">' + labels + '</div>'
                    '<p class="label">「なし→あり」が連続する定時撮影で確認された回数。'
                    '判定不能・未撮影・設定変更をまたぐ変化は集計しません。'
                    '実際の投函時刻は前回撮影から検出時刻までの間です。</p>')
    return timeline + distribution

def operations_panel(state,now,notification_configured):
    data=state.get("statistics",{"series":[],"expected":0,"received":0,"notices":[]})
    n,ok=data["expected"],data["received"]
    rate=f"{ok/n*100:.1f}% ({ok}/{n})" if n else "集計対象なし"
    days=data.get("warning_days")
    forecast=("3.6Vまでの参考予測：約 "+str(days)+" 日（直近の電圧低下傾向を外挿）") if days is not None else "3.6Vまでの参考予測：安定した実測データ不足"
    stats=(f'<h2 id="statistics">7日間の統計</h2><div class="panel"><span class="label">定時撮影成功率（現在の監視期間・期限経過枠）</span><span class="value">{rate}</span>'+
           occupancy_charts(data,now)+
           '<h3>電池電圧</h3>'+trend_chart(data["series"],"battery","mV",now)+
           '<h3>Wi-Fi RSSI</h3>'+trend_chart(data["series"],"rssi","dBm",now)+
           f'<p class="label">{esc(forecast)}。電池寿命・残量を保証する値ではありません。</p></div>')
    active=bool(state["activated"])
    status=("開始予定 "+local_time(state["activated"]) if datetime.fromisoformat(state["activated"])>now else "監視中") if active else "停止中"
    action="stop" if active else "start"
    button="監視を停止" if active else "監視を開始"
    style="danger" if active else ""
    settings=(f'<h3>監視のオン・オフ</h3><div class="panel"><span class="badge">{esc(status)}</span>'
              '<p class="label">停止中も写真の受信・保存と電池警告は継続。再開は次の定時撮影から。</p>'
              f'<form method="post" action="/mailbox/monitor/{action}"><button class="{style}">{button}</button></form></div>')
    names={"arrival":"投函","addition":"追加投函","unknown":"判定不能","offline":"通信途絶","recovered":"通信復帰","low_battery":"電池低下","test":"試験通知"}
    items=""
    for row in data["notices"]:
        status="送信済（ntfy受付）" if row["sent"] else "取消" if row["cancelled"] else f'再試行待ち（{row["attempts"]}回失敗）' if row["attempts"] else "送信待ち"
        items+=f'<li><strong>{esc(names.get(row["event"],row["event"]))}</strong> · {esc(status)}<span class="label">{esc(local_time(row["slot"]))}</span></li>'
    test='<form method="post" action="/mailbox/notifications/test"><button>スマホに試験通知を送る</button></form>' if notification_configured else '<p class="notice">ntfy未設定。サーバーの通知設定が必要です。</p>'
    notices=('<h3 id="notifications">通知設定・通知履歴</h3><div class="panel">'+test+
             '<p class="label">最新20件。試験通知の有効期限は10分。送信済はサーバー受付までを示し、スマホ到達は試験通知で確認してください。</p><ul>'+
             (items or '<li>通知履歴なし</li>')+'</ul></div>')
    return stats,settings,notices
