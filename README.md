# AI Cashless Claims, Discharge & Claim-Status Copilot

End-to-end Next.js and FastAPI application for cashless insurance claim intake, document extraction, policy evidence review, billing analysis, human decisions, settlement, and operational status tracking.

## Run locally

### Backend

```powershell
cd backend
python -m pip install -r requirements.txt
python seed.py
python -m uvicorn main:app --reload --port 8000
```

Optional Groq support:

```powershell
Copy-Item .env.example .env
# Set GROQ_API_KEY and GROQ_MODEL in .env
```

API documentation: `http://localhost:8000/docs`

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Demo workflow

1. Create or select a claim.
2. Upload BILL, POLICY, PRESCRIPTION, and DISCHARGE documents.
3. Run claim analysis.
4. Review findings and exact policy references.
5. Approve, raise a query, reject, or settle an approved claim.

## Notes

- Financial amounts are stored as integer paise.
- Groq calls happen only in the backend.
- No API key is required for deterministic fallback behavior.
- OCR requires Tesseract to be available on the system.
