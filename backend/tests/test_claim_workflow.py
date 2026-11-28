from fastapi.testclient import TestClient
from main import app


client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_analyze_and_review_workflow():
    created = client.post("/api/claims", json={
        "patient_name": "Test Patient",
        "policy_number": "TEST-001",
        "hospital_name": "Test Hospital",
        "diagnosis": "Test diagnosis",
        "admission_date": "2026-11-01",
        "discharge_date": "2026-11-03",
        "total_bill": 500000,
    })
    assert created.status_code == 200
    claim_id = created.json()["id"]
    analyzed = client.post(f"/api/claims/{claim_id}/analyze")
    assert analyzed.status_code == 200
    assert analyzed.json()["overall_result"] == "INCOMPLETE"
    reviewed = client.post(f"/api/claims/{claim_id}/review", json={
        "reviewer": "Test Reviewer", "action": "QUERY", "comments": "Need documents"
    })
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "QUERY_RAISED"
