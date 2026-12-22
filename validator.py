"""Pure validation logic. It reports issues and never edits the input."""
import re
from datetime import date, datetime
from sklearn.feature_extraction.text import TfidfVectorizer

PATTERNS = {"mobile": r"[6-9]\d{9}", "pin": r"[1-9]\d{5}", "income": r"\d+"}
MESSAGES = {
 "missing": {"en": "is required.", "hi": "भरना आवश्यक है।", "te": "తప్పనిసరిగా నింపాలి."},
 "format": {"en": "has an invalid format.", "hi": "का प्रारूप गलत है।", "te": "ఫార్మాట్ తప్పుగా ఉంది."},
 "age": {"en": "gives an age below the minimum.", "hi": "के अनुसार आयु न्यूनतम से कम है।", "te": "ప్రకారం వయస్సు కనీస పరిమితి కంటే తక్కువ."},
 "limit": {"en": "is above the limit; an officer decides.", "hi": "सीमा से अधिक है; निर्णय अधिकारी करेंगे।", "te": "పరిమితి కంటే ఎక్కువ; అధికారి నిర్ణయిస్తారు."},
 "mismatch": {"en": "differs from the document.", "hi": "दस्तावेज़ से अलग है।", "te": "పత్రంతో సరిపోలడం లేదు."},
 "unread": {"en": "could not be checked against the document.", "hi": "का दस्तावेज़ से मिलान नहीं हो सका।", "te": "పత్రంతో సరిచూడలేకపోయాం."},
}

def parse_dob(value):
    try:
        d = datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError:
        return None
    return d if date(1900, 1, 1) <= d <= date.today() else None

def similarity(a, b):
    """Character n-gram cosine similarity, tolerant of small OCR slips."""
    m = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3)).fit_transform([a, b])
    return float((m[0] @ m[1].T).toarray()[0, 0])

def validate(form, rule, doc_text=None, lang="en"):
    issues = []
    def add(field, code, severity="error", suggestion=None):
        issues.append({"field": field, "code": code, "severity": severity,
                       "message": MESSAGES[code].get(lang, MESSAGES[code]["en"]), "suggestion": suggestion})
    for field in ["name", "dob", "mobile", "pin", "income", "address"]:
        v = str(form.get(field, "")).strip()
        if not v:
            if field in rule["required"]:
                add(field, "missing")
        elif field == "dob":
            d = parse_dob(v)
            if not d:
                add(field, "format")
            else:
                t = date.today()
                if t.year - d.year - ((t.month, t.day) < (d.month, d.day)) < rule["min_age"]:
                    add(field, "age")
        elif field in PATTERNS and not re.fullmatch(PATTERNS[field], v):
            fixed = re.sub(r"[\s,₹-]", "", v)
            if field == "mobile":
                fixed = re.sub(r"^(\+91|0)(?=\d{10}$)", "", fixed)
            add(field, "format", suggestion=fixed if re.fullmatch(PATTERNS[field], fixed) else None)
        elif field == "income" and rule["max_income"] and int(v) > rule["max_income"]:
            add(field, "limit", "warning")
    if doc_text is not None:
        for field, label in [("name", "Name"), ("dob", "DOB")]:
            v = str(form.get(field, "")).strip()
            if not v:
                continue
            m = re.search(label + r"\s*[:\-]\s*(.+)", doc_text, re.I)
            if not m:
                add(field, "unread", "warning")
                continue
            found = m.group(1).strip()
            same = v == found if field == "dob" else similarity(v.lower(), found.lower()) > 0.95
            if not same:
                add(field, "mismatch", "warning", found)
    return issues
