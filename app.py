import os, functools
from datetime import datetime, timedelta
from dotenv import load_dotenv
load_dotenv()
from flask import Flask, request, session, jsonify, render_template, redirect
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.security import check_password_hash, generate_password_hash
import db, notifier, sensor
from alarm import Alarm

MODE = os.getenv("SENSOR_MODE", "simulated")
PW_HASH = os.getenv("DASHBOARD_PASSWORD_HASH", "")

app = Flask(__name__)
from werkzeug.middleware.proxy_fix import ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.config.update(SECRET_KEY=os.environ["SECRET_KEY"], SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=True,
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
CSRFProtect(app)
def client_ip():
    return request.headers.get("CF-Connecting-IP") or get_remote_address()
limiter = Limiter(client_ip, app=app)

db.init()
if not db.users() and PW_HASH:  # first run: the old single password becomes the admin account
    db.add_user("admin", PW_HASH, "superadmin", os.getenv("CHAT_ID") or None)
alarm = Alarm()
sensor.start(MODE, lambda: alarm.motion("Sensor"))
notifier.start_polling(alarm)

def auth(f):
    @functools.wraps(f)
    def w(*a, **k):
        u = db.user_by_id(session.get("uid")) if session.get("ok") else None
        if u and not u["active"]:
            u = None
        if not u:
            session.clear()
            return (jsonify(error="Please sign in again."), 401) if request.path.startswith("/api") else redirect("/login")
        session["name"], session["role"], session["mc"] = u["name"], u["role"], bool(u["must_change"])
        if u["must_change"] and request.endpoint not in ("status", "change_password", "logout", "index"):
            return jsonify(error="Choose your own password first.", must_change=True), 403
        return f(*a, **k)
    return w

def admin(f):
    @functools.wraps(f)
    def w(*a, **k):
        if session.get("role") not in ("admin", "superadmin"):
            return jsonify(error="Only an admin can do this."), 403
        return f(*a, **k)
    return w

@app.post("/api/password")
@limiter.limit("5 per 10 minutes")
@auth
def change_password():
    j = request.get_json(silent=True) or {}
    u = db.user_by_id(session["uid"])
    cur, new = str(j.get("current", "")), str(j.get("new", ""))
    if not _check(u["hash"], cur):
        return jsonify(error="Current password is wrong."), 400
    if len(new) < 12:
        return jsonify(error="Use at least 12 characters."), 400
    if new == cur:
        return jsonify(error="Choose a different password."), 400
    db.set_hash(u["id"], generate_password_hash(new)); db.set_must(u["id"], 0)
    db.log("system", "Password changed", u["name"])
    return jsonify(ok=True)

@app.errorhandler(429)
def too_many(e):
    return render_template("login.html", error="Too many attempts. Try again in a few minutes."), 429

DUMMY = generate_password_hash("not-a-real-password")

def _check(h, p):
    try:
        return check_password_hash(h, p)
    except ValueError:
        return False

@app.route("/login", methods=["GET", "POST"])
@limiter.limit("30 per 15 minutes", methods=["POST"])
@limiter.limit("5 per 5 minutes", methods=["POST"],
               key_func=lambda: client_ip() + "|" + request.form.get("username", "").strip().lower()[:40])
@limiter.limit("10 per 15 minutes", methods=["POST"],
               key_func=lambda: request.form.get("username", "").strip().lower()[:40] or client_ip())
def login():
    if request.method == "POST":
        u = db.user_by_name(request.form.get("username", "").strip())
        ok = _check(u["hash"] if u else DUMMY, request.form.get("password", ""))
        if u and ok and u["active"]:
            session.clear(); session["uid"] = u["id"]; session["ok"] = True; session.permanent = True
            return redirect("/")
        return render_template("login.html", error="Wrong username or password."), 401
    return render_template("login.html", error="")

@app.post("/logout")
@auth
def logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/")
@auth
def index():
    return render_template("index.html")

def rd(p):
    try:
        return open(p).read()
    except OSError:
        return ""

def sysinfo():
    t = rd("/sys/class/thermal/thermal_zone0/temp").strip()
    u = rd("/proc/uptime").split()
    w = rd("/proc/net/wireless").splitlines()[2:]
    up = "n/a"
    if u:
        m = int(float(u[0]) // 60); d, h, m = m // 1440, m // 60 % 24, m % 60
        up = (f"{d} d " if d else "") + f"{h} h {m} m"
    return {"cpu": f"{int(t) / 1000:.0f} °C" if t else "n/a", "uptime": up,
            "wifi": (w[0].split()[3].rstrip(".") + " dBm") if w else "n/a"}

def ev(r):
    d = datetime.strptime(r["ts"], "%Y-%m-%d %H:%M:%S"); n = datetime.now().date()
    day = "Today" if d.date() == n else "Yesterday" if d.date() == n - timedelta(days=1) else d.strftime("%b %d")
    return {"k": "m" if r["kind"] == "motion" else "s", "day": day, "t": d.strftime("%H:%M"),
            "d": r["title"], "s": r["note"] or "From " + r["source"]}

@app.get("/api/status")
@auth
def status():
    return jsonify(**alarm.snapshot(), **sysinfo(), mode=MODE, user=session["name"], role=session["role"], must_change=bool(session.get("mc")),
                   detections_today=db.count_today("motion"),
                   recent=[ev(r) for r in db.events("all", "", 3)],
                   settings={"exit_delay": alarm.exit_delay, "cooldown": alarm.cooldown,
                             "repeat_every": alarm.repeat_every, "repeat_max": alarm.repeat_max})

@app.post("/api/arm")
@auth
def arm():
    return jsonify(ok=alarm.arm(f"Dashboard ({session['name']})"))

@app.post("/api/disarm")
@auth
def disarm():
    return jsonify(ok=alarm.disarm(f"Dashboard ({session['name']})"))

@app.post("/api/simulate")
@auth
@admin
def simulate():
    if MODE != "simulated":
        return jsonify(error="Simulation is off."), 403
    if not alarm.motion(f"Simulation ({session['name']})"):
        return jsonify(error="Arm the system first."), 409
    return jsonify(ok=True)

@app.post("/api/test-notify")
@auth
@admin
def test_notify():
    return jsonify(ok=notifier.send("HCalarm test notification"))

@app.get("/api/events")
@auth
def events():
    kind = {"m": "motion", "s": "system"}.get(request.args.get("type", ""), "")
    rng = request.args.get("range", "today")
    return jsonify([ev(r) for r in db.events(rng if rng in ("today", "7", "all") else "today", kind)])

@app.post("/api/settings")
@auth
@admin
def settings():
    j = request.get_json(silent=True) or {}
    try:
        ex, cd = int(j["exit_delay"]), int(j["cooldown"])
    except (KeyError, ValueError, TypeError):
        return jsonify(error="Invalid values."), 400
    if not (0 <= ex <= 300 and 0 <= cd <= 3600):
        return jsonify(error="Values out of range."), 400
    extra = {}
    for k, lo, hi in (("repeat_every", 0, 600), ("repeat_max", 1, 20)):
        if k in j:
            try:
                extra[k] = int(j[k])
            except (ValueError, TypeError):
                return jsonify(error="Invalid values."), 400
            if not lo <= extra[k] <= hi:
                return jsonify(error="Values out of range."), 400
    for k, v in extra.items():
        db.set_setting(k, v)
    db.set_setting("exit_delay", ex); db.set_setting("cooldown", cd); alarm.reload()
    return jsonify(ok=True)

import csv, io
from flask import Response

def _range(src):
    """(None, None) means all dates. Raises ValueError for anything invalid."""
    if str(src.get("all")) in ("1", "True", "true"):
        return None, None
    f, t = src.get("from") or "", src.get("to") or ""
    if not (f or t):
        raise ValueError
    for v in (f, t):
        if v:
            datetime.strptime(v, "%Y-%m-%d")
    if f and t and f > t:
        raise ValueError
    return f or None, t or None

@app.get("/api/logs/count")
@auth
@admin
def logs_count():
    try:
        f, t = _range(request.args)
    except ValueError:
        return jsonify(error="Choose a valid date range."), 400
    return jsonify(count=db.count_range(f, t))

@app.get("/api/logs/export.csv")
@auth
@admin
def logs_export():
    try:
        f, t = _range(request.args)
    except ValueError:
        return jsonify(error="Choose a valid date range."), 400
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["time", "type", "event", "source", "note"])
    for r in db.rows_range(f, t):
        w.writerow([r["ts"], r["kind"], r["title"], r["source"], r["note"]])
    name = f"hcalarm-events-{datetime.now():%Y%m%d-%H%M}.csv"
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={name}"})

@app.post("/api/logs/clear")
@auth
@admin
def logs_clear():
    j = request.get_json(silent=True) or {}
    try:
        f, t = _range(j)
    except ValueError:
        return jsonify(error="Choose a valid date range."), 400
    if f is None and t is None and j.get("confirm") != "DELETE":
        return jsonify(error="Type DELETE to confirm."), 400
    n = db.delete_range(f, t)
    db.log("system", "Logs cleared", f"Dashboard ({session['name']})", f"{n} events deleted")
    return jsonify(ok=True, deleted=n)

import re, secrets

def superadmin(f):
    @functools.wraps(f)
    def w(*a, **k):
        if session.get("role") != "superadmin":
            return jsonify(error="Only the superadmin can do this."), 403
        return f(*a, **k)
    return w

_PW_CHARS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"

def temp_password():
    return "".join(secrets.choice(_PW_CHARS) for _ in range(14))

def _other(uid):
    """The target of an action: it must exist, must not be you and must not be the superadmin."""
    u = db.user_by_id(uid)
    if not u:
        return None, (jsonify(error="No such user."), 404)
    if u["id"] == session["uid"] or u["role"] == "superadmin":
        return None, (jsonify(error="Not allowed for your own account."), 400)
    return u, None

def _by(): return f"Dashboard ({session['name']})"

@app.get("/api/users")
@auth
@superadmin
def users_list():
    return jsonify([{"id": u["id"], "name": u["name"], "role": u["role"], "active": bool(u["active"]),
                     "telegram": bool(u["tg_id"]), "must_change": bool(u["must_change"]),
                     "me": u["id"] == session["uid"]} for u in db.users()])

@app.post("/api/users")
@limiter.limit("20 per hour")
@auth
@superadmin
def users_create():
    j = request.get_json(silent=True) or {}
    name, role = str(j.get("name", "")).strip().lower(), j.get("role")
    if not re.fullmatch(r"[a-z0-9_]{3,20}", name):
        return jsonify(error="Name: 3 to 20 characters, only a-z, 0-9 and _."), 400
    if role not in ("admin", "member"):
        return jsonify(error="Role must be Admin or Member."), 400
    if db.user_by_name(name):
        return jsonify(error="That name already exists."), 409
    pw = temp_password()
    db.add_user(name, generate_password_hash(pw), role, None, 1)
    db.log("system", "User created", _by(), f"{name} ({role})")
    return jsonify(ok=True, name=name, password=pw)

@app.post("/api/users/<int:uid>/reset")
@limiter.limit("20 per hour")
@auth
@superadmin
def users_reset(uid):
    u, err = _other(uid)
    if err:
        return err
    pw = temp_password()
    db.set_hash(u["id"], generate_password_hash(pw)); db.set_must(u["id"], 1)
    db.log("system", "Password reset", _by(), u["name"])
    return jsonify(ok=True, password=pw)

@app.post("/api/users/<int:uid>/role")
@auth
@superadmin
def users_role(uid):
    u, err = _other(uid)
    if err:
        return err
    role = (request.get_json(silent=True) or {}).get("role")
    if role not in ("admin", "member"):
        return jsonify(error="Role must be Admin or Member."), 400
    db.set_role(u["id"], role)
    db.log("system", "Role changed", _by(), f"{u['name']} is now {role}")
    return jsonify(ok=True)

@app.post("/api/users/<int:uid>/active")
@auth
@superadmin
def users_active(uid):
    u, err = _other(uid)
    if err:
        return err
    on = bool((request.get_json(silent=True) or {}).get("active"))
    db.set_active(u["id"], on)
    if not on:  # no access of any kind: no sign-in, no alerts, no Telegram commands
        db.set_tg(u["id"], None); db.drop_codes(u["id"])
    db.log("system", "User enabled" if on else "User disabled", _by(), u["name"])
    return jsonify(ok=True)

@app.post("/api/users/<int:uid>/delete")
@auth
@superadmin
def users_delete(uid):
    u, err = _other(uid)
    if err:
        return err
    if (request.get_json(silent=True) or {}).get("confirm") != u["name"]:
        return jsonify(error="Type the username to confirm."), 400
    db.drop_codes(u["id"]); db.del_user(u["id"])
    db.log("system", "User deleted", _by(), u["name"])
    return jsonify(ok=True)

@app.post("/api/users/<int:uid>/link-code")
@limiter.limit("30 per hour")
@auth
@superadmin
def users_link(uid):
    u, err = _other(uid)
    if err:
        return err
    if not u["active"]:
        return jsonify(error="Enable the account first."), 400
    code = db.new_link_code(u["id"])
    db.log("system", "Telegram link code created", _by(), u["name"])
    return jsonify(ok=True, code=code)

@app.post("/api/users/<int:uid>/unlink")
@auth
@superadmin
def users_unlink(uid):
    u, err = _other(uid)
    if err:
        return err
    db.set_tg(u["id"], None); db.drop_codes(u["id"])
    db.log("system", "Telegram unlinked", _by(), u["name"])
    return jsonify(ok=True)

@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["Strict-Transport-Security"] = "max-age=31536000"
    r.headers["Cache-Control"] = "no-store"
    return r

if __name__ == "__main__":
    from waitress import serve
    serve(app, host="127.0.0.1", port=5000)
