import hashlib, hmac, io, json, os, secrets, sqlite3
from datetime import datetime, timezone
from pathlib import Path
import pytesseract
from flask import Flask, jsonify, request, session
from PIL import Image
from validator import validate

ROOT = Path(__file__).parent
RULES = json.loads((ROOT / "rules.json").read_text())
app = Flask(__name__, static_folder="static")
app.config.update(MAX_CONTENT_LENGTH=3 * 1024 * 1024, SESSION_COOKIE_SAMESITE="Strict")
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)

def db():
    con = sqlite3.connect(os.getenv("AUDIT_DB", ROOT / "audit.db"))
    con.execute("CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT, event TEXT, hash TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS applications(ref TEXT PRIMARY KEY, service TEXT, data TEXT, warnings TEXT, status TEXT, remark TEXT)")
    return con

def audit(event):
    con = db()
    with con:
        con.execute("BEGIN IMMEDIATE")
        prev = con.execute("SELECT hash FROM audit ORDER BY id DESC LIMIT 1").fetchone()
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        digest = hashlib.sha256(f"{prev[0] if prev else ''}|{at}|{event}".encode()).hexdigest()
        con.execute("INSERT INTO audit(at,event,hash) VALUES(?,?,?)", (at, event, digest))
    con.close()

@app.get("/")
def home():
    return app.send_static_file("index.html")

@app.get("/api/services")
def services():
    return jsonify(RULES)

def run_check():
    service = request.form.get("service")
    if service not in RULES:
        return jsonify(error="Unknown service"), 400
    text, upload = None, request.files.get("document")
    if upload and upload.filename:
        try:
            image = Image.open(io.BytesIO(upload.read()))
            if image.format not in ("JPEG", "PNG"):
                raise ValueError
            text = pytesseract.image_to_string(image)
        except pytesseract.TesseractNotFoundError:
            return jsonify(error="Tesseract is not installed"), 503
        except Exception:
            return jsonify(error="Upload a readable JPG or PNG"), 400
    issues = validate(request.form, RULES[service], text, request.form.get("lang", "en"))
    if text is None:
        issues.append({"field": "document", "code": "missing", "severity": "error",
                       "message": "Attach a JPG or PNG proof.", "suggestion": None})
    audit(f"validated {service}: " + ",".join(f"{i['field']}:{i['code']}" for i in issues))
    return jsonify(issues=issues)

@app.post("/api/validate")
def check():
    return run_check()

def query(sql, args=()):
    con = db()
    with con:
        rows = con.execute(sql, args).fetchall()
    con.close()
    return rows

@app.post("/api/submit")
def submit():
    result = app.make_response(run_check())
    if result.status_code != 200:
        return result
    issues = result.get_json()["issues"]
    if any(i["severity"] == "error" for i in issues):
        return jsonify(error="Fix the errors before submitting", issues=issues), 422
    ref = "CC-" + secrets.token_hex(6).upper()
    data = {k: request.form.get(k, "") for k in ["name", "dob", "mobile", "pin", "income", "address"]}
    warnings = [f"{i['field']}: {i['message']}" for i in issues]
    query("INSERT INTO applications VALUES(?,?,?,?,?,?)",
          (ref, request.form["service"], json.dumps(data), json.dumps(warnings), "Pending review", ""))
    audit(f"submitted {ref}")
    return jsonify(ref=ref)

@app.get("/api/status/<ref>")
def status(ref):
    rows = query("SELECT status, remark FROM applications WHERE ref=?", (ref,))
    if not rows:
        return jsonify(error="Reference not found"), 404
    return jsonify(status=rows[0][0], remark=rows[0][1])

@app.post("/api/login")
def login():
    expected = os.getenv("OFFICER_PASSWORD")
    given = (request.get_json(silent=True) or {}).get("password", "")
    if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
        return jsonify(error="Login failed"), 401
    session["officer"] = True
    return jsonify(ok=True)

@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)

@app.get("/api/applications")
def applications():
    if not session.get("officer"):
        return jsonify(error="Login required"), 401
    rows = query("SELECT * FROM applications ORDER BY rowid DESC")
    return jsonify([{"ref": r[0], "service": r[1], "data": json.loads(r[2]),
                     "warnings": json.loads(r[3]), "status": r[4], "remark": r[5]} for r in rows])

@app.post("/api/applications/<ref>")
def decide(ref):
    if not session.get("officer"):
        return jsonify(error="Login required"), 401
    body = request.get_json(silent=True) or {}
    if body.get("status") not in ("Approved", "Returned for correction", "Rejected"):
        return jsonify(error="Invalid status"), 400
    query("UPDATE applications SET status=?, remark=? WHERE ref=?",
          (body["status"], str(body.get("remark", ""))[:300], ref))
    audit(f"officer set {ref} to {body['status']}")
    return jsonify(ok=True)

@app.get("/api/audit")
def trail():
    if not session.get("officer"):
        return jsonify(error="Login required"), 401
    con = db()
    rows = con.execute("SELECT at,event,hash FROM audit ORDER BY id").fetchall()
    con.close()
    prev, intact = "", True
    for at, event, digest in rows:
        intact &= digest == hashlib.sha256(f"{prev}|{at}|{event}".encode()).hexdigest()
        prev = digest
    return jsonify(intact=bool(intact), entries=rows[-50:])

if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=5000)
