# CivicCheck AI
**Prevent the error before it becomes a rejection.** PS-INFRA-03, Team CodeX, Pragati University.

## Run
    docker build -t civiccheck . && docker run -p 5000:5000 civiccheck
Or install Tesseract, then `pip install -r requirements.txt && python app.py`. Open http://localhost:5000. Test with `python -m pytest`.

## Architecture
```mermaid
flowchart LR
  U[Citizen] --> W[Web UI] --> F[Flask API]
  F --> O[Tesseract OCR] --> V[Rules + n-gram name matching]
  F --> V
  F --> A[(SQLite hash-chained audit)]
  V --> R[Multilingual report] --> U
  U --> G[Authority decides]
```
## Design choices
- Suggestions change only the citizen's draft, on click.
- Rules per service live in `rules.json`; restart after editing.
- The audit log stores field names and issue codes, not values.

## Limits
- Prototype with sample data only; no login, encryption or portal integration. Do not use real personal documents.
- OCR reads English text with `Name:` and `DOB:` labels. No PDF or blur check yet.
- Name matching is a similarity measure, not a trained model.
- The hash chain detects edits, not removal of the newest entries or a full rewrite.
- Hindi and Telugu messages need review by native speakers. The missing-document message is English only.

## Next
MySQL, PDF support, blur check, measured evaluation on unseen forms.
