import os, time, threading, requests
import db

def _tok(): return os.getenv("BOT_TOKEN", "")
def _cid(): return str(os.getenv("CHAT_ID", ""))
def _api(m): return f"https://api.telegram.org/bot{_tok()}/{m}"

def _recipients():
    ids = {i for i in db.tg_ids() if i}
    if _cid():
        ids.add(_cid())
    return ids

def _who(cid):
    u = db.user_by_tg(cid)
    if u:
        return u["name"]
    return "owner" if cid == _cid() else None

def send(text, to=None):
    """Send to everyone linked to a user (plus CHAT_ID), or only to `to`."""
    ok = False
    for cid in ([str(to)] if to else sorted(_recipients())):
        try:
            ok = requests.post(_api("sendMessage"), data={"chat_id": cid, "text": text}, timeout=10).ok or ok
        except requests.RequestException:
            pass  # never print the exception: it can contain the token URL
    return ok

_fails = {}

def _link(cid, m, code):
    """/link CODE: a person links their own Telegram chat to the account the code was made for."""
    if m.get("chat", {}).get("type") != "private":
        return
    now = time.time()
    recent = [t for t in _fails.get(cid, []) if now - t < 600]
    _fails[cid] = recent
    if len(recent) >= 5:
        return  # too many wrong codes: stay silent for 10 minutes
    st, u = db.use_link_code(code, cid) if code else ("bad", None)
    if st == "ok":
        _fails.pop(cid, None)
        db.log("system", "Telegram linked", "Telegram", u["name"])
        send(f"Linked to account {u['name']}. You will now receive alarm alerts. "
             "Commands: /status, /activate, /deactivate.", to=cid)
    elif st == "taken":
        send(f"This Telegram account is already linked to {u['name']}. Ask the superadmin to unlink it first.", to=cid)
    else:
        recent.append(now)
        send("That code is invalid or has expired. Ask the superadmin for a new one.", to=cid)

def _poll(alarm):
    off = 0
    while True:
        try:
            r = requests.get(_api("getUpdates"), params={"offset": off, "timeout": 25}, timeout=35).json()
            for u in r.get("result", []):
                off = u["update_id"] + 1
                m = u.get("message") or {}
                cid = str(m.get("chat", {}).get("id"))
                parts = (m.get("text") or "").split()
                if parts and parts[0].split("@")[0].lower() == "/link":
                    _link(cid, m, parts[1] if len(parts) > 1 else "")
                    continue
                who = _who(cid)
                if not who:
                    continue  # ignore everyone who is not a registered user
                cmd = (m.get("text") or "").split("@")[0].strip().lower()
                src = f"Telegram ({who})"
                if cmd == "/activate":
                    send("Exit delay started." if alarm.arm(src) else "Already armed or arming.", to=cid)
                elif cmd == "/deactivate":
                    send("System disarmed." if alarm.disarm(src) else "Already disarmed.", to=cid)
                elif cmd == "/status":
                    s = alarm.snapshot()
                    send(f"Status: {s['state']} since {s['since']}. Last motion: {s['last_motion'] or 'none'}.", to=cid)
        except Exception:
            time.sleep(5)

def start_polling(alarm):
    if _tok() and (_cid() or db.tg_ids()):
        threading.Thread(target=_poll, args=(alarm,), daemon=True).start()
