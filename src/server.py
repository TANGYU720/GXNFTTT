# -*- coding: utf-8 -*-
"""设备档案后台 · 账号 / 角色 / 审核发布 / 日志
纯标准库。python server.py → http://127.0.0.1:8787/admin.html
"""
import json, hashlib, os, re, secrets, shutil, sqlite3, subprocess, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, unquote

BASE = os.path.dirname(os.path.abspath(__file__)); os.chdir(BASE)
DB, CONF, PORT = "data.db", "config.json", 8787
ROLES = {"super": "超级管理员", "publisher": "审核发布", "editor": "内容编辑"}
EDIT_FIELDS = ("name", "stage", "tagline", "intro", "highlights", "specs", "guide", "safety",
               "maintenance", "faults", "parts", "videos", "docs", "locked")
DEV_FIELDS = ("serial", "location", "mfg", "warrantyMonths")

if not os.path.exists(CONF):
    json.dump({"publish": {"build": "python build.py",
                           "push": "powershell -NoProfile -ExecutionPolicy Bypass -File 推送.ps1"}},
              open(CONF, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
CFG = json.load(open(CONF, encoding="utf-8"))
now = lambda: time.strftime("%Y-%m-%d %H:%M:%S")


def db():
    c = sqlite3.connect(DB, timeout=10); c.row_factory = sqlite3.Row; return c


def hash_pwd(p, s):
    return hashlib.pbkdf2_hmac("sha256", p.encode(), bytes.fromhex(s), 120000).hex()


def init_db():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE,
      pwd TEXT, salt TEXT, role TEXT, scope TEXT, active INTEGER DEFAULT 1, created TEXT, last_login TEXT);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER, exp INTEGER, ip TEXT);
    CREATE TABLE IF NOT EXISTS drafts(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, uid INTEGER,
      username TEXT, data TEXT, note TEXT, status TEXT, created TEXT, updated TEXT);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, username TEXT,
      action TEXT, target TEXT, detail TEXT, ip TEXT);
    """)
    if not c.execute("SELECT 1 FROM users").fetchone():
        s = secrets.token_hex(8)
        c.execute("INSERT INTO users(username,pwd,salt,role,scope,active,created) VALUES(?,?,?,?,?,1,?)",
                  ("admin", hash_pwd("admin123", s), s, "super", None, now()))
        print("  已创建超级管理员：admin / admin123（登录后请立即改密码）")
    c.commit(); c.close()


def audit(c, u, a, t, d, ip):
    c.execute("INSERT INTO audit(ts,username,action,target,detail,ip) VALUES(?,?,?,?,?,?)",
              (now(), u, a, t, d, ip))


def load_cfg(): return json.load(open("devices.json", encoding="utf-8"))


def me(h):
    ck = SimpleCookie(h.headers.get("Cookie", ""))
    if "sid" not in ck: return None
    c = db()
    r = c.execute("SELECT s.exp,u.* FROM sessions s JOIN users u ON u.id=s.uid WHERE s.token=?",
                  (ck["sid"].value,)).fetchone()
    c.close()
    if not r or r["exp"] < int(time.time()) or not r["active"]: return None
    d = dict(r); d["scope"] = json.loads(d["scope"]) if d["scope"] else None; return d


def can_edit(u, code):
    if not u or u["role"] not in ("super", "publisher", "editor"): return False
    if u["role"] == "super" or u["scope"] is None: return True
    return code in u["scope"]


class H(BaseHTTPRequestHandler):
    server_version = "NFArchive/2.0"
    def log_message(self, *a): pass

    def j(self, o, code=200):
        b = json.dumps(o, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}
    def ip(self): return self.client_address[0]

    # ---------------- GET ----------------
    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        u = me(self)
        if p == "/api/me":
            if not u: return self.j({"ok": False}, 401)
            return self.j({"ok": True, "user": {"username": u["username"], "role": u["role"],
                          "roleName": ROLES[u["role"]], "scope": u["scope"]}})
        if p == "/api/devices":
            if not u: return self.j({"ok": False}, 401)
            cfg = load_cfg(); c = db()
            pend = {r["code"]: dict(r) for r in c.execute("SELECT code,status,username,updated FROM drafts WHERE status IN ('draft','submitted')")}
            c.close()
            out = []
            for d in cfg["devices"]:
                m = cfg["models"][d["model"]]
                dr = pend.get(d["code"])
                own = c and dr and dr["username"] == u["username"]
                out.append({"code": d["code"], "name": m["name"], "stage": m.get("stage", ""),
                            "serial": d["serial"], "location": d["location"],
                            "canEdit": can_edit(u, d["code"]),
                            "draft": (dr["status"] if (own or u["role"] in ("super", "publisher")) and dr else None),
                            "draftBy": dr["username"] if dr else None})
            return self.j({"ok": True, "devices": out})
        if p.startswith("/api/device/"):
            if not u: return self.j({"ok": False}, 401)
            code = p.split("/")[-1]; cfg = load_cfg()
            dev = next((x for x in cfg["devices"] if x["code"] == code), None)
            if not dev: return self.j({"ok": False, "error": "无此设备"}, 404)
            m = cfg["models"][dev["model"]]
            c = db()
            dr = c.execute("SELECT * FROM drafts WHERE code=? AND status IN ('draft','submitted') ORDER BY id DESC", (code,)).fetchone()
            c.close()
            return self.j({"ok": True, "dev": dev, "model": m, "site": cfg["site"], "models": cfg["models"],
                           "canEdit": can_edit(u, code),
                           "draft": ({"data": json.loads(dr["data"]), "username": dr["username"],
                                      "status": dr["status"], "note": dr["note"]} if dr else None)})
        if p == "/api/pending":
            if not u or u["role"] not in ("super", "publisher"): return self.j({"ok": False}, 403)
            cfg = load_cfg(); c = db()
            rows = [dict(r) for r in c.execute("SELECT * FROM drafts WHERE status='submitted' ORDER BY updated DESC")]
            c.close()
            for r in rows:
                r["data"] = json.loads(r["data"])
                d = next((x for x in cfg["devices"] if x["code"] == r["code"]), None)
                if d:
                    r["name"] = cfg["models"][d["model"]]["name"]; r["current"] = {"dev": d, "model": cfg["models"][d["model"]]}
            return self.j({"ok": True, "items": rows})
        if p == "/api/users":
            if not u or u["role"] != "super": return self.j({"ok": False}, 403)
            c = db()
            rows = [dict(r) for r in c.execute("SELECT id,username,role,scope,active,created,last_login FROM users ORDER BY id")]
            c.close()
            for r in rows: r["scope"] = json.loads(r["scope"]) if r["scope"] else None
            return self.j({"ok": True, "users": rows, "roles": ROLES})
        if p == "/api/audit":
            if not u or u["role"] != "super": return self.j({"ok": False}, 403)
            c = db(); rows = [dict(r) for r in c.execute("SELECT * FROM audit ORDER BY id DESC LIMIT 300")]; c.close()
            return self.j({"ok": True, "audit": rows})
        if p == "/api/versions":
            if not u or u["role"] not in ("super", "publisher"): return self.j({"ok": False}, 403)
            os.makedirs("versions", exist_ok=True)
            fs = sorted(os.listdir("versions"), reverse=True)[:40]
            return self.j({"ok": True, "versions": fs})
        return self.static(p)

    # ---------------- POST ----------------
    def do_POST(self):
        try:
            return self._post()
        except Exception as e:
            import traceback; traceback.print_exc()
            return self.j({"ok": False, "error": "服务器异常：%s" % e}, 500)

    def _post(self):
        p = urlparse(self.path).path; u = me(self)
        if p == "/api/login":
            d = self.body(); c = db()
            r = c.execute("SELECT * FROM users WHERE username=? AND active=1", (d.get("username", ""),)).fetchone()
            if not r or hash_pwd(d.get("password", ""), r["salt"]) != r["pwd"]:
                audit(c, d.get("username", "?"), "登录失败", "-", "密码错误", self.ip()); c.commit(); c.close()
                return self.j({"ok": False, "error": "账号或密码错误"}, 401)
            tok = secrets.token_urlsafe(24)
            c.execute("INSERT INTO sessions(token,uid,exp,ip) VALUES(?,?,?,?)", (tok, r["id"], int(time.time()) + 43200, self.ip()))
            c.execute("UPDATE users SET last_login=? WHERE id=?", (now(), r["id"]))
            audit(c, r["username"], "登录", "-", "", self.ip()); c.commit(); c.close()
            b = json.dumps({"ok": True, "role": r["role"]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Set-Cookie", "sid=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=43200" % tok)
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
        if p == "/api/logout":
            c = db(); ck = SimpleCookie(self.headers.get("Cookie", ""))
            if "sid" in ck: c.execute("DELETE FROM sessions WHERE token=?", (ck["sid"].value,))
            c.commit(); c.close()
            self.send_response(200); self.send_header("Set-Cookie", "sid=; Path=/; Max-Age=0")
            self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}"); return
        if not u: return self.j({"ok": False, "error": "未登录"}, 401)

        if p == "/api/draft":
            d = self.body(); code = d.get("code"); cfg = load_cfg()
            if not can_edit(u, code): return self.j({"ok": False, "error": "无此设备编辑权限"}, 403)
            c = db()
            c.execute("UPDATE drafts SET status='superseded' WHERE code=? AND status IN ('draft','submitted')", (code,))
            c.execute("INSERT INTO drafts(code,uid,username,data,note,status,created,updated) VALUES(?,?,?,?,?,?,?,?)",
                      (code, u["id"], u["username"], json.dumps({"dev": d.get("dev"), "model": d.get("model")}, ensure_ascii=False),
                       d.get("note", ""), "draft", now(), now()))
            audit(c, u["username"], "保存草稿", code, "", self.ip()); c.commit(); c.close()
            return self.j({"ok": True})
        if p == "/api/submit":
            d = self.body(); code = d.get("code"); cfg = load_cfg()
            if not can_edit(u, code): return self.j({"ok": False, "error": "无权限"}, 403)
            c = db()
            r = c.execute("SELECT id FROM drafts WHERE code=? AND username=? AND status='draft' ORDER BY id DESC", (code, u["username"])).fetchone()
            if not r: return self.j({"ok": False, "error": "没有待提交的草稿"}, 400)
            c.execute("UPDATE drafts SET status='submitted', note=?, updated=? WHERE id=?", (d.get("note", ""), now(), r["id"]))
            audit(c, u["username"], "提交审核", code, d.get("note", ""), self.ip()); c.commit(); c.close()
            return self.j({"ok": True})
        if p == "/api/review":
            if u["role"] not in ("super", "publisher"): return self.j({"ok": False, "error": "无审核权限"}, 403)
            d = self.body(); did = d.get("id"); act = d.get("action")
            c = db()
            r = c.execute("SELECT * FROM drafts WHERE id=? AND status='submitted'", (did,)).fetchone()
            if not r: c.close(); return self.j({"ok": False, "error": "该条目已被处理"}, 400)
            if act == "reject":
                c.execute("UPDATE drafts SET status='rejected', note=? WHERE id=?", (d.get("comment", ""), did))
                audit(c, u["username"], "退回", r["code"], d.get("comment", ""), self.ip()); c.commit(); c.close()
                return self.j({"ok": True})
            # approve → 应用
            payload = json.loads(r["data"]); cfg = load_cfg()
            dev = next((x for x in cfg["devices"] if x["code"] == r["code"]), None)
            if not dev: c.close(); return self.j({"ok": False, "error": "设备已删除"}, 404)
            os.makedirs("versions", exist_ok=True)
            snap = "versions/devices-" + time.strftime("%Y%m%d-%H%M%S") + ".json"
            shutil.copy("devices.json", snap)
            if payload.get("dev"):
                for k in DEV_FIELDS:
                    if payload["dev"].get(k) not in (None, ""): dev[k] = payload["dev"][k]
            m = cfg["models"][dev["model"]]
            for k in EDIT_FIELDS:
                if payload.get("model") and k in payload["model"]: m[k] = payload["model"][k]
            json.dump(cfg, open("devices.json", "w", encoding="utf-8", newline=""), ensure_ascii=False, indent=2)
            c.execute("UPDATE drafts SET status='approved', updated=? WHERE id=?", (now(), did))
            audit(c, u["username"], "通过并发布", r["code"], r["username"], self.ip()); c.commit(); c.close()
            log = self.publish()
            return self.j({"ok": True, "log": log})
        if p == "/api/publish":
            if u["role"] != "super": return self.j({"ok": False, "error": "只有超级管理员可以发布"}, 403)
            return self.j({"ok": True, "log": self.publish()})
        if p == "/api/rollback":
            if u["role"] != "super": return self.j({"ok": False, "error": "无权限"}, 403)
            d = self.body(); f = d.get("file", "")
            if not re.match(r"^devices-[\d\-]+\.json$", f): return self.j({"ok": False, "error": "文件名非法"}, 400)
            src = os.path.join("versions", f)
            if not os.path.exists(src): return self.j({"ok": False, "error": "版本不存在"}, 404)
            shutil.copy("devices.json", "versions/before-rollback-" + time.strftime("%Y%m%d-%H%M%S") + ".json")
            shutil.copy(src, "devices.json")
            c = db(); audit(c, u["username"], "回滚", f, "", self.ip()); c.commit(); c.close()
            return self.j({"ok": True, "log": self.publish()})
        if p == "/api/users":
            if u["role"] != "super": return self.j({"ok": False}, 403)
            d = self.body(); c = db(); a = d.get("action")
            if a == "create":
                s = secrets.token_hex(8)
                try:
                    c.execute("INSERT INTO users(username,pwd,salt,role,scope,active,created) VALUES(?,?,?,?,?,1,?)",
                              (d["username"], hash_pwd(d["password"], s), s, d.get("role", "editor"),
                               json.dumps(d["scope"]) if d.get("scope") else None, now()))
                except sqlite3.IntegrityError:
                    c.close(); return self.j({"ok": False, "error": "账号已存在"}, 400)
                audit(c, u["username"], "新建账号", d["username"], d.get("role", ""), self.ip())
            elif a == "update":
                if d.get("password"):
                    s = secrets.token_hex(8)
                    c.execute("UPDATE users SET pwd=?,salt=? WHERE id=?", (hash_pwd(d["password"], s), s, d["id"]))
                if d.get("role"): c.execute("UPDATE users SET role=? WHERE id=?", (d["role"], d["id"]))
                if "scope" in d: c.execute("UPDATE users SET scope=? WHERE id=?", (json.dumps(d["scope"]) if d.get("scope") else None, d["id"]))
                if "active" in d: c.execute("UPDATE users SET active=? WHERE id=?", (1 if d["active"] else 0, d["id"]))
                audit(c, u["username"], "修改账号", str(d.get("id")), "", self.ip())
            elif a == "delete":
                c.execute("DELETE FROM users WHERE id=? AND username!='admin'", (d.get("id"),))
                audit(c, u["username"], "删除账号", str(d.get("id")), "", self.ip())
            c.commit(); c.close()
            return self.j({"ok": True})
        if p == "/api/upload":
            if u["role"] == "viewer": return self.j({"ok": False, "error": "无权限"}, 403)
            m = re.search(r"boundary=(.+)$", self.headers.get("Content-Type", ""))
            if not m: return self.j({"ok": False, "error": "需要 multipart"}, 400)
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            for part in raw.split(("--" + m.group(1)).encode()):
                if b"filename=" not in part: continue
                head, _, data = part.partition(b"\r\n\r\n")
                fn = re.search(rb'filename="([^"]+)"', head)
                if not fn: continue
                name = time.strftime("%Y%m%d") + "_" + secrets.token_hex(3) + "_" + re.sub(r"[^\w.\-]", "_", fn.group(1).decode("utf-8", "ignore"))
                os.makedirs("uploads", exist_ok=True)
                open(os.path.join("uploads", name), "wb").write(data.rstrip(b"\r\n"))
                c = db(); audit(c, u["username"], "上传", name, "", self.ip()); c.commit(); c.close()
                return self.j({"ok": True, "path": "uploads/" + name})
            return self.j({"ok": False, "error": "没有文件"}, 400)
        return self.j({"ok": False, "error": "not found"}, 404)

    def publish(self):
        out = []
        for step in (CFG["publish"]["build"], CFG["publish"]["push"]):
            try:
                r = subprocess.run(step, shell=True, capture_output=True, text=True, timeout=300)
                out.append({"cmd": step, "code": r.returncode, "log": (r.stdout or r.stderr or "")[-300:]})
            except Exception as e:
                out.append({"cmd": step, "code": -1, "log": str(e)})
        return out

    def static(self, p):
        if p in ("/", "/admin"): p = "/admin.html"
        fs = os.path.normpath(os.path.join(BASE, p.lstrip("/")))
        if not fs.startswith(BASE) or not os.path.isfile(fs):
            self.send_response(404); self.send_header("Content-Length", "0"); self.end_headers(); return
        ext = os.path.splitext(fs)[1].lower()
        ct = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
              ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
              ".svg": "image/svg+xml", ".png": "image/png", ".mp4": "video/mp4",
              ".pdf": "application/pdf"}.get(ext, "application/octet-stream")
        data = open(fs, "rb").read()
        self.send_response(200); self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)


if __name__ == "__main__":
    init_db()
    print("\n  设备档案后台已启动  http://127.0.0.1:%d/admin.html" % PORT)
    print("  局域网访问：把 127.0.0.1 换成本机 IP；Ctrl+C 停止\n")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
