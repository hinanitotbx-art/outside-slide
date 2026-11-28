"""DB wrapper: Turso (libsql, remote) when TURSO_URL+TURSO_TOKEN are set, else local SQLite. Rows are dicts."""
import os, sqlite3
class Cur:
    def __init__(s, cur): s.c = cur; s.lastrowid = getattr(cur, "lastrowid", None)
    def _row(s, r):
        if r is None: return None
        return dict(zip([d[0] for d in s.c.description], r))
    def fetchone(s): return s._row(s.c.fetchone())
    def fetchall(s): return [s._row(r) for r in s.c.fetchall()]
class Conn:
    def __init__(s, path):
        url, tok = os.environ.get("TURSO_URL"), os.environ.get("TURSO_TOKEN")
        if url and tok:
            import libsql; s.c = libsql.connect(url, auth_token=tok)
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True); s.c = sqlite3.connect(path)
            s.c.execute("PRAGMA journal_mode=WAL")
    def execute(s, q, p=()): return Cur(s.c.execute(q, p))
    def script(s, sql):
        for st in sql.split(";"):
            if st.strip(): s.c.execute(st)
        s.c.commit()
    def commit(s): s.c.commit()
    def close(s):
        try: s.c.close()
        except Exception: pass
