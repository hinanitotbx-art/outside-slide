"""מחוץ לשקופית - Flask + SQLite. AI provider is pluggable (ai.py); default is a free placeholder."""
import os, io, json, sqlite3, secrets, hashlib, time
from flask import Flask, send_from_directory, jsonify, request, g, session, abort, Response
import extract, ai, rooms, threading
from dbw import Conn

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("DB_PATH", os.path.join(BASE, "data", "app.db"))
MAX_UPLOAD_MB = 25
app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")  # unset => admin disabled
IS_PROD = bool(os.environ.get("RENDER") or os.environ.get("PRODUCTION"))
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=IS_PROD, PERMANENT_SESSION_LIFETIME=3600*24*14)
if IS_PROD and not os.environ.get("SECRET_KEY"): raise SystemExit("SECRET_KEY must be set in production")
_HITS = {}
def rate_limited(key, limit, window):
    now = time.time(); h_ = [t for t in _HITS.get(key, []) if now - t < window]
    if len(h_) >= limit: _HITS[key] = h_; return True
    h_.append(now); _HITS[key] = h_; return False
def ip(): return (request.headers.get("X-Forwarded-For", request.remote_addr) or "").split(",")[0].strip()
@app.after_request
def sec_headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"; r.headers["X-Frame-Options"] = "DENY"; r.headers["Referrer-Policy"] = "same-origin"
    if IS_PROD: r.headers["Strict-Transport-Security"] = "max-age=31536000"
    return r

SCHEMA = """
CREATE TABLE IF NOT EXISTS codes(id INTEGER PRIMARY KEY, code_hash TEXT UNIQUE, label TEXT, expires_at REAL,
  revoked INTEGER DEFAULT 0, redeemed_by TEXT, quota INTEGER, used INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS decks(id INTEGER PRIMARY KEY, code_id INTEGER, filename TEXT, kind TEXT, slides_json TEXT,
  image_only INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, code_id INTEGER, deck_id INTEGER, category TEXT, spec_json TEXT,
  share_token TEXT UNIQUE, published INTEGER DEFAULT 0, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS game_requests(id INTEGER PRIMARY KEY, code_id INTEGER, text TEXT, match TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, share_token TEXT, game_title TEXT, text TEXT, source TEXT DEFAULT 'player', read INTEGER DEFAULT 0, created_at REAL);
"""
def db():
    if "db" not in g:
        g.db = Conn(DB); g.db.script(SCHEMA)
        try: g.db.execute("ALTER TABLE game_requests ADD COLUMN read INTEGER DEFAULT 0"); g.db.commit()
        except Exception: pass
    return g.db
@app.teardown_appcontext
def close(e):
    d = g.pop("db", None)
    if d: d.close()
def h(code): return hashlib.sha256(code.strip().encode()).hexdigest()
def page(n): return send_from_directory("static", n)

# ---------- pages
@app.get("/")
def index(): return page("index.html")
@app.get("/login")
def login(): return page("login.html")
@app.get("/create")
def create(): return page("create.html")
@app.get("/admin")
def admin_page(): return page("admin.html")
@app.get("/edit")
def edit_page(): return page("edit.html")
@app.get("/materials")
def materials(): return page("materials.html")
@app.get("/play/<token>")
def play(token): return page("play.html")

# ---------- creator auth
def current_creator():
    cid = session.get("creator_id"); 
    if not cid: return None
    r = db().execute("SELECT * FROM codes WHERE id=?", (cid,)).fetchone()
    if not r or r["revoked"] or (r["expires_at"] and r["expires_at"] < time.time()): return None
    return r
def need_creator():
    c = current_creator()
    if not c: abort(Response(json.dumps({"message": "נדרשת כניסה עם קוד יוצר תקף"}), 401, mimetype="application/json"))
    return c

@app.post("/api/creator/login")
def creator_login():
    if rate_limited("login:" + ip(), 10, 600): return jsonify(ok=False, message="יותר מדי ניסיונות. נסו שוב בעוד כמה דקות"), 429
    code = (request.get_json(silent=True) or {}).get("code", "")
    r = db().execute("SELECT * FROM codes WHERE code_hash=?", (h(code),)).fetchone() if code.strip() else None
    if not r: return jsonify(ok=False, message="הקוד שגוי"), 401
    if r["revoked"]: return jsonify(ok=False, message="הקוד בוטל"), 403
    if r["expires_at"] and r["expires_at"] < time.time(): return jsonify(ok=False, message="תוקף הקוד פג"), 403
    # one-time redemption: bind to a device token cookie on first use
    dev = request.cookies.get("dev") or secrets.token_urlsafe(16)
    if r["redeemed_by"] and r["redeemed_by"] != dev:
        return jsonify(ok=False, message="הקוד כבר נוצל ממכשיר אחר. פני לבעלת המוצר"), 403
    if not r["redeemed_by"]:
        db().execute("UPDATE codes SET redeemed_by=? WHERE id=?", (dev, r["id"])); db().commit()
    session["creator_id"] = r["id"]
    resp = jsonify(ok=True, redirect="/create")
    resp.set_cookie("dev", dev, max_age=3600*24*400, httponly=True, samesite="Lax")
    return resp

