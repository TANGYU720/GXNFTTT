# -*- coding: utf-8 -*-
"""设备一码一页 —— 静态站生成器"""
import json, sys, os, html, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)

try:
    import qrcode
    from qrcode.constants import ERROR_CORRECT_H
except ImportError:
    sys.exit("缺少依赖：pip install qrcode")

CFG = json.load(open("devices.json", encoding="utf-8"))
SITE, MODELS, DEVICES = CFG["site"], CFG["models"], CFG["devices"]
BASE_URL = SITE["baseUrl"].rstrip("/")
TEMPLATE = open("template.html", encoding="utf-8").read()
TODAY = datetime.date.today()
E = lambda s: html.escape(str(s), quote=True)

CHECK_GENERIC = [
    ("急停与安全门", "急停按钮按下可停机，安全门/光栅有效"),
    ("防护与标识", "防护罩齐全，警示标识清晰无破损"),
    ("线缆与接地", "电源线无破损，接地可靠，无临时接线"),
    ("现场环境", "设备周边通道畅通，无积液、无杂物堆放"),
]


def add_months(d, m):
    y, mo = d.year + (d.month - 1 + m) // 12, (d.month - 1 + m) % 12 + 1
    return datetime.date(y, mo, min(d.day, 28))


def qr_svg(text, border=4):
    q = qrcode.QRCode(error_correction=ERROR_CORRECT_H, border=border, box_size=1)
    q.add_data(text)
    q.make(fit=True)
    m = q.modules
    n = len(m)
    d = []
    for y, row in enumerate(m):
        x = 0
        while x < n:
            if row[x]:
                x0 = x
                while x < n and row[x]:
                    x += 1
                d.append("M%d %dh%dv1h-%dz" % (x0, y, x - x0, x - x0))
            else:
                x += 1
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" shape-rendering="crispEdges">'
            '<rect width="%d" height="%d" fill="#fff"/><path d="%s" fill="#0B1220"/></svg>' % (n, n, n, n, "".join(d)))


def page_url(code):
    return BASE_URL + "/d/" + code + "/"


