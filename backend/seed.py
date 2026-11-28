from main import SessionLocal, Claim, AuditLog, Finding


db = SessionLocal()
if db.query(Claim).count() == 0:
    claims = [
        Claim(patient_name="Aarav Sharma", policy_number="POL-784512", hospital_name="Apollo Hospitals",
              diagnosis="Acute appendicitis", admission_date="2026-10-12", discharge_date="2026-10-14",
              total_bill=187500, status="UNDER_REVIEW", assigned_to="Claims Reviewer",
              pending_action="Review findings", delay_reason="Policy clause verification"),
        Claim(patient_name="Meera Iyer", policy_number="POL-231908", hospital_name="Fortis Healthcare",
              diagnosis="Gallstone", admission_date="2026-11-04", discharge_date="2026-11-07",
              total_bill=238000, status="PENDING_DOCUMENTS", assigned_to="Document Desk",
              pending_action="Upload policy and prescription", delay_reason="Required documents missing"),
        Claim(patient_name="Rohan Kapoor", policy_number="POL-555201", hospital_name="Manipal Hospitals",
              diagnosis="Typhoid fever", admission_date="2026-11-18", discharge_date="2026-11-20",
              total_bill=92000, status="APPROVED", assigned_to="Settlement Team",
              pending_action="Process settlement", delay_reason=""),
        Claim(patient_name="Nisha Verma", policy_number="POL-884130", hospital_name="Max Healthcare",
              diagnosis="Pneumonia", admission_date="2026-10-28", discharge_date="2026-11-01",
              total_bill=154600, status="QUERY_RAISED", assigned_to="Claimant / Hospital",
              pending_action="Respond to reviewer query", delay_reason="Additional discharge evidence requested"),
    ]
    db.add_all(claims)
    db.flush()
    for claim in claims:
        db.add(AuditLog(claim_id=claim.id, event="DEMO_CLAIM_SEEDED", actor="System",
                        details="Sample demo claim created"))
    db.add(Finding(claim_id=claims[0].id, category="POLICY", severity="MEDIUM",
                   title="Room rent clause verification",
                   description="The room rent limit may apply. Human review is required before a coverage decision.",
                   evidence="Room rent is limited to 2 percent of the sum insured per day.",
                   source_reference="Clause HC-7.3, Page 7", confidence=75))
    db.commit()
db.close()
print("Demo data seeded")