# ---------- admin
def need_admin():
    if not ADMIN_PASSWORD or not session.get("admin"):
        abort(Response(json.dumps({"message": "אין הרשאת מנהלת"}), 401, mimetype="application/json"))
@app.post("/api/admin/login")
def admin_login():
    if rate_limited("admin:" + ip(), 8, 600): return jsonify(ok=False, message="יותר מדי ניסיונות"), 429
    pw = (request.get_json(silent=True) or {}).get("password", "")
    if ADMIN_PASSWORD and secrets.compare_digest(pw, ADMIN_PASSWORD):
        session["admin"] = True; return jsonify(ok=True)
    return jsonify(ok=False, message="סיסמה שגויה או שהניהול לא הופעל"), 401
@app.get("/api/admin/codes")
def admin_codes():
    need_admin()
    rows = db().execute("SELECT id,label,expires_at,revoked,redeemed_by IS NOT NULL AS redeemed,quota,used FROM codes ORDER BY id DESC").fetchall()
    return jsonify([dict(r) for r in rows])
@app.post("/api/admin/codes")
def admin_new_code():
    need_admin(); j = request.get_json(silent=True) or {}
    code = "-".join(secrets.token_hex(2).upper() for _ in range(3))
    days = int(j.get("days", 30)); quota = j.get("quota")
    db().execute("INSERT INTO codes(code_hash,label,expires_at,quota,created_at) VALUES(?,?,?,?,?)",
                 (h(code), j.get("label", ""), time.time() + days * 86400, quota, time.time())); db().commit()
    return jsonify(code=code, note="הקוד מוצג פעם אחת בלבד")
@app.post("/api/admin/codes/<int:cid>/<action>")
def admin_code_action(cid, action):
    need_admin(); j = request.get_json(silent=True) or {}
    if action == "revoke": db().execute("UPDATE codes SET revoked=1 WHERE id=?", (cid,))
    elif action == "restore": db().execute("UPDATE codes SET revoked=0 WHERE id=?", (cid,))
    elif action == "extend": db().execute("UPDATE codes SET expires_at=COALESCE(expires_at,?)+? WHERE id=?", (time.time(), int(j.get("days", 30))*86400, cid))
    elif action == "release": db().execute("UPDATE codes SET redeemed_by=NULL WHERE id=?", (cid,))
    else: abort(404)
    db().commit(); return jsonify(ok=True)

@app.get("/api/admin/requests")
def admin_requests():
    need_admin()
    rows = db().execute("""SELECT gr.id, gr.text, gr.match, gr.created_at, gr.read, COALESCE(cd.label,'') AS who,
        'request' AS kind, NULL AS game_title FROM game_requests gr LEFT JOIN codes cd ON cd.id=gr.code_id
        UNION ALL
        SELECT id, text, NULL, created_at, read, 'שחקן/ית', 'feedback', game_title FROM feedback
        ORDER BY created_at DESC LIMIT 100""").fetchall()
    out = []
    for r in rows:
        d = dict(r); d["match_name"] = ai.CATEGORIES_BY_ID[d["match"]]["name"] if d["match"] in ai.CATEGORIES_BY_ID else None
        out.append(d)
    unread = db().execute("SELECT (SELECT COUNT(*) FROM game_requests WHERE read=0)+(SELECT COUNT(*) FROM feedback WHERE read=0) AS n").fetchone()
    return jsonify(items=out, unread=unread["n"])
@app.post("/api/admin/requests/read")
def admin_requests_read():
    need_admin()
    db().execute("UPDATE game_requests SET read=1"); db().execute("UPDATE feedback SET read=1"); db().commit()
    return jsonify(ok=True)
@app.post("/api/feedback")
def feedback_post():
    if rate_limited("fb:" + ip(), 5, 3600): return jsonify(message="יותר מדי הודעות. נסו שוב בעוד זמן מה"), 429
    j = request.get_json(silent=True) or {}
    text = (j.get("text") or "").strip()[:500]
    if len(text) < 3: return jsonify(message="כתבו כמה מילים"), 400
    tok = (j.get("share_token") or "").strip()[:20]
    title = None
    if tok:
        r = db().execute("SELECT json_extract(spec_json,'$.title') AS t FROM games WHERE share_token=?", (tok,)).fetchone()
        if r: title = r["t"]
    db().execute("INSERT INTO feedback(share_token,game_title,text,source,created_at) VALUES(?,?,?,?,?)",
                 (tok or None, title, text, "player", time.time())); db().commit()
    return jsonify(ok=True)

