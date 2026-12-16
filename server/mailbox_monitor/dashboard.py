"""HTML rendering only; no storage, authentication or external services."""
from datetime import datetime
from html import escape
from urllib.parse import quote
from .domain import JST, GRACE, slots, slot_key, next_slot

CSS = """
:root{color-scheme:light dark;font:16px system-ui;--line:#8885;--panel:#8881}
body{max-width:800px;margin:auto;padding:1rem;line-height:1.5}header{display:flex;justify-content:space-between;align-items:center;gap:1rem}h1{font-size:1.5rem}h2{font-size:1rem;margin-top:1.5rem}.panel{border:1px solid var(--line);border-radius:12px;padding:1rem;margin:.8rem 0}.image{width:100%;height:auto;border-radius:8px;display:block}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem}.slots{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.5rem}.slot{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:.5rem;text-align:center;font-size:.85rem}.label{display:block;opacity:.75;font-size:.8rem}.value{font-size:1.15rem;font-weight:600;overflow-wrap:anywhere}li{padding:.45rem 0;border-bottom:1px solid var(--line)}button,input{font:inherit;padding:.5rem}a{color:inherit}nav{display:flex;justify-content:space-between}label{display:block;margin:1rem 0}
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
    "red_difference_unusable": "画像が暗い、低コントラスト、またはサイズ不一致。",
}

def esc(v):
    return escape(str(v if v is not None else "—"))

def local_time(iso):
    return datetime.fromisoformat(iso).astimezone(JST).strftime("%Y/%m/%d %H:%M")

def page(title, body):
    return f'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style>{body}</html>'

def render_login():
    return page("Mailbox Login", """<h1>Mailbox Monitor</h1><div class="panel"><form action="/mailbox/login" method="post">
<label>ユーザー名 <input name="user" autocomplete="username" required></label>
<label>パスワード <input name="password" type="password" autocomplete="current-password" required></label>
<button type="submit">ログイン</button></form></div>""")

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
        tiles.append(f'<div class="slot">{slot:%H:%M}<span class="label">{status}</span></div>')
    occupancy = {"EMPTY":"郵便物なし","OCCUPIED":"郵便物あり","UNKNOWN":"判定不能"}
    health = {"NORMAL":"正常","DEGRADED":"1回未着","OFFLINE":"通信途絶","UNKNOWN":"未確定"}
    if not latest:
        image = "<p>まだ写真が届いていません。撮影時刻の後にページを更新してください。</p>"
    elif not latest["has_image"]:
        image = "<p>閲覧可能な画像なし（写真の保存期間は30日です）</p>"
    else:
        url = img_url(latest)
        image = f'<img class="image" alt="最新撮影画像（赤色照明補正・向き補正）" src="{url}?view=bright"><p class="label">赤色照明・向き補正 · <a href="{url}">補正前の画像（元の向き）</a></p>'
    observation = state.get("observation") if observation_enabled else None
    def reference_form(row):
        if not observation_enabled or not row or not row["has_image"]:
            return ""
        key = quote(row["slot"], safe="")
        return (f'<form method="post" action="/mailbox/reference/set/{key}">'
                '<label><input type="checkbox" required> 空の郵便受けであることを確認</label>'
                '<button>この画像を空の基準画像に設定</button></form>')
    def score_text(row):
        if not observation or not row or not row["has_image"]:
            return ""
        score = observation["scores"].get(row["slot"])
        return " · 差分率 " + (f"{score:.2f}%" if score is not None else "計測不能")
    if observation_enabled:
        image += f'<p>{esc(score_text(latest))}</p>' + reference_form(latest)
    reference_panel = ""
    if observation_enabled:
        detail = '<p>未登録。空の写真を選択してください。</p>'
        if observation:
            detail = (f'<p>基準撮影: {esc(local_time(observation["slot"]))}</p>'
                      '<img class="image" alt="空の基準画像" src="/mailbox/images/reference?view=bright">'
                      '<form method="post" action="/mailbox/reference/clear"><label><input type="checkbox" required> 基準画像を解除する</label><button>解除</button></form>')
        mode = "差分率観測のみ"
        if observation:
            threshold = observation["threshold"]
            mode = "差分判定有効（試験運用）" if threshold is not None else mode
            value = threshold if threshold is not None else 10
            detail += (f'<form method="post" action="/mailbox/reference/notification">'
                       f'<label>投函判定の差分率 (%) <input type="number" name="threshold" min="0.1" max="100" step="0.1" value="{esc(value)}" required></label>'
                       '<p>10%は暫定値。回収は設定値の半分以下。次の定時撮影から適用。</p>'
                       '<button name="mode" value="on">差分判定・通知を有効化</button></form>'
                       '<form method="post" action="/mailbox/reference/notification"><button name="mode" value="off">投函判定・通知を停止</button></form>')
        transport = "ntfy設定済み" if notification_configured else "ntfy未設定（スマホ通知なし）"
        reference_panel = f'<h2>空の基準画像</h2><div class="panel"><p>{mode} / {transport}</p>' + detail + '</div>'
    reason = REASONS.get(latest["reason"], latest["reason"]) if latest else None
    history = "".join(f'<li>{esc(local_time(r["slot"]))} — {esc(occupancy.get(r["occupancy"],r["occupancy"]))} '+
                      (f'<a href="{img_url(r)}?view=bright">補正表示</a> / <a href="{img_url(r)}">補正前</a>' if r["has_image"] else "")+esc(score_text(r))+reference_form(r)+"</li>" for r in rows)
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
        manual_panel = f'<h2>手動撮影（テスト）</h2><div class="panel"><p>定時撮影・郵便物判定・未着監視には反映しません。低電圧の充電警告のみ通知します。</p><img class="image" alt="手動撮影画像（赤色照明補正・向き補正）" src="/mailbox/images/manual?view=bright"><p class="label">赤色照明・向き補正 · <a href="/mailbox/images/manual">補正前の画像（元の向き）</a></p><div class="grid">{manual_values}</div></div>'
    battery_warning = '<p class="panel">電池電圧低下：充電してください。</p>' if state.get("battery_health")=="LOW" else ""
    return page("Mailbox Monitor", f"""<header><h1>Mailbox Monitor</h1><form action="/mailbox/logout" method="post"><button>ログアウト</button></form></header>
<div class="panel"><span class="label">最後の画像による判定</span><span class="value">{esc(occupancy.get(state["occupancy"]))}</span>
<p>通信: {esc(health.get(state["health"]))} / 監視: {"有効" if activated and now>=activated else "開始前"}</p>
<p>最終正常判定: {esc(occupancy.get(state["last_known"]))} / 判定理由: {esc(reason)}</p>
{image}<div class="grid">{values}</div></div>
{battery_warning}{reference_panel}{manual_panel}<h2>本日の撮影状況 (JST)</h2><div class="slots">{"".join(tiles)}</div>
<h2>撮影履歴 (30日)</h2><ul>{history}</ul><nav>{prev}<span>{number}</span>{nxt}</nav>""")