def warranty(dev):
    mfg = datetime.date.fromisoformat(dev["mfg"])
    until = add_months(mfg, dev["warrantyMonths"])
    days = (until - TODAY).days
    if days >= 0:
        cls, pill = "ok", "在保"
        ncls = ""
        txt = ("整机保修至 <b>%s</b>，还剩 %d 天 · 非人为损坏免费维修。" % (until.isoformat(), days))
    else:
        cls, pill = "warn", "已过保"
        ncls = "warn"
        txt = ("整机保修已于 <b>%s</b> 到期（%d 个月）· 可付费维修，先按 06 故障自查判断。"
               % (until.isoformat(), -days // 30))
    return until, cls, pill, ncls, txt


def check_items(model):
    items = []
    for m in model["maintenance"]:
        if m[1] in ("每班", "每天", "每日"):
            items.append((m[0], m[2]))
    items += CHECK_GENERIC
    return items


def render(dev):
    model = MODELS[dev["model"]]
    until, cls, pill, ncls, notice = warranty(dev)

    guide = "".join(
        '<div class="grp"><div class="n">%d</div><h3>%s</h3><ol class="steps">%s</ol></div>'
        % (i, E(g["title"]), "".join("<li>%s</li>" % E(s) for s in g["steps"]))
        for i, g in enumerate(model["guide"], 1))

    faults = "".join(
        '<div class="fx"><button class="fx-q" type="button"><span class="s"></span>%s<span class="c"></span></button>'
        '<div class="fx-a"><div class="fx-row"><b>可能原因</b><p>%s</p></div>'
        '<div class="fx-row"><b>处理方法</b><p>%s</p></div>'
        '<a class="fx-call" href="tel:%s">按此处理仍不行 → 一键报修</a></div></div>'
        % (E(f["q"]), E(f["cause"]), E(f["fix"]), SITE["hotline"]) for f in model["faults"])

    parts = "".join('<div class="part"><span class="n">%s</span><span class="c">%s</span>'
                    '<span class="r">%s</span></div>' % (E(a), E(b), E(c)) for a, b, c in model["parts"])

    vids = []
    for v in model.get("videos", []):
        inner = ('<iframe src="%s" allowfullscreen loading="lazy"></iframe>' % E(v["s"])
                 if v.get("k") == "embed" else
                 '<video controls preload="metadata" playsinline src="%s"></video>' % E(v["s"]))
        vids.append('<div class="vid">%s<div class="vt">%s</div></div>' % (inner, E(v.get("t", "操作视频"))))
    video_html = '<div class="vids">%s</div>' % "".join(vids) if vids else ""

    docs = "".join(
        '<a class="doci" href="%s" target="_blank" rel="noopener"><span class="ic">%s</span>'
        '<div class="tx"><div class="t1">%s</div><div class="t2">%s</div></div>'
        '<span class="go">打开</span></a>'
        % (E(d["s"]), E(d.get("k", "PDF")), E(d["t"]), E(d.get("n", "")))
        for d in model.get("docs", []))
    docs_html = docs or '<p style="font-size:13px;color:var(--muted)">暂无上传的作业文件</p>'

    locked = "".join('<div class="doc"><div><div class="d1">%s</div><div class="d2">%s</div></div>'
                     '<a href="#">打开</a></div>' % (E(t), E(s)) for t, s in model["locked"]["items"])

    proc = []
    for m in sorted(MODELS.values(), key=lambda x: x.get("order", 99)):
        c = m["code"]
        proc.append('<a href="../%s/"%s>%s</a>' % (c, ' class="cur"' if c == dev["code"] else "", E(m.get("short", m["name"]))))

    rt = "{:,}".format(dev["runtime"])
    tokens = {
        "BRAND": E(SITE["brand"]), "CODE": E(dev["code"]),
        "NAME": E(model["name"]), "STAGE": E(model.get("stage", "")), "TAGLINE": E(model["tagline"]),
        "SERIAL": E(dev["serial"]), "LOCATION": E(dev["location"]), "RUNTIME": rt,
        "WARRANTY_PILL": pill, "WARRANTY_CLASS": cls, "NOTICE_CLASS": ncls, "NOTICE": notice,
        "PROCESS": "".join(proc),
        "INTRO": E(model["intro"]),
        "HIGHLIGHTS": "".join('<span class="chip">%s</span>' % E(h) for h in model["highlights"]),
        "SPECS": "".join('<div>%s</div><div>%s</div>' % (E(k), E(v)) for k, v in model["specs"]),
        "GUIDE": guide,
        "SAFETY": "".join("<li>%s</li>" % E(s) for s in model.get("safety", [])),
        "MAINT": "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (E(a), E(b), E(c)) for a, b, c in model["maintenance"]),
        "FAULTS": faults, "PARTS": parts, "VIDEOS": video_html, "DOCS": docs_html,
        "LOCKED_DESC": E(model["locked"]["desc"]), "LOCKED_HINT": E(model["locked"]["hint"]), "LOCKED_ITEMS": locked,
        "HOTLINE": E(SITE["hotline"]), "WECHAT_LABEL": E(SITE["wechat"]),
        "SERVICE_TIME": E(SITE["serviceTime"]), "UPDATED": SITE["updated"], "OWNER": E(SITE["owner"]),
        "SHORTURL": E(SITE["shortUrlLabel"] + "/d/" + dev["code"] + "/"),
        "BASE": E(BASE_URL),
        "CHECK_JSON": json.dumps(check_items(model), ensure_ascii=False, separators=(",", ":")),
    }
    out = TEMPLATE
    for k, v in tokens.items():
        out = out.replace("{{%s}}" % k, v)
    return out


def build_pages():
    os.makedirs(os.path.join(BASE, "qr"), exist_ok=True)
    for dev in DEVICES:
        d = os.path.join(BASE, "d", dev["code"])
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "index.html"), "w", encoding="utf-8", newline="").write(render(dev))
        open(os.path.join(BASE, "qr", dev["code"] + ".svg"), "w", encoding="utf-8", newline="").write(
            qr_svg(page_url(dev["code"])))


