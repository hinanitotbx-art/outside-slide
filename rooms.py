"""Group sync: in-memory rooms, server-authoritative state, Server-Sent Events. One process (Render free = single instance)."""
import random, secrets, threading, time, json

ROOMS = {}
LOCK = threading.Lock()
TTL = 3 * 3600

def build_rounds(cat, spec):
    """Turn a game spec into synchronized multiple-choice rounds. Correct option is always stored server-side as index `a`."""
    R = []
    def mc(prompt, opts, ok, fb=""):
        o = list(opts); correct = o[ok]; random.shuffle(o)
        R.append({"prompt": prompt, "options": o, "a": o.index(correct), "feedback": fb})
    if cat == "board":
        for q in spec["questions"]: mc(q["prompt"], q["options"], q.get("answer", 0), q.get("feedback", ""))
    elif cat == "escape":
        for ob in spec["objects"]: q = ob["puzzle"]; mc(f"{ob['name']}: " + q["prompt"], q["options"], q.get("answer", 0), q.get("feedback", ""))
    elif cat == "auction":
        a = spec["assets"]
        for i in range(0, len(a) - 1, 2):
            x, y = a[i], a[i + 1]
            if x["value"] != y["value"]: mc("איזה רעיון שווה יותר?", [x["name"], y["name"]], 0 if x["value"] > y["value"] else 1, f"{x['name']}: {x['value']} | {y['name']}: {y['value']}")
    elif cat == "mystery":
        c = spec["case"]
        for e in c["evidence"]:
            if e.get("excludes"): mc(f"{e['title']}: {e['text']}. את מי הראיה שוללת?", c["suspects"], e["excludes"][0], "")
        mc("מי האשם?", c["suspects"], c["culprit"], "")
    elif cat == "challenge":
        g = spec["sort"]["groups"]
        for it in spec["sort"]["items"]: mc(f"לאיזו קבוצה שייך: {it['text']}?", g, it["group"], "")
    elif cat == "memory":
        ps = spec["pairs"]
        for i, pr in enumerate(ps):
            ds = [x["match"] for j, x in enumerate(ps) if j != i]
            random.shuffle(ds)
            mc("מה מתאים למושג: " + pr["term"] + "?", [pr["match"]] + ds[:2], 0, "")
    return R

def new_room(token, cat, spec):
    rounds = build_rounds(cat, spec)
    if not rounds: return None
    with LOCK:
        for k in [k for k, r in ROOMS.items() if time.time() - r["t"] > TTL]: del ROOMS[k]
        while True:
            code = "".join(random.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(5))
            if code not in ROOMS: break
        host = secrets.token_urlsafe(8)
        ROOMS[code] = {"token": token, "rounds": rounds, "players": {}, "host": host, "i": -1, "reveal": False, "answers": {}, "v": 0, "t": time.time(), "cv": threading.Condition()}
    return code, host

def _bump(r):
    with r["cv"]:
        r["v"] += 1; r["t"] = time.time(); r["cv"].notify_all()

def join(code, name):
    r = ROOMS.get(code)
    if not r or r["i"] >= 0: return None
    pid = secrets.token_urlsafe(8)
    r["players"][pid] = {"name": (name or "שחקן")[:20], "score": 0}
    _bump(r); return pid

def public_state(r, pid=None):
    cur = r["rounds"][r["i"]] if 0 <= r["i"] < len(r["rounds"]) else None
    st = {"v": r["v"], "phase": "lobby" if r["i"] < 0 else ("end" if r["i"] >= len(r["rounds"]) else ("reveal" if r["reveal"] else "question")),
          "i": r["i"], "n": len(r["rounds"]),
          "players": sorted([{"name": p["name"], "score": p["score"], "answered": q in r["answers"]} for q, p in r["players"].items()], key=lambda x: -x["score"])}
    if cur:
        st["question"] = {"prompt": cur["prompt"], "options": cur["options"]}
        if r["reveal"]: st["correct"] = cur["a"]; st["feedback"] = cur["feedback"]
        if pid in r["answers"]: st["mine"] = r["answers"][pid]
    return st

def start(code, host):
    r = ROOMS.get(code)
    if not r or r["host"] != host or r["i"] >= 0 or not r["players"]: return False
    r["i"] = 0; r["reveal"] = False; r["answers"] = {}; _bump(r); return True

def answer(code, pid, choice):
    r = ROOMS.get(code)
    if not r or pid not in r["players"] or r["reveal"] or not (0 <= r["i"] < len(r["rounds"])) or pid in r["answers"]: return False
    r["answers"][pid] = int(choice)
    if len(r["answers"]) == len(r["players"]): _reveal(r)
    else: _bump(r)
    return True

def _reveal(r):
    cur = r["rounds"][r["i"]]
    for pid, ch in r["answers"].items():
        if ch == cur["a"]: r["players"][pid]["score"] += 1
    r["reveal"] = True; _bump(r)

def advance(code, host):
    """Host: reveal the current round, or move to the next one."""
    r = ROOMS.get(code)
    if not r or r["host"] != host or r["i"] < 0 or r["i"] >= len(r["rounds"]): return False
    if not r["reveal"]: _reveal(r)
    else: r["i"] += 1; r["reveal"] = False; r["answers"] = {}; _bump(r)
    return True

def events(code, pid, last_v=-1):
    r = ROOMS.get(code)
    # Bounded stream: never hold a worker thread forever. The connection closes after ~25s
    # (browser EventSource auto-reconnects) and as soon as the room is gone from ROOMS.
    deadline = time.time() + 25
    while r and code in ROOMS and time.time() < deadline:
        with r["cv"]:
            if r["v"] == last_v: r["cv"].wait(timeout=15)
        cur = r["v"]
        if cur != last_v:
            last_v = cur; yield "data: " + json.dumps(public_state(r, pid), ensure_ascii=False) + "\n\n"
        else: yield ": ping\n\n"