# ---------- upload / generate
@app.post("/api/upload")
def upload():
    c = need_creator(); f = request.files.get("file")
    if not f: return jsonify(message="לא נבחר קובץ"), 400
    data = f.read(); name = f.filename or "deck"
    if rate_limited("up:" + str(c["id"]), 20, 3600): return jsonify(message="יותר מדי העלאות בשעה האחרונה"), 429
    low = name.lower()
    if not ((low.endswith(".pptx") and data[:2] == b"PK") or (low.endswith(".pdf") and data[:5] == b"%PDF-")):
        return jsonify(message="סוגי קבצים נתמכים: PPTX או PDF תקינים"), 400
    try: kind, slides = extract.extract(name, data)
    except extract.BadFile as e: return jsonify(message=str(e)), 400
    sparse = [s["n"] for s in slides if len(s["text"].strip()) < 25 and s["images"] >= 1]
    image_only = int(sum(len(s["text"].strip()) for s in slides) < 40 or len(sparse) >= max(1, len(slides) // 2))
    vision_note = ""
    if sparse and ai.PROVIDER == "gemini":
        try:
            imgs = [(n, b) for n, b in extract.render_images(kind, data) if n in sparse]
            slides = ai.vision_fill(slides, imgs)
            vision_note = f"הטקסט נקרא מהתמונות ב-{len(imgs)} שקופיות בעזרת AI"; image_only = 0
        except ai.AIError as e: vision_note = str(e)
    cur = db().execute("INSERT INTO decks(code_id,filename,kind,slides_json,image_only,created_at) VALUES(?,?,?,?,?,?)",
                       (c["id"], name, kind, json.dumps(slides, ensure_ascii=False), image_only, time.time())); db().commit()
    return jsonify(deck_id=cur.lastrowid, filename=name, slides=len(slides), image_only=bool(image_only),
                   note=vision_note or ("המצגת מבוססת תמונות; נדרש ניתוח חזותי" if image_only else ""))
@app.get("/api/categories")
def categories(): return jsonify(ai.CATEGORIES)
@app.post("/api/suggest")
def suggest():
    c = need_creator(); j = request.get_json(silent=True) or {}
    d = db().execute("SELECT * FROM decks WHERE id=? AND code_id=?", (j.get("deck_id"), c["id"])).fetchone()
    if not d: abort(404)
    try: return jsonify(ai.suggest(json.loads(d["slides_json"]), j.get("pockets") or {}))
    except ai.AIError as e: return jsonify(message=str(e)), 503
JOBS = {}
def _run_job(jid, gid_args):
    cid, did, cat, slides, pockets = gid_args
    try:
        spec = ai.generate(cat, slides, pockets)
        tok = secrets.token_urlsafe(9); now = time.time()
        conn = Conn(DB)
        cur = conn.execute("INSERT INTO games(code_id,deck_id,category,spec_json,share_token,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                           (cid, did, cat, json.dumps(spec, ensure_ascii=False), tok, now, now))
        conn.execute("UPDATE codes SET used=used+1 WHERE id=?", (cid,)); conn.commit(); gid = cur.lastrowid; conn.close()
        JOBS[jid].update(status="done", game_id=gid, spec=spec)
    except ai.AIError as e: JOBS[jid].update(status="error", message=str(e))
    except Exception: JOBS[jid].update(status="error", message="אירעה שגיאה ביצירת המשחק. נסו שוב")
@app.post("/api/generate")
def generate():
    c = need_creator(); j = request.get_json(silent=True) or {}
    if c["quota"] is not None and c["used"] >= c["quota"]: return jsonify(message="נגמרה מכסת היצירה"), 403
    if rate_limited("gen:" + str(c["id"]), 15, 3600): return jsonify(message="יותר מדי יצירות בשעה האחרונה"), 429
    d = db().execute("SELECT * FROM decks WHERE id=? AND code_id=?", (j.get("deck_id"), c["id"])).fetchone()
    if not d: abort(404)
    cat = j.get("category")
    if cat not in ai.CATEGORIES_BY_ID: return jsonify(message="קטגוריה לא מוכרת"), 400
    for k in [k for k, v in JOBS.items() if time.time() - v["t"] > 3600]: del JOBS[k]
    jid = secrets.token_urlsafe(8); JOBS[jid] = {"status": "running", "cid": c["id"], "t": time.time()}
    threading.Thread(target=_run_job, args=(jid, (c["id"], d["id"], cat, json.loads(d["slides_json"]), j.get("pockets") or {})), daemon=True).start()
    return jsonify(job_id=jid)
@app.get("/api/jobs/<jid>")
def job(jid):
    c = need_creator(); r = JOBS.get(jid)
    if not r or r["cid"] != c["id"]: abort(404)
    return jsonify({k: v for k, v in r.items() if k in ("status", "game_id", "spec", "message")})
@app.get("/api/games")
def my_games():
    c = need_creator()
    rows = db().execute("SELECT id,category,published,share_token,json_extract(spec_json,'$.title') AS title FROM games WHERE code_id=? ORDER BY id DESC", (c["id"],)).fetchall()
    return jsonify([dict(r) for r in rows])
@app.route("/api/games/<int:gid>", methods=["GET", "PUT"])
def game(gid):
    c = need_creator()
    r = db().execute("SELECT * FROM games WHERE id=? AND code_id=?", (gid, c["id"])).fetchone()
    if not r: abort(404)
    if request.method == "PUT":
        j = request.get_json(silent=True) or {}
        spec = j.get("spec", json.loads(r["spec_json"]))
        if "spec" in j:
            try: ai.validate(r["category"], spec)
            except Exception: return jsonify(message="המבנה לא תקין. בדקו שלא נמחקו שדות"), 400
        pub = int(bool(j.get("published", r["published"])))
        db().execute("UPDATE games SET spec_json=?,published=?,updated_at=? WHERE id=?", (json.dumps(spec, ensure_ascii=False), pub, time.time(), gid)); db().commit()
        r = db().execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
    return jsonify(spec=json.loads(r["spec_json"]), published=bool(r["published"]), share_token=r["share_token"], category=r["category"])

@app.post("/api/game-requests")
def game_request():
    c = need_creator(); j = request.get_json(silent=True) or {}
    text = (j.get("text") or "").strip()[:500]
    if len(text) < 3: return jsonify(message="כתבו בקשה קצרה"), 400
    if rate_limited("greq:" + str(c["id"]), 10, 3600): return jsonify(message="יותר מדי בקשות בשעה האחרונה"), 429
    match = ai.classify_request(text)
    db().execute("INSERT INTO game_requests(code_id,text,match,created_at) VALUES(?,?,?,?)", (c["id"], text, match, time.time())); db().commit()
    name = ai.CATEGORIES_BY_ID[match]["name"] if match in ai.CATEGORIES_BY_ID else None
    return jsonify(ok=True, match_name=name)

# ---------- player (published games only; creator-only fields stripped)
def public_spec(spec):
    s = json.loads(json.dumps(spec)); s.pop("creator_notes", None); s.pop("slide_refs", None); s.pop("outline", None)
    return s
@app.get("/api/play/<token>")
def play_data(token):
    r = db().execute("SELECT * FROM games WHERE share_token=? AND published=1", (token,)).fetchone()
    if not r: abort(404)
    return jsonify(spec=public_spec(json.loads(r["spec_json"])), category=r["category"])
@app.get("/api/qr/<token>.svg")
def qr(token):
    import qrcode, qrcode.image.svg
    url = request.host_url.rstrip("/") + "/play/" + token
    buf = io.BytesIO(); qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage).save(buf)
    return Response(buf.getvalue(), mimetype="image/svg+xml")

# ---------- group rooms (players need only the published share link)
def _pub_game(token):
    return db().execute("SELECT * FROM games WHERE share_token=? AND published=1", (token,)).fetchone()
@app.post("/api/room/new/<token>")
def room_new(token):
    if rate_limited("room:" + ip(), 30, 3600): return jsonify(message="יותר מדי חדרים"), 429
    r = _pub_game(token)
    if not r: abort(404)
    out = rooms.new_room(token, r["category"], json.loads(r["spec_json"]))
    if not out: return jsonify(message="אין מספיק תוכן למשחק קבוצתי"), 400
    return jsonify(code=out[0], host=out[1])
@app.post("/api/room/<code>/join")
def room_join(code):
    pid = rooms.join(code.upper(), (request.get_json(silent=True) or {}).get("name", ""))
    if not pid: return jsonify(message="החדר לא נמצא או שהמשחק כבר התחיל"), 404
    return jsonify(pid=pid)
@app.post("/api/room/<code>/start")
def room_start(code): return jsonify(ok=rooms.start(code.upper(), (request.get_json(silent=True) or {}).get("host")))
@app.post("/api/room/<code>/next")
def room_next(code): return jsonify(ok=rooms.advance(code.upper(), (request.get_json(silent=True) or {}).get("host")))
@app.post("/api/room/<code>/answer")
def room_answer(code):
    j = request.get_json(silent=True) or {}; return jsonify(ok=rooms.answer(code.upper(), j.get("pid"), j.get("choice", -1)))
@app.get("/api/room/<code>/events")
def room_events(code):
    if code.upper() not in rooms.ROOMS: abort(404)
    return Response(rooms.events(code.upper(), request.args.get("pid")), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
@app.get("/room/<code>")
def room_page(code): return page("room.html")

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), threaded=True)
