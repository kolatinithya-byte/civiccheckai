import hashlib, io, json, os, sqlite3
from datetime import datetime, timezone
from pathlib import Path
import pytesseract
from flask import Flask, jsonify, request
from PIL import Image
from validator import validate

ROOT = Path(__file__).parent
RULES = json.loads((ROOT / "rules.json").read_text())
app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 3 * 1024 * 1024

def db():
    con = sqlite3.connect(os.getenv("AUDIT_DB", ROOT / "audit.db"))
    con.execute("CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, at TEXT, event TEXT, hash TEXT)")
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

@app.post("/api/validate")
def check():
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

@app.get("/api/audit")
def trail():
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