def build_app():
    manifest = {
        "name": SITE["brand"] + " 设备档案",
        "short_name": "设备档案",
        "start_url": BASE_URL + "/", "scope": BASE_URL + "/",
        "display": "standalone", "background_color": "#F4F6FA", "theme_color": "#0A1628",
        "icons": [{"src": BASE_URL + "/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"}],
    }
    json.dump(manifest, open("manifest.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    sw = """const C='nf-device-v2';
self.addEventListener('install',e=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET')return;
  e.respondWith(caches.open(C).then(c=>c.match(e.request).then(r=>{
    const net=fetch(e.request).then(resp=>{if(resp.ok)c.put(e.request,resp.clone());return resp;}).catch(()=>r);
    return r||net;
  })));
});
"""
    open("sw.js", "w", encoding="utf-8", newline="").write(sw)
    icon = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 192 192">'
            '<rect width="192" height="192" rx="40" fill="#0A1628"/>'
            '<rect x="46" y="58" width="100" height="76" rx="10" fill="none" stroke="#63A4FF" stroke-width="7"/>'
            '<path d="M68 90h56M68 110h34" stroke="#63A4FF" stroke-width="7" stroke-linecap="round"/>'
            '<circle cx="130" cy="110" r="7" fill="#F97316"/></svg>')
    open("icon.svg", "w", encoding="utf-8", newline="").write(icon)


def build_print():
    stickers = []
    for dev in DEVICES:
        model = MODELS[dev["model"]]
        stickers.append(
            '<div class="stk"><div class="qr">%s</div><div class="tx">'
            '<div class="bd">%s</div>'
            '<div class="md">%s<span>%s</span></div>'
            '<div class="sn">S/N %s</div>'
            '<div class="code">%s</div>'
            '<div class="tip">扫码看：操作指南 · 故障自查 · 报修</div>'
            '<div class="url">%s/d/%s/</div>'
            '</div></div>' % (qr_svg(page_url(dev["code"])), E(SITE["brand"]),
                              E(model["name"]), E(model.get("stage", "")),
                              E(dev["serial"]), E(dev["code"]),
                              E(SITE["shortUrlLabel"]), E(dev["code"])))
    pages = [stickers[i:i + 8] for i in range(0, len(stickers), 8)]
    body = "".join('<div class="page">%s</div>' % "".join(p) for p in pages)
    css = """
@page{size:A4;margin:0}
*{box-sizing:border-box}
body{margin:0;background:#e9ecf1;font-family:"Microsoft YaHei","PingFang SC",sans-serif;-webkit-print-color-adjust:exact}
.page{width:210mm;height:297mm;padding:10mm;display:grid;grid-template-columns:90mm 90mm;
  grid-template-rows:repeat(4,66mm);gap:3mm;background:#fff;margin:0 auto 8mm}
@media print{body{background:#fff}.page{margin:0;page-break-after:always}.page:last-child{page-break-after:auto}}
.stk{width:90mm;height:66mm;border:0.3mm dashed #c9cfd8;border-radius:2mm;padding:3.4mm;
  display:flex;gap:3.4mm;align-items:center;overflow:hidden;background:#fff}
.qr{flex:0 0 34mm;width:34mm;height:34mm}
.qr svg{width:100%;height:100%;display:block}
.tx{flex:1;min-width:0}
.bd{font-size:2.4mm;color:#8a94a3;letter-spacing:.06em}
.md{font-size:6.2mm;font-weight:800;letter-spacing:-.02em;line-height:1.15;margin-top:1mm;color:#0B1220}
.md span{font-size:2.9mm;font-weight:600;color:#3d4a5c;margin-left:1.6mm;letter-spacing:0}
.sn{font-size:2.6mm;color:#5a6678;font-family:Consolas,monospace;margin-top:.8mm}
.code{display:inline-block;margin-top:2mm;font-size:5mm;font-weight:800;letter-spacing:.18em;
  font-family:Consolas,monospace;color:#1657E8;border:0.3mm solid #c7d8f8;background:#f5f9ff;
  border-radius:1.2mm;padding:.6mm 2mm}
.tip{font-size:2.5mm;color:#3d4a5c;margin-top:1.8mm;line-height:1.5;white-space:nowrap}
.url{font-size:2.2mm;color:#9aa4b4;font-family:Consolas,monospace;margin-top:.6mm}
"""
    doc = ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>设备二维码贴纸 · A4</title>'
           '<style>%s</style></head><body>%s</body></html>' % (css, body))
    open("print-a4.html", "w", encoding="utf-8", newline="").write(doc)


def build_index():
    rows, inw = [], 0
    for dev in DEVICES:
        model = MODELS[dev["model"]]
        until, cls, pill, _, _ = warranty(dev)
        inw += 1 if cls == "ok" else 0
        rows.append(
            '<tr><td><span class="code">%s</span></td>'
            '<td><div class="qr">%s</div></td>'
            '<td><b>%s</b><div class="mut">%s</div></td>'
            '<td class="mono">%s</td><td class="mono">%s</td>'
            '<td><span class="pill %s">%s</span><div class="mut">%s</div></td>'
            '<td>%s</td>'
            '<td><a class="go" href="d/%s/" target="_blank">打开页面</a></td></tr>'
            % (E(dev["code"]), qr_svg(page_url(dev["code"]), border=2),
               E(model["name"]), E(model.get("stage", "")), E(dev["serial"]), E(dev["mfg"]),
               cls, pill, until.isoformat(), E(dev["location"]), E(dev["code"])))
    css = """
*{box-sizing:border-box}
body{margin:0;background:#F4F6FA;color:#0B1220;font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
header{background:radial-gradient(120% 90% at 85% -10%,rgba(47,110,255,.45),rgba(47,110,255,0) 55%),linear-gradient(160deg,#0A1628,#14305C);color:#fff;padding:36px 40px 30px}
header h1{margin:0;font-size:24px;letter-spacing:-.02em;font-weight:800}
header p{margin:8px 0 0;color:rgba(255,255,255,.6);font-size:13.5px}
.stats{display:flex;gap:30px;margin-top:22px}
.stats div b{font-size:26px;font-weight:800;display:block;line-height:1}
.stats div span{font-size:12px;color:rgba(255,255,255,.55)}
main{max-width:1180px;margin:0 auto;padding:26px 40px 60px}
.bar{display:flex;gap:10px;align-items:center;margin-bottom:14px;flex-wrap:wrap}
.bar input{flex:1;min-width:220px;max-width:340px;border:1px solid #E6EAF1;background:#fff;border-radius:11px;
  padding:10px 14px;font-size:14px;outline:none}
.bar input:focus{border-color:#93B4F7;box-shadow:0 0 0 3px #EAF0FE}
.bar a{font-size:13.5px;font-weight:700;color:#1657E8;text-decoration:none;border:1px solid #D8E4FC;
  background:#F5F9FF;padding:10px 16px;border-radius:11px}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:16px;overflow:hidden;border:1px solid #E6EAF1}
th{text-align:left;font-size:11px;letter-spacing:.08em;color:#7A879C;font-weight:700;padding:14px;
  background:#F8FAFD;border-bottom:1px solid #E6EAF1;white-space:nowrap}
td{padding:12px 14px;border-bottom:1px solid #F1F4F9;font-size:13.5px;vertical-align:middle}
tr:last-child td{border-bottom:0}
tr:hover td{background:#FCFDFF}
.code{font-family:Consolas,monospace;font-weight:700;letter-spacing:.12em;color:#1657E8;
  background:#EDF3FF;border:1px solid #D8E4FC;border-radius:6px;padding:3px 7px;font-size:13px}
.mut{color:#8A97AB;font-size:12px;margin-top:2px}
.mono{font-family:Consolas,monospace;font-size:12.5px;color:#475569}
.qr{width:54px;height:54px}
.qr svg{width:100%;height:100%;display:block;border:1px solid #EEF2F7;border-radius:5px}
.pill{font-size:11px;font-weight:700;padding:3px 9px;border-radius:99px;display:inline-block}
.pill.ok{background:#ECFDF5;color:#0E9F6E;border:1px solid #CFF3E2}
.pill.warn{background:#FFF8EC;color:#C2410C;border:1px solid #FBD9A5}
.go{font-size:12.5px;color:#1657E8;text-decoration:none;font-weight:700;white-space:nowrap;
  border:1px solid #D8E4FC;padding:5px 11px;border-radius:99px;background:#F7FAFF}
.go:hover{background:#EDF3FF}
footer{color:#98A4B8;font-size:12px;margin-top:22px;line-height:1.9}
"""
    doc = ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
           '<meta name="viewport" content="width=device-width,initial-scale=1">'
           '<title>设备二维码台账 · %s</title><style>%s</style></head><body>'
           '<header><h1>%s · 设备二维码台账</h1>'
           '<p>一机一码 / 短链永久 / 内容随时改，二维码不变</p>'
           '<div class="stats"><div><b>%d</b><span>台设备</span></div><div><b>%d</b><span>类设备</span></div>'
           '<div><b>%d</b><span>在保中</span></div></div></header>'
           '<main><div class="bar"><input id="q" placeholder="搜索 短码 / 设备 / 序列号 / 位置">'
           '<a href="print-a4.html" target="_blank">打印 A4 贴纸（%d 张）</a></div>'
           '<table><thead><tr><th>短码</th><th>二维码</th><th>设备</th><th>序列号</th><th>出厂日期</th>'
           '<th>保修</th><th>安装位置</th><th></th></tr></thead><tbody id="tb">%s</tbody></table>'
           '<footer>二维码指向 <b>%s/d/短码/</b>，永久不变。<a href="admin.html" style="color:#1657E8">内容管理后台 →</a></footer>'
           '</main>'
           '<script>var q=document.getElementById("q"),r=[].slice.call(document.querySelectorAll("#tb tr"));'
           'q.oninput=function(){var v=q.value.trim().toLowerCase();r.forEach(function(t){'
           't.style.display=!v||t.innerText.toLowerCase().indexOf(v)>-1?"":"none"})}</script>'
           '</body></html>'
           % (E(SITE["brand"]), css, E(SITE["brand"]), len(DEVICES), len(MODELS), inw,
              len(DEVICES), "".join(rows), E(SITE["shortUrlLabel"])))
    open("index.html", "w", encoding="utf-8", newline="").write(doc)


if __name__ == "__main__":
    build_pages()
    build_print()
    build_app()
    build_index()
    print("生成完成：%d 个设备页 + %d 张二维码 + 贴纸 + 台账 + PWA" % (len(DEVICES), len(DEVICES)))
