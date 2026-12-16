import hashlib
import os
import sqlite3

DB_FILE = os.environ.get("SKILLINK_DB", "skilllink_v3.db")   # a hosting service can point this at a saved disk
PAY_METHODS = ["GCash", "Maya", "Bank transfer", "Cash"]
SKILLS = ["graphic design", "video editing", "social media management",
          "website creation", "basic IT support"]


def connect(path=DB_FILE):
    con = sqlite3.connect(path, check_same_thread=False)   # the app's notification checker runs on another thread
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('client','freelancer','admin')),
        salt TEXT NOT NULL, pw_hash TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS freelancers(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
        bio TEXT NOT NULL DEFAULT '',
        portfolio_url TEXT NOT NULL DEFAULT '',
        rating REAL NOT NULL DEFAULT 3.0,
        rating_sum REAL NOT NULL DEFAULT 0,
        rating_count INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS freelancer_skills(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        freelancer_id INTEGER NOT NULL REFERENCES freelancers(id),
        skill TEXT NOT NULL,
        price REAL NOT NULL CHECK(price > 0),
        UNIQUE(freelancer_id, skill));
    CREATE TABLE IF NOT EXISTS jobs(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_id INTEGER NOT NULL REFERENCES users(id),
        freelancer_id INTEGER NOT NULL REFERENCES freelancers(id),
        skill TEXT NOT NULL,
        budget REAL NOT NULL CHECK(budget > 0),
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK(status IN ('pending','accepted','declined','done')),
        rating INTEGER,
        review TEXT NOT NULL DEFAULT '',
        paid INTEGER NOT NULL DEFAULT 0,
        pay_method TEXT NOT NULL DEFAULT '',
        pay_ref TEXT NOT NULL DEFAULT '',
        paid_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id INTEGER NOT NULL REFERENCES jobs(id),
        sender_id INTEGER NOT NULL REFERENCES users(id),
        body TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS payout_accounts(
        user_id INTEGER NOT NULL REFERENCES users(id),
        method TEXT NOT NULL,
        account_name TEXT NOT NULL,
        account_number TEXT NOT NULL,
        bank_name TEXT NOT NULL DEFAULT '',
        PRIMARY KEY(user_id, method));
    CREATE TABLE IF NOT EXISTS deliveries(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        job_id INTEGER NOT NULL REFERENCES jobs(id),
        filename TEXT NOT NULL,
        size INTEGER NOT NULL,
        data BLOB NOT NULL,
        uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS chat_reads(
        job_id INTEGER NOT NULL, user_id INTEGER NOT NULL, last_id INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(job_id, user_id));
    """)
    # older database files: add the new job columns without losing data
    for col, ddl in (("photo", "BLOB"), ("about", "TEXT NOT NULL DEFAULT ''")):
        if col not in {r["name"] for r in con.execute("PRAGMA table_info(users)")}:
            con.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
    have = {r["name"] for r in con.execute("PRAGMA table_info(jobs)")}
    for col, ddl in (("review", "TEXT NOT NULL DEFAULT ''"), ("paid", "INTEGER NOT NULL DEFAULT 0"),
                     ("pay_method", "TEXT NOT NULL DEFAULT ''"), ("pay_ref", "TEXT NOT NULL DEFAULT ''"),
                     ("paid_at", "TEXT"), ("pay_confirmed", "INTEGER NOT NULL DEFAULT 0")):
        if col not in have:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {ddl}")
    con.commit()
    return con


# ======================= accounts =======================
def _hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 100_000).hex()


def create_user(con, username, password, full_name, role):
    username = username.strip().lower()
    if len(username) < 3 or len(password) < 4 or not full_name.strip():
        raise ValueError("Fill all fields (username 3+ chars, password 4+ chars).")
    if role not in ("client", "freelancer", "admin"):
        raise ValueError("Choose an account type.")
    salt = os.urandom(16).hex()
    try:
        cur = con.execute("INSERT INTO users(username,full_name,role,salt,pw_hash) VALUES(?,?,?,?,?)",
                          (username, full_name.strip(), role, salt, _hash(password, salt)))
    except sqlite3.IntegrityError:
        raise ValueError("That username is already taken.")
    con.commit()
    return cur.lastrowid


def check_login(con, username, password):
    row = con.execute("SELECT id, username, full_name, role, salt, pw_hash FROM users WHERE username=?",
                      (username.strip().lower(),)).fetchone()
    if row and _hash(password, row["salt"]) == row["pw_hash"]:
        return dict(row)
    return None


# ======================= account details and profile photo =======================
def get_account(con, user_id):
    r = con.execute("SELECT id, username, full_name, role, about FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(r) if r else None


def update_account(con, user_id, full_name, about=""):
    full_name = (full_name or "").strip()
    if not full_name:
        raise ValueError("Enter your name.")
    con.execute("UPDATE users SET full_name=?, about=? WHERE id=?",
                (full_name[:60], (about or "").strip()[:200], user_id))
    con.commit()


try:                                   # optional: Pillow shrinks photos to a small square
    from PIL import Image as _PILImage
except ImportError:
    _PILImage = None


def _image_ok(data):
    return (data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" or data[:4] == b"GIF8"
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"))


def set_photo(con, user_id, data):
    """Store a profile photo (any role). Accepts JPG, PNG, GIF or WebP."""
    if not data or not _image_ok(data):
        raise ValueError("Choose a JPG, PNG, GIF or WebP image.")
    limit = 5_000_000 if _PILImage else 1_000_000
    if len(data) > limit:
        raise ValueError(f"That photo is too big. Choose one under {limit // 1_000_000} MB.")
    if _PILImage:
        import io
        try:
            img = _PILImage.open(io.BytesIO(data)).convert("RGB")
            side = min(img.size)
            left, top = (img.width - side) // 2, (img.height - side) // 2
            img = img.crop((left, top, left + side, top + side)).resize((256, 256))
            out = io.BytesIO()
            img.save(out, "JPEG", quality=85)
            data = out.getvalue()
        except Exception:
            raise ValueError("That image could not be read. Try another photo.")
    con.execute("UPDATE users SET photo=? WHERE id=?", (data, user_id))
    con.commit()


def get_photo(con, user_id):
    r = con.execute("SELECT photo FROM users WHERE id=?", (user_id,)).fetchone()
    return bytes(r["photo"]) if r and r["photo"] else None


def remove_photo(con, user_id):
    con.execute("UPDATE users SET photo=NULL WHERE id=?", (user_id,))
    con.commit()


# ======================= freelancer profile =======================
def get_freelancer(con, user_id):
    r = con.execute("SELECT f.*, u.full_name AS name FROM freelancers f "
                    "JOIN users u ON u.id=f.user_id WHERE f.user_id=?", (user_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["skills"] = [dict(s) for s in con.execute(
        "SELECT skill, price FROM freelancer_skills WHERE freelancer_id=? ORDER BY skill", (d["id"],))]
    return d


def save_profile(con, user_id, bio, portfolio_url, skills):
    """skills = {"graphic design": 400, "video editing": 700}. Replaces the old skill list."""
    cleaned = {}
    for s, p in skills.items():
        try:
            price = float(p)
        except (TypeError, ValueError):
            raise ValueError(f"Enter a valid price for {s}.")
        if price <= 0:
            raise ValueError(f"Price for {s} must be greater than 0.")
        cleaned[s.lower()] = price
    if not cleaned:
        raise ValueError("Pick at least one skill and give its price.")
    url = (portfolio_url or "").strip()
    if url and not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    bio = (bio or "").strip()[:200]

    row = con.execute("SELECT id FROM freelancers WHERE user_id=?", (user_id,)).fetchone()
    if row:
        fid = row["id"]
        con.execute("UPDATE freelancers SET bio=?, portfolio_url=? WHERE id=?", (bio, url, fid))
    else:
        fid = con.execute("INSERT INTO freelancers(user_id,bio,portfolio_url) VALUES(?,?,?)",
                          (user_id, bio, url)).lastrowid
    marks = ",".join("?" * len(cleaned))
    con.execute(f"DELETE FROM freelancer_skills WHERE freelancer_id=? AND skill NOT IN ({marks})",
                (fid, *cleaned))
    for s, price in cleaned.items():
        con.execute("INSERT INTO freelancer_skills(freelancer_id,skill,price) VALUES(?,?,?) "
                    "ON CONFLICT(freelancer_id,skill) DO UPDATE SET price=excluded.price", (fid, s, price))
    con.commit()
    return fid


def all_listings(con):
    """One row per (freelancer, skill). Feeds the hash table: skill -> list of these rows."""
    return [dict(r) for r in con.execute("""
        SELECT f.id, f.user_id, u.full_name AS name, f.bio, f.portfolio_url,
               f.rating, f.rating_count, s.skill, s.price
        FROM freelancer_skills s
        JOIN freelancers f ON f.id = s.freelancer_id
        JOIN users u ON u.id = f.user_id
        ORDER BY u.full_name""")]


# ======================= jobs =======================
def create_job(con, client_id, freelancer_id, skill, budget, description=""):
    budget = float(budget)
    if budget <= 0:
        raise ValueError("Budget must be greater than 0.")
    skill = skill.lower()
    if not con.execute("SELECT 1 FROM freelancer_skills WHERE freelancer_id=? AND skill=?",
                       (freelancer_id, skill)).fetchone():
        raise ValueError("That freelancer does not offer this skill.")
    if con.execute("SELECT 1 FROM jobs WHERE client_id=? AND freelancer_id=? AND skill=? "
                   "AND status IN ('pending','accepted')", (client_id, freelancer_id, skill)).fetchone():
        raise ValueError("You already have an open request with this freelancer for this skill.")
    cur = con.execute("INSERT INTO jobs(client_id,freelancer_id,skill,budget,description) VALUES(?,?,?,?,?)",
                      (client_id, freelancer_id, skill, budget, (description or "").strip()[:200]))
    con.commit()
    return cur.lastrowid


_JOB_SELECT = """
    SELECT j.*, cu.full_name AS client_name, fu.full_name AS freelancer_name, f.user_id AS freelancer_user_id
    FROM jobs j
    JOIN users cu ON cu.id = j.client_id
    JOIN freelancers f ON f.id = j.freelancer_id
    JOIN users fu ON fu.id = f.user_id"""


def jobs_for_client(con, client_id):
    return [dict(r) for r in con.execute(_JOB_SELECT + " WHERE j.client_id=? ORDER BY j.id DESC", (client_id,))]


def jobs_for_freelancer(con, user_id):
    return [dict(r) for r in con.execute(_JOB_SELECT + " WHERE f.user_id=? ORDER BY j.id DESC", (user_id,))]


_NEXT = {"pending": ("accepted", "declined"), "accepted": ("done",)}


def update_job_status(con, user_id, job_id, new_status):
    """Only the freelancer who owns the job may move it: pending->accepted/declined, accepted->done."""
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (job_id,)).fetchone()
    if not r or r["freelancer_user_id"] != user_id:
        raise ValueError("This job is not yours.")
    if new_status not in _NEXT.get(r["status"], ()):
        raise ValueError(f"Cannot change a {r['status']} job to {new_status}.")
    con.execute("UPDATE jobs SET status=? WHERE id=?", (new_status, job_id))
    con.commit()


def rate_job(con, client_id, job_id, stars, review=""):
    """Client rates a finished job once (with an optional written review).
    Freelancer rating = average of all ratings received."""
    if stars not in (1, 2, 3, 4, 5):
        raise ValueError("Rating must be 1 to 5 stars.")
    j = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not j or j["client_id"] != client_id:
        raise ValueError("This job is not yours.")
    if j["status"] != "done":
        raise ValueError("You can rate a job only after it is marked done.")
    if j["rating"] is not None:
        raise ValueError("You already rated this job.")
    con.execute("UPDATE jobs SET rating=?, review=? WHERE id=?",
                (stars, (review or "").strip()[:300], job_id))
    con.execute("UPDATE freelancers SET rating_sum=rating_sum+?, rating_count=rating_count+1 WHERE id=?",
                (stars, j["freelancer_id"]))
    con.execute("UPDATE freelancers SET rating=rating_sum/rating_count WHERE id=?", (j["freelancer_id"],))
    con.commit()


# ======================= payments (recorded, not processed) =======================
# ======================= where the freelancer wants to be paid =======================
ACCOUNT_METHODS = [m for m in PAY_METHODS if m != "Cash"]     # Cash needs no account details


def set_payout(con, user_id, method, account_name, account_number, bank_name=""):
    if method not in ACCOUNT_METHODS:
        raise ValueError("Choose GCash, Maya or Bank transfer.")
    name = (account_name or "").strip()
    num = (account_number or "").strip()
    bank = (bank_name or "").strip()
    if len(name) < 2:
        raise ValueError("Enter the account name.")
    digits = [c for c in num if c.isdigit()]
    if not (6 <= len(digits) <= 20) or any(not (c.isdigit() or c in " -") for c in num):
        raise ValueError("Enter a valid account number (digits only, 6 to 20 numbers).")
    if method == "Bank transfer" and len(bank) < 2:
        raise ValueError("Enter the bank name.")
    con.execute("INSERT OR REPLACE INTO payout_accounts(user_id, method, account_name, account_number, bank_name) "
                "VALUES(?,?,?,?,?)", (user_id, method, name[:60], num[:30], bank[:40] if method == "Bank transfer" else ""))
    con.commit()


def remove_payout(con, user_id, method):
    con.execute("DELETE FROM payout_accounts WHERE user_id=? AND method=?", (user_id, method))
    con.commit()


def my_payouts(con, user_id):
    """The freelancer's own saved accounts: {method: row}."""
    return {r["method"]: r for r in con.execute("SELECT * FROM payout_accounts WHERE user_id=?", (user_id,))}


def payout_for_job(con, client_id, job_id):
    """Account details a client may see. Only the client of a job the freelancer accepted gets them:
    they are never shown in search results or on public profiles."""
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (job_id,)).fetchone()
    if not r or r["client_id"] != client_id:
        raise ValueError("This job is not yours.")
    if r["status"] not in ("accepted", "done"):
        raise ValueError("Payment details are shown after the freelancer accepts the job.")
    return my_payouts(con, r["freelancer_user_id"])


def j_fuser(con, j):
    return con.execute("SELECT user_id FROM freelancers WHERE id=?", (j["freelancer_id"],)).fetchone()[0]


def pay_job(con, client_id, job_id, method, reference=""):
    """Client records the payment for a job (amount = the job's budget). SkillLink does not move
    money: it keeps the record so both sides can see the job is paid."""
    j = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not j or j["client_id"] != client_id:
        raise ValueError("This job is not yours.")
    if j["status"] not in ("accepted", "done"):
        raise ValueError("You can pay only after the freelancer accepts the job.")
    if j["paid"]:
        raise ValueError("This job is already paid.")
    if method not in PAY_METHODS:
        raise ValueError("Choose a payment method.")
    ref = (reference or "").strip()
    if method != "Cash" and len(ref) < 4:
        raise ValueError("Enter the payment reference number (at least 4 characters).")
    con.execute("UPDATE jobs SET paid=1, pay_method=?, pay_ref=?, paid_at=CURRENT_TIMESTAMP WHERE id=?",
                (method, ref[:40], job_id))
    con.commit()


def confirm_payment(con, freelancer_user_id, job_id):
    """Freelancer confirms the money arrived. Only then can the client download the finished work."""
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (job_id,)).fetchone()
    if not r or r["freelancer_user_id"] != freelancer_user_id:
        raise ValueError("This job is not yours.")
    if not r["paid"]:
        raise ValueError("The client has not recorded a payment yet.")
    con.execute("UPDATE jobs SET pay_confirmed=1 WHERE id=?", (job_id,))
    con.commit()


# ======================= delivered work (locked until the payment is confirmed) =======================
MAX_FILE = 5 * 1024 * 1024        # 5 MB per file
MAX_FILES = 5                     # per job


def add_delivery(con, freelancer_user_id, job_id, filename, data):
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (job_id,)).fetchone()
    if not r or r["freelancer_user_id"] != freelancer_user_id:
        raise ValueError("This job is not yours.")
    if r["status"] not in ("accepted", "done"):
        raise ValueError("You can upload work only after you accept the job.")
    if not data:
        raise ValueError("The file is empty or could not be read.")
    if len(data) > MAX_FILE:
        raise ValueError("The file is too large. The limit is 5 MB.")
    n = con.execute("SELECT COUNT(*) FROM deliveries WHERE job_id=?", (job_id,)).fetchone()[0]
    if n >= MAX_FILES:
        raise ValueError(f"You can upload at most {MAX_FILES} files per job.")
    name = os.path.basename((filename or "work").replace("\\", "/")).strip()[:80] or "work"
    con.execute("INSERT INTO deliveries(job_id, filename, size, data) VALUES(?,?,?,?)",
                (job_id, name, len(data), data))
    con.commit()


