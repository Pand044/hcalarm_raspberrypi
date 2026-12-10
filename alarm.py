import threading, time
from datetime import datetime
import db, notifier

def ago(d):
    if not d: return ""
    m = int((datetime.now() - d).total_seconds() // 60)
    return "just now" if m < 1 else f"{m} min ago" if m < 60 else f"{m // 60} hours ago"

class Alarm:
    def __init__(s):
        s.lock = threading.RLock()
        s.state, s.since, s.exit_end = "disarmed", datetime.now(), 0
        s.timer, s.src, s.last_sent = None, "", 0
        s.last_motion, s.notify_ok = None, None
        s.gen = 0
        s.reload()

    def reload(s):
        s.exit_delay = int(db.get_setting("exit_delay", 30))
        s.cooldown = int(db.get_setting("cooldown", 60))
        s.repeat_every = int(db.get_setting("repeat_every", 30))
        s.repeat_max = int(db.get_setting("repeat_max", 5))

    def _set(s, state):
        s.state, s.since = state, datetime.now()

    def arm(s, src):
        with s.lock:
            if s.state != "disarmed": return False
            s._set("exit"); s.src = src; s.exit_end = time.time() + s.exit_delay
            db.log("system", "Exit delay started", src)
            s.timer = threading.Timer(s.exit_delay, s._armed)
            s.timer.daemon = True; s.timer.start()
            return True

    def _armed(s):
        with s.lock:
            if s.state == "exit":
                s._set("armed"); db.log("system", "System armed", s.src)

    def disarm(s, src):
        with s.lock:
            if s.timer: s.timer.cancel()
            if s.state == "disarmed": return False
            s._set("disarmed"); db.log("system", "System disarmed", src)
            return True

    def motion(s, src="Sensor"):
        with s.lock:
            if s.state not in ("armed", "alarm"): return False
            if s.state == "armed":
                s._set("alarm"); s.gen += 1
                if s.repeat_every > 0:
                    threading.Thread(target=s._repeater, args=(s.gen,), daemon=True).start()
            s.last_motion = datetime.now()
            now = time.time()
            send = now - s.last_sent >= s.cooldown
            if send: s.last_sent = now
        if send:
            threading.Thread(target=s._notify, args=(src,), daemon=True).start()
        else:
            db.log("motion", "Motion detected", src, "Notification skipped (cooldown)")
        return True

    def _notify(s, src):
        ok = notifier.send(f"HCalarm: motion detected at {datetime.now():%H:%M}")
        s.notify_ok = ok
        db.log("motion", "Motion detected", src, "Notification sent" if ok else "Notification failed")

    def _repeater(s, gen):
        """Resend a Telegram reminder every repeat_every seconds while the alarm stays on."""
        for n in range(1, s.repeat_max + 1):
            end = time.time() + s.repeat_every
            while time.time() < end:
                time.sleep(1)
                with s.lock:
                    if s.state != "alarm" or s.gen != gen:
                        return
            ok = notifier.send(f"HCalarm: ALARM STILL ACTIVE ({n}/{s.repeat_max}). "
                               f"Motion at {s.last_motion:%H:%M}. Send /deactivate to disarm.")
            db.log("system", "Alarm reminder", "System", f"Reminder {n}/{s.repeat_max} " + ("sent" if ok else "failed"))
        db.log("system", "Reminders stopped", "System", "Alarm is still active")

    def snapshot(s):
        with s.lock:
            lm = s.last_motion
            return {"state": s.state, "since": s.since.strftime("%H:%M"),
                    "exit_left": max(0, int(s.exit_end - time.time())) if s.state == "exit" else 0,
                    "last_motion": lm.strftime("%H:%M") if lm else None,
                    "last_motion_ago": ago(lm), "notify_ok": s.notify_ok}
