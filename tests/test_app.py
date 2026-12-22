import io
from PIL import Image
import app as server
from validator import validate

RULE = server.RULES["scholarship"]
GOOD = {"name": "Lakshmi Devi", "dob": "05/08/2005", "mobile": "9876543210", "income": "90000"}

def test_clean_form():
    assert validate(GOOD, RULE, "Name: Lakshmi Devi\nDOB: 05/08/2005") == []

def test_suggests_without_editing():
    form = {**GOOD, "mobile": "+91 98765 43210"}
    assert validate(form, RULE)[0]["suggestion"] == "9876543210"
    assert form["mobile"] == "+91 98765 43210"

def test_missing_and_mismatch():
    codes = {i["code"] for i in validate({**GOOD, "income": ""}, RULE, "Name: Ravi Kumar\nDOB: 05/08/2005")}
    assert codes == {"missing", "mismatch"}

def test_api_and_audit(tmp_path, monkeypatch):
    monkeypatch.setenv("AUDIT_DB", str(tmp_path / "a.db"))
    monkeypatch.setattr(server.pytesseract, "image_to_string", lambda _: "Name: Lakshmi Devi\nDOB: 05/08/2005")
    png = io.BytesIO()
    Image.new("RGB", (20, 20)).save(png, "PNG")
    png.seek(0)
    client = server.app.test_client()
    res = client.post("/api/validate", data={**GOOD, "service": "scholarship", "document": (png, "id.png")})
    assert res.json["issues"] == []
    assert client.get("/api/audit").status_code == 401
    png = io.BytesIO()
    Image.new("RGB", (20, 20)).save(png, "PNG")
    png.seek(0)
    ref = client.post("/api/submit", data={**GOOD, "service": "scholarship", "document": (png, "id.png")}).json["ref"]
    monkeypatch.setenv("OFFICER_PASSWORD", "test-pass")
    assert client.post("/api/login", json={"password": "wrong"}).status_code == 401
    client.post("/api/login", json={"password": "test-pass"})
    assert client.get("/api/applications").json[0]["ref"] == ref
    client.post(f"/api/applications/{ref}", json={"status": "Approved"})
    assert client.get(f"/api/status/{ref}").json["status"] == "Approved"
    assert client.get("/api/audit").json["intact"] is True
