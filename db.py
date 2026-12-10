import sqlite3, os, secrets
from datetime import datetime, timedelta
P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hcalarm.db")

def q(sql, a=(), w=False):
    x = sqlite3.connect(P, timeout=10)
    try:
        x.row_factory = sqlite3.Row
        r = x.execute(sql, a)
        if w:
            x.commit()
            return None
        return r.fetchall()
    finally:
        x.close()

def init():
    q("create table if not exists events(id integer primary key, ts text, kind text, title text, source text, note text)", w=True)
    q("create table if not exists settings(k text primary key, v text)", w=True)
    q("create table if not exists users(id integer primary key, name text unique, hash text, role text, tg_id text)", w=True)
    cols = [r["name"] for r in q("pragma table_info(users)")]
    if "active" not in cols:
        q("alter table users add column active integer not null default 1", w=True)
    if "must_change" not in cols:
        q("alter table users add column must_change integer not null default 0", w=True)
    q("create table if not exists link_codes(code text primary key, user_id integer, exp text)", w=True)
    if q("select 1 from users") and not q("select 1 from users where role='superadmin'"):
        r = q("select id from users where role='admin' order by (name='admin') desc, id limit 1")
        if r:  # the existing owner account becomes the superadmin
            q("update users set role='superadmin' where id=?", (r[0]["id"],), True)
            log("system", "Superadmin assigned", "System")

def log(kind, title, source, note=""):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    q("insert into events(ts,kind,title,source,note) values(?,?,?,?,?)", (ts, kind, title, source, note), True)

def get_setting(k, d):
    r = q("select v from settings where k=?", (k,))
    return r[0]["v"] if r else d

def set_setting(k, v):
    q("insert into settings(k,v) values(?,?) on conflict(k) do update set v=excluded.v", (k, str(v)), True)

def events(rng="today", kind="", limit=200):
    sql, a = "select * from events where 1=1", []
    if rng == "today":
        sql += " and ts>=?"; a.append(datetime.now().strftime("%Y-%m-%d") + " 00:00:00")
    elif rng == "7":
        sql += " and ts>=?"; a.append((datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"))
    if kind in ("motion", "system"):
        sql += " and kind=?"; a.append(kind)
    sql += " order by id desc limit ?"; a.append(limit)
    return q(sql, a)

def count_today(kind):
    d = datetime.now().strftime("%Y-%m-%d") + " 00:00:00"
    return q("select count(*) c from events where kind=? and ts>=?", (kind, d))[0]["c"]


def _bounds(d_from, d_to):
    s, a = "", []
    if d_from:
        s += " and ts>=?"; a.append(d_from + " 00:00:00")
    if d_to:
        s += " and ts<=?"; a.append(d_to + " 23:59:59")
    return s, a

def count_range(d_from=None, d_to=None):
    s, a = _bounds(d_from, d_to)
    return q("select count(*) c from events where 1=1" + s, a)[0]["c"]

def rows_range(d_from=None, d_to=None):
    s, a = _bounds(d_from, d_to)
    return q("select * from events where 1=1" + s + " order by id", a)

def delete_range(d_from=None, d_to=None):
    n = count_range(d_from, d_to)
    s, a = _bounds(d_from, d_to)
    q("delete from events where 1=1" + s, a, True)
    return n


def user_by_name(n):
    r = q("select * from users where name=?", (str(n).lower(),))
    return r[0] if r else None

def user_by_id(i):
    r = q("select * from users where id=?", (i,))
    return r[0] if r else None

def user_by_tg(cid):
    if not cid:
        return None
    r = q("select * from users where tg_id=? and active=1", (str(cid),))
    return r[0] if r else None

def users():
    return q("select * from users order by id")

def add_user(name, h, role, tg=None, must=0):
    q("insert into users(name,hash,role,tg_id,must_change) values(?,?,?,?,?)", (name.lower(), h, role, tg, must), True)

def set_hash(i, h):
    q("update users set hash=? where id=?", (h, i), True)

def set_role(i, role):
    q("update users set role=? where id=?", (role, i), True)

def set_tg(i, tg):
    q("update users set tg_id=? where id=?", (tg, i), True)

def del_user(i):
    q("delete from users where id=?", (i,), True)

def admin_count():
    return q("select count(*) c from users where role='admin'")[0]["c"]

def tg_ids():
    return [r["tg_id"] for r in q("select tg_id from users where tg_id is not null and tg_id!='' and active=1")]


_CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_FMT = "%Y-%m-%d %H:%M:%S"

def set_active(i, on):
    q("update users set active=? where id=?", (1 if on else 0, i), True)

def set_must(i, on):
    q("update users set must_change=? where id=?", (1 if on else 0, i), True)

def drop_codes(i):
    q("delete from link_codes where user_id=?", (i,), True)

def privileged_count():
    return q("select count(*) c from users where role in ('admin','superadmin') and active=1")[0]["c"]

def new_link_code(i):
    """One live code per user, valid 10 minutes."""
    now = datetime.now()
    q("delete from link_codes where user_id=? or exp<?", (i, now.strftime(_FMT)), True)
    code = "".join(secrets.choice(_CODE_CHARS) for _ in range(8))
    q("insert into link_codes(code,user_id,exp) values(?,?,?)",
      (code, i, (now + timedelta(minutes=10)).strftime(_FMT)), True)
    return code

def use_link_code(code, chat_id):
    """Returns ("ok", user), ("taken", other_user) or ("bad", None)."""
    q("delete from link_codes where exp<?", (datetime.now().strftime(_FMT),), True)
    r = q("select * from link_codes where code=?", (str(code).strip().upper(),))
    if not r:
        return "bad", None
    u = user_by_id(r[0]["user_id"])
    if not u or not u["active"]:
        q("delete from link_codes where code=?", (r[0]["code"],), True)
        return "bad", None
    other = user_by_tg(chat_id)
    if other and other["id"] != u["id"]:
        return "taken", other
    set_tg(u["id"], str(chat_id))
    q("delete from link_codes where code=?", (r[0]["code"],), True)
    return "ok", user_by_id(u["id"])

def transfer_super(old_id, new_id):
    set_role(new_id, "superadmin")
    set_role(old_id, "admin")
