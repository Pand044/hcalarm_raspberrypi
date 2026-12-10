"""Manage HCalarm dashboard users. Run inside ~/HCalarm with the venv active.
  python manage_users.py list
  python manage_users.py add <name> <admin|member>
  python manage_users.py passwd <name>
  python manage_users.py role <name> <admin|member>
  python manage_users.py telegram <name> <chat_id|none>
  python manage_users.py disable <name>
  python manage_users.py enable <name>
  python manage_users.py transfer <name>     (make <name> the superadmin; you become admin)
  python manage_users.py delete <name>
The day-to-day work is done by the superadmin on the dashboard (Users page).
This tool is the emergency route over SSH."""
import re, sys, getpass
from dotenv import load_dotenv
load_dotenv()
from werkzeug.security import generate_password_hash
import db

def die(m):
    sys.exit(m)

def need(n):
    u = db.user_by_name(n)
    if not u:
        die(f"No such user: {n}")
    return u

def not_super(u):
    if u["role"] == "superadmin":
        die("That is the superadmin. Use 'transfer <name>' to hand the role to someone else first.")

def ask_pw():
    p = getpass.getpass("Password (at least 12 characters): ")
    if len(p) < 12:
        die("Too short. Nothing was changed.")
    if p != getpass.getpass("Repeat password: "):
        die("Passwords do not match. Nothing was changed.")
    return generate_password_hash(p)

db.init()
a = sys.argv[1:]
if not a:
    die(__doc__)
cmd = a[0]
if cmd == "list":
    for u in db.users():
        flags = ("" if u["active"] else " DISABLED") + (" must-change-password" if u["must_change"] else "")
        print(f"{u['name']:<20} {u['role']:<11} telegram: {u['tg_id'] or '-'}{flags}")
elif cmd == "add" and len(a) == 3:
    n, role = a[1].lower(), a[2]
    if not re.fullmatch(r"[a-z0-9_]{3,20}", n):
        die("Name: 3 to 20 characters, only a-z, 0-9 and _.")
    if role not in ("admin", "member"):
        die("Role must be admin or member.")
    if db.user_by_name(n):
        die("That name already exists.")
    db.add_user(n, ask_pw(), role)
    print(f"Added {n} ({role}).")
elif cmd == "passwd" and len(a) == 2:
    u = need(a[1]); db.set_hash(u["id"], ask_pw()); db.set_must(u["id"], 0); print("Password changed.")
elif cmd == "role" and len(a) == 3:
    u = need(a[1]); not_super(u)
    if a[2] not in ("admin", "member"):
        die("Role must be admin or member.")
    db.set_role(u["id"], a[2]); print("Role changed.")
elif cmd == "telegram" and len(a) == 3:
    u = need(a[1])
    if a[2].lower() == "none":
        db.set_tg(u["id"], None); print("Telegram unlinked.")
    elif re.fullmatch(r"-?\d+", a[2]):
        other = db.user_by_tg(a[2])
        if other and other["id"] != u["id"]:
            die(f"That chat ID is already linked to {other['name']}.")
        db.set_tg(u["id"], a[2]); print("Telegram linked.")
    else:
        die("chat_id must be a number, or none.")
elif cmd in ("disable", "enable") and len(a) == 2:
    u = need(a[1]); not_super(u)
    db.set_active(u["id"], cmd == "enable")
    if cmd == "disable":
        db.set_tg(u["id"], None); db.drop_codes(u["id"])
    print("Account disabled." if cmd == "disable" else "Account enabled.")
elif cmd == "transfer" and len(a) == 2:
    new = need(a[1])
    if new["role"] == "superadmin":
        die("That user is already the superadmin.")
    if not new["active"]:
        die("Enable that account first.")
    old = [u for u in db.users() if u["role"] == "superadmin"]
    if input(f"Make {new['name']} the superadmin? Type {new['name']} to confirm: ").strip() != new["name"]:
        die("Cancelled.")
    db.set_role(new["id"], "superadmin")
    for o in old:
        db.set_role(o["id"], "admin")
    print(f"{new['name']} is now the superadmin.")
elif cmd == "delete" and len(a) == 2:
    u = need(a[1]); not_super(u)
    if input(f"Type {u['name']} to confirm deletion: ").strip() != u["name"]:
        die("Cancelled.")
    db.drop_codes(u["id"]); db.del_user(u["id"]); print("Deleted. Their sessions stop working immediately.")
else:
    die(__doc__)