def list_deliveries(con, user_id, job_id):
    """File names and sizes only (never the file itself), visible to both sides of the job."""
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (job_id,)).fetchone()
    if not r or user_id not in (r["client_id"], r["freelancer_user_id"]):
        raise ValueError("This job is not yours.")
    return con.execute("SELECT id, filename, size, uploaded_at FROM deliveries WHERE job_id=? ORDER BY id",
                       (job_id,)).fetchall()


def get_delivery(con, user_id, delivery_id):
    """Returns (filename, bytes). The client gets the file only after the freelancer confirmed the payment."""
    d = con.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
    if not d:
        raise ValueError("File not found.")
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (d["job_id"],)).fetchone()
    if user_id == r["freelancer_user_id"]:
        return d["filename"], bytes(d["data"])
    if user_id != r["client_id"]:
        raise ValueError("This file is not yours.")
    if not r["paid"]:
        raise ValueError("Pay for this job first to download the work.")
    if not r["pay_confirmed"]:
        raise ValueError("Waiting for the freelancer to confirm your payment.")
    return d["filename"], bytes(d["data"])


def preview_delivery(con, user_id, delivery_id, locked_size=240):
    """A picture the app can show for an image file, or None for other file types.
    For a client who has not paid (or whose payment is not confirmed yet) it is a tiny pixelated copy,
    so they can see roughly what it is but cannot use it. After payment the preview is clearer."""
    d = con.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
    if not d:
        return None
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (d["job_id"],)).fetchone()
    if user_id not in (r["client_id"], r["freelancer_user_id"]):
        return None
    try:
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(bytes(d["data"]))).convert("RGB")
    except Exception:
        return None                                         # not an image (pdf, zip, doc ...)
    unlocked = user_id == r["freelancer_user_id"] or (r["paid"] and r["pay_confirmed"])
    if unlocked:
        im.thumbnail((420, 420))
    else:
        im.thumbnail((14, 14))                              # throw away almost all detail
        im = im.resize((locked_size, max(1, locked_size * im.height // max(im.width, 1))), Image.NEAREST)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=80)
    return out.getvalue()


def delete_delivery(con, freelancer_user_id, delivery_id):
    d = con.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
    if not d:
        return
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (d["job_id"],)).fetchone()
    if r["freelancer_user_id"] != freelancer_user_id:
        raise ValueError("This job is not yours.")
    if r["paid"]:
        raise ValueError("You cannot remove files after the client has paid.")
    con.execute("DELETE FROM deliveries WHERE id=?", (delivery_id,))
    con.commit()


# ======================= chat (one conversation per job) =======================
def _chat_job(con, user_id, job_id):
    r = con.execute(_JOB_SELECT + " WHERE j.id=?", (job_id,)).fetchone()
    if not r or user_id not in (r["client_id"], r["freelancer_user_id"]):
        raise ValueError("This chat is not yours.")
    return r


def send_message(con, user_id, job_id, body):
    r = _chat_job(con, user_id, job_id)
    if r["status"] == "declined":
        raise ValueError("This request was declined, so the chat is closed.")
    body = (body or "").strip()
    if not body:
        raise ValueError("Type a message first.")
    con.execute("INSERT INTO messages(job_id,sender_id,body) VALUES(?,?,?)", (job_id, user_id, body[:500]))
    con.commit()


def messages_for_job(con, user_id, job_id):
    _chat_job(con, user_id, job_id)
    return [dict(m) for m in con.execute(
        "SELECT m.*, u.full_name AS sender_name FROM messages m JOIN users u ON u.id=m.sender_id "
        "WHERE m.job_id=? ORDER BY m.id", (job_id,))]


def mark_chat_read(con, user_id, job_id):
    """Called when a user opens a chat: everything in it up to now counts as seen."""
    last = con.execute("SELECT COALESCE(MAX(id),0) FROM messages WHERE job_id=?", (job_id,)).fetchone()[0]
    con.execute("INSERT INTO chat_reads(job_id,user_id,last_id) VALUES(?,?,?) "
                "ON CONFLICT(job_id,user_id) DO UPDATE SET last_id=excluded.last_id", (job_id, user_id, last))
    con.commit()


_UNREAD = """
    FROM messages m
    JOIN jobs j ON j.id = m.job_id
    JOIN freelancers f ON f.id = j.freelancer_id
    LEFT JOIN chat_reads r ON r.job_id = m.job_id AND r.user_id = ?
    WHERE (j.client_id = ? OR f.user_id = ?) AND m.sender_id != ? AND m.id > COALESCE(r.last_id, 0)"""


def unread_by_job(con, user_id):
    """{job_id: number of messages from the other person that this user has not opened yet}"""
    return {r[0]: r[1] for r in con.execute(
        "SELECT m.job_id, COUNT(*) " + _UNREAD + " GROUP BY m.job_id", (user_id,) * 4)}


def latest_unread(con, user_id):
    r = con.execute("SELECT u.full_name AS sender_name, m.body " + _UNREAD.replace(
        "FROM messages m", "FROM messages m JOIN users u ON u.id = m.sender_id") +
        " ORDER BY m.id DESC LIMIT 1", (user_id,) * 4).fetchone()
    return dict(r) if r else None


def notification_snapshot(con, user):
    """What the bell shows: job alerts (new requests / jobs to rate) and unread chat messages."""
    if user["role"] == "client":          # jobs whose work the client can now download
        pay = con.execute("SELECT COUNT(*) FROM jobs WHERE client_id=? AND paid=1 AND pay_confirmed=1",
                          (user["id"],)).fetchone()[0]
    elif user["role"] == "freelancer":    # payments the freelancer still has to confirm
        pay = con.execute("SELECT COUNT(*) FROM jobs j JOIN freelancers f ON f.id=j.freelancer_id "
                          "WHERE f.user_id=? AND j.paid=1 AND j.pay_confirmed=0", (user["id"],)).fetchone()[0]
    else:
        pay = 0
    return {"jobs": alert_count(con, user),
            "messages": sum(unread_by_job(con, user["id"]).values()),
            "pay": pay}


def notification_count(con, user):
    snap = notification_snapshot(con, user)
    return snap["jobs"] + snap["messages"]


# ======================= admin =======================
def all_users(con):
    return [dict(r) for r in con.execute("SELECT id, username, full_name, role FROM users ORDER BY role, full_name")]


def all_jobs(con):
    return [dict(r) for r in con.execute(_JOB_SELECT + " ORDER BY j.id DESC")]


def stats(con):
    q = lambda sql: con.execute(sql).fetchone()[0]
    return {"Users": q("SELECT COUNT(*) FROM users WHERE role!='admin'"),
            "Freelancers": q("SELECT COUNT(*) FROM users WHERE role='freelancer'"),
            "Clients": q("SELECT COUNT(*) FROM users WHERE role='client'"),
            "Jobs": q("SELECT COUNT(*) FROM jobs"),
            "Completed": q("SELECT COUNT(*) FROM jobs WHERE status='done'"),
            "Paid": q("SELECT COUNT(*) FROM jobs WHERE paid=1")}


# ======================= alerts (badges) =======================
def alert_count(con, user):
    """Freelancer: new pending requests. Client: finished jobs waiting for a rating."""
    if user["role"] == "freelancer":
        return con.execute("SELECT COUNT(*) FROM jobs j JOIN freelancers f ON f.id=j.freelancer_id "
                           "WHERE f.user_id=? AND j.status='pending'", (user["id"],)).fetchone()[0]
    if user["role"] == "client":
        return con.execute("SELECT COUNT(*) FROM jobs WHERE client_id=? AND status='done' AND rating IS NULL",
                           (user["id"],)).fetchone()[0]
    return 0


# ======================= admin controls =======================
def _delete_job(con, job_id):
    j = con.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not j:
        return
    if j["rating"] is not None:   # take the rating back out of the freelancer's average
        con.execute("UPDATE freelancers SET rating_sum=rating_sum-?, rating_count=rating_count-1 WHERE id=?",
                    (j["rating"], j["freelancer_id"]))
        con.execute("UPDATE freelancers SET rating = CASE WHEN rating_count>0 "
                    "THEN rating_sum/rating_count ELSE 3.0 END WHERE id=?", (j["freelancer_id"],))
    con.execute("DELETE FROM messages WHERE job_id=?", (job_id,))
    con.execute("DELETE FROM deliveries WHERE job_id=?", (job_id,))
    con.execute("DELETE FROM jobs WHERE id=?", (job_id,))


def delete_job(con, job_id):
    _delete_job(con, job_id)
    con.commit()


def delete_user(con, user_id):
    u = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not u:
        raise ValueError("User not found.")
    if u["role"] == "admin":
        raise ValueError("Admin accounts cannot be deleted.")
    ids = [r[0] for r in con.execute(
        "SELECT id FROM jobs WHERE client_id=? OR freelancer_id IN (SELECT id FROM freelancers WHERE user_id=?)",
        (user_id, user_id))]
    for jid in ids:
        _delete_job(con, jid)
    con.execute("DELETE FROM payout_accounts WHERE user_id=?", (user_id,))
    f = con.execute("SELECT id FROM freelancers WHERE user_id=?", (user_id,)).fetchone()
    if f:
        con.execute("DELETE FROM freelancer_skills WHERE freelancer_id=?", (f["id"],))
        con.execute("DELETE FROM freelancers WHERE id=?", (f["id"],))
    con.execute("DELETE FROM users WHERE id=?", (user_id,))
    con.commit()


def reset_password(con, user_id, new_password="1234"):
    salt = os.urandom(16).hex()
    con.execute("UPDATE users SET salt=?, pw_hash=? WHERE id=?",
                (salt, _hash(new_password, salt), user_id))
    con.commit()