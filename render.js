/* 共享渲染器：浏览器(admin.html) 与 Node(一致性测试) 共用
   必须与 build.py 的 render() 输出逐字节一致 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.DeviceRender = factory();
}(typeof self !== "undefined" ? self : this, function () {
  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
  }
  function fmt(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  function pad(n) { return n < 10 ? "0" + n : "" + n; }
  function addMonths(d, m) {
    var y = d.getFullYear() + Math.floor((d.getMonth() + m) / 12);
    var mo = ((d.getMonth() + m) % 12 + 12) % 12;
    var day = Math.min(d.getDate(), 28);
    return new Date(y, mo, day);
  }
  function iso(d) { return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()); }

  function warranty(dev, today) {
    var p = String(dev.mfg).split("-");
    var mfg = new Date(+p[0], +p[1] - 1, +p[2]);
    var until = addMonths(mfg, +dev.warrantyMonths);
    var days = Math.round((until - today) / 86400000);
    if (days >= 0) {
      return { cls: "ok", pill: "在保", ncls: "", until: until, days: days,
        txt: "整机保修至 <b>" + iso(until) + "</b>，还剩 " + days + " 天 · 非人为损坏免费维修。" };
    }
    return { cls: "warn", pill: "已过保", ncls: "warn", until: until, days: days,
      txt: "整机保修已于 <b>" + iso(until) + "</b> 到期（" + Math.floor(-days / 30) + " 个月）· 可付费维修，先按 06 故障自查判断。" };
  }

  var GENERIC = [
    ["急停与安全门", "急停按钮按下可停机，安全门/光栅有效"],
    ["防护与标识", "防护罩齐全，警示标识清晰无破损"],
    ["线缆与接地", "电源线无破损，接地可靠，无临时接线"],
    ["现场环境", "设备周边通道畅通，无积液、无杂物堆放"]
  ];

  function checkItems(model) {
    var items = [];
    model.maintenance.forEach(function (m) {
      if (m[1] === "每班" || m[1] === "每天" || m[1] === "每日") items.push([m[0], m[2]]);
    });
    return items.concat(GENERIC);
  }

  function render(opts) {
    var dev = opts.dev, model = opts.model, site = opts.site, models = opts.models;
    var today = opts.today || new Date();
    var BASE_URL = site.baseUrl.replace(/\/+$/, "");
    var w = warranty(dev, today);

    var guide = model.guide.map(function (g, i) {
      return '<div class="grp"><div class="n">' + (i + 1) + '</div><h3>' + esc(g.title) +
        '</h3><ol class="steps">' + g.steps.map(function (s) { return "<li>" + esc(s) + "</li>"; }).join("") +
        "</ol></div>";
    }).join("");

    var faults = model.faults.map(function (f) {
      return '<div class="fx"><button class="fx-q" type="button"><span class="s"></span>' + esc(f.q) +
        '<span class="c"></span></button><div class="fx-a">' +
        '<div class="fx-row"><b>可能原因</b><p>' + esc(f.cause) + '</p></div>' +
        '<div class="fx-row"><b>处理方法</b><p>' + esc(f.fix) + '</p></div>' +
        '<a class="fx-call" href="tel:' + esc(site.hotline) + '">按此处理仍不行 → 一键报修</a></div></div>';
    }).join("");

    var parts = model.parts.map(function (p) {
      return '<div class="part"><span class="n">' + esc(p[0]) + '</span><span class="c">' + esc(p[1]) +
        '</span><span class="r">' + esc(p[2]) + "</span></div>";
    }).join("");

    var vids = (model.videos || []).map(function (v) {
      var inner = v.k === "embed"
        ? '<iframe src="' + esc(v.s) + '" allowfullscreen loading="lazy"></iframe>'
        : '<video controls preload="metadata" playsinline src="' + esc(v.s) + '"></video>';
      return '<div class="vid">' + inner + '<div class="vt">' + esc(v.t || "操作视频") + "</div></div>";
    }).join("");
    var videoHtml = vids ? '<div class="vids">' + vids + "</div>" : "";

    var docs = (model.docs || []).map(function (d) {
      return '<a class="doci" href="' + esc(d.s) + '" target="_blank" rel="noopener"><span class="ic">' +
        esc(d.k || "PDF") + '</span><div class="tx"><div class="t1">' + esc(d.t) + '</div><div class="t2">' +
        esc(d.n || "") + '</div></div><span class="go">打开</span></a>';
    }).join("");
    var docsHtml = docs || '<p style="font-size:13px;color:var(--muted)">暂无上传的作业文件</p>';

    var locked = model.locked.items.map(function (x) {
      return '<div class="doc"><div><div class="d1">' + esc(x[0]) + '</div><div class="d2">' + esc(x[1]) +
        '</div></div><a href="#">打开</a></div>';
    }).join("");

    var proc = Object.keys(models).map(function (k) { return models[k]; })
      .sort(function (a, b) { return (a.order || 99) - (b.order || 99); })
      .map(function (m) {
        return '<a href="../' + m.code + '/"' + (m.code === dev.code ? ' class="cur"' : "") + ">" +
          esc(m.short || m.name) + "</a>";
      }).join("");

    var tokens = {
      BRAND: esc(site.brand), CODE: esc(dev.code),
      NAME: esc(model.name), STAGE: esc(model.stage || ""), TAGLINE: esc(model.tagline),
      SERIAL: esc(dev.serial), LOCATION: esc(dev.location), RUNTIME: fmt(dev.runtime),
      WARRANTY_PILL: w.pill, WARRANTY_CLASS: w.cls, NOTICE_CLASS: w.ncls, NOTICE: w.txt,
      PROCESS: proc,
      INTRO: esc(model.intro),
      HIGHLIGHTS: model.highlights.map(function (h) { return '<span class="chip">' + esc(h) + "</span>"; }).join(""),
      SPECS: model.specs.map(function (s) { return "<div>" + esc(s[0]) + "</div><div>" + esc(s[1]) + "</div>"; }).join(""),
      GUIDE: guide,
      SAFETY: (model.safety || []).map(function (s) { return "<li>" + esc(s) + "</li>"; }).join(""),
      MAINT: model.maintenance.map(function (m) {
        return "<tr><td>" + esc(m[0]) + "</td><td>" + esc(m[1]) + "</td><td>" + esc(m[2]) + "</td></tr>";
      }).join(""),
      FAULTS: faults, PARTS: parts, VIDEOS: videoHtml, DOCS: docsHtml,
      LOCKED_DESC: esc(model.locked.desc), LOCKED_HINT: esc(model.locked.hint), LOCKED_ITEMS: locked,
      HOTLINE: esc(site.hotline), WECHAT_LABEL: esc(site.wechat),
      SERVICE_TIME: esc(site.serviceTime), UPDATED: site.updated, OWNER: esc(site.owner),
      SHORTURL: esc(site.shortUrlLabel + "/d/" + dev.code + "/"),
      BASE: esc(BASE_URL),
      ADMIN_HREF: esc((site.adminUrl || (BASE_URL + "/admin.html")) + "?code=" + dev.code),
      CHECK_JSON: JSON.stringify(checkItems(model))
    };
    return Object.keys(tokens).reduce(function (out, k) {
      return out.split("{{" + k + "}}").join(tokens[k]);
    }, opts.template);
  }

  return { render: render, warranty: warranty, checkItems: checkItems, esc: esc };
}));
