"""End-to-end checks for the dual-receipt review and counting workflow."""
import threading

import pytest

CANVASS = "HARBOR-06"
UNIT_A = "UNIT-H-201"
UNIT_B = "UNIT-H-601"
UNIT_C = "UNIT-H-301"


def _history_cases():
    # Direct receipts: mostly upheld. Proxy: rising overturns in latest era.
    return [
        {"era_ref": "ERA-D01", "entry_kind": "direct", "result": "upheld"},
        {"era_ref": "ERA-D01", "entry_kind": "direct", "result": "upheld"},
        {"era_ref": "ERA-D02", "entry_kind": "direct", "result": "upheld"},
        {"era_ref": "ERA-D02", "entry_kind": "direct", "result": "overturned"},
        {"era_ref": "ERA-P01", "entry_kind": "proxy", "submitter_ref": "AGE-A1",
         "submitter_name": "周阿姨", "result": "upheld"},
        {"era_ref": "ERA-P01", "entry_kind": "proxy", "submitter_ref": "AGE-A1",
         "submitter_name": "周阿姨", "result": "upheld"},
        {"era_ref": "ERA-P01", "entry_kind": "proxy", "submitter_ref": "AGE-A1",
         "submitter_name": "周阿姨", "result": "overturned"},
        {"era_ref": "ERA-P02", "entry_kind": "proxy", "submitter_ref": "AGE-A1",
         "submitter_name": "周阿姨", "result": "overturned"},
        {"era_ref": "ERA-P02", "entry_kind": "proxy", "submitter_ref": "AGE-A1",
         "submitter_name": "周阿姨", "result": "overturned"},
        {"era_ref": "ERA-P02", "entry_kind": "proxy", "submitter_ref": "AGE-A2",
         "submitter_name": "吴叔", "result": "upheld"},
        {"era_ref": "ERA-P02", "entry_kind": "proxy", "submitter_ref": "AGE-A2",
         "submitter_name": "吴叔", "result": "overturned"},
    ]


@pytest.fixture()
def exercise(client):
    r = client.post("/canvasses", json={
        "code": CANVASS, "building_label": "溪港六号楼意向演练", "quorum_pct": 75},
        headers=client.hdr("admin"))
    assert r.status_code == 201, r.text
    for ref, floor in ((UNIT_A, 2), (UNIT_B, 6), (UNIT_C, 3)):
        r = client.post(f"/canvasses/{CANVASS}/units", json={
            "unit_ref": ref, "floor_no": floor, "use_kind": "residential"},
            headers=client.hdr("admin"))
        assert r.status_code == 201, r.text
        r = client.post(f"/canvasses/{CANVASS}/units/{ref}/eligibility",
                        json={"eligible": True}, headers=client.hdr("admin"))
        assert r.status_code == 200, r.text
    for case in _history_cases():
        r = client.post("/review-history", json=case, headers=client.hdr("reviewer1"))
        assert r.status_code == 201, r.text
    return client


def _proxy(client, unit, auth_ref, submitter_ref, name):
    r = client.post(f"/canvasses/{CANVASS}/units/{unit}/proxy", json={
        "authorization_ref": auth_ref, "submitter_ref": submitter_ref,
        "submitter_name": name, "relationship": "子女"}, headers=client.hdr("admin"))
    assert r.status_code == 201, r.text


def _receipt(client, unit, claim, sentiment, kind="direct", **extra):
    body = {"claim_ref": claim, "sentiment": sentiment, "entry_kind": kind,
            "signer_name": extra.pop("signer_name", "户主" if kind == "direct" else "代签人")}
    body.update(extra)
    r = client.post(f"/canvasses/{CANVASS}/units/{unit}/receipts",
                    json=body, headers=client.hdr("operator"))
    assert r.status_code == 201, r.text
    return r.json()


def test_both_contradictory_receipts_are_kept(exercise):
    client = exercise
    # Door-to-door registration says support.
    direct = _receipt(client, UNIT_A, "CLAIM-A-DIRECT", "support")
    assert direct["entry_kind"] == "direct"
    # Relative submits an opposing receipt with a valid current authorization.
    _proxy(client, UNIT_A, "AUTH-A-1", "AGE-A1", "周阿姨")
    proxy_receipt = _receipt(
        client, UNIT_A, "CLAIM-A-PROXY", "oppose", kind="proxy",
        authorization_ref="AUTH-A-1", submitter_ref="AGE-A1", submitter_name="周阿姨")
    assert proxy_receipt["entry_kind"] == "proxy"

    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_A}/receipts",
                   headers=client.hdr("reviewer1"))
    assert r.status_code == 200
    claims = {row["claim_ref"] for row in r.json()["receipts"]}
    assert claims == {"CLAIM-A-DIRECT", "CLAIM-A-PROXY"}

    # Nothing counted while the household is awaiting verification.
    r = client.get(f"/canvasses/{CANVASS}/review-queue", headers=client.hdr("reviewer1"))
    assert UNIT_A in {row["unit_ref"] for row in r.json()["pending"]}


def test_pending_household_is_neither_support_nor_abstain(exercise):
    client = exercise
    _receipt(client, UNIT_A, "CLAIM-A-DIRECT", "support")
    # Only confirmed households enter the band counts.
    from domain.counting import grouped_counts, totals
    from core.db import transaction
    with transaction() as conn:
        counts = grouped_counts(conn, CANVASS)
        summary = totals(counts)
    assert summary["eligible"] == 3
    assert summary["confirmed"] == 0
    assert summary["pending"] == 3
    assert summary["support"] == summary["oppose"] == summary["abstain"] == 0


def test_review_picks_one_effective_opinion_and_records_basis(exercise):
    client = exercise
    _receipt(client, UNIT_A, "CLAIM-A-DIRECT", "support", signer_name="户主本人")
    _proxy(client, UNIT_A, "AUTH-A-1", "AGE-A1", "周阿姨")
    _receipt(client, UNIT_A, "CLAIM-A-PROXY", "oppose", kind="proxy",
             authorization_ref="AUTH-A-1", submitter_ref="AGE-A1", submitter_name="周阿姨")

    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews", json={
        "request_ref": "REV-A-001", "chosen_claim_ref": "CLAIM-A-DIRECT",
        "basis_note": "入户回执由户主当面签字，代交回执授权依据不足，采信直接回执。"},
        headers=client.hdr("reviewer1"))
    assert r.status_code == 201, r.text
    assert r.json()["idempotent"] is False

    # Reviewer can look up which receipt was accepted and why.
    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews",
                   headers=client.hdr("reviewer2"))
    detail = r.json()
    assert detail["review_status"] == "confirmed"
    assert detail["effective"]["chosen_claim_ref"] == "CLAIM-A-DIRECT"
    assert detail["effective"]["sentiment"] == "support"
    assert "入户回执" in detail["effective"]["basis_note"]
    assert detail["effective"]["reviewed_by"] == "reviewer1"

    from domain.counting import grouped_counts, totals
    from core.db import transaction
    with transaction() as conn:
        summary = totals(grouped_counts(conn, CANVASS))
    assert summary["confirmed"] == 1
    assert summary["support"] == 1
    assert summary["oppose"] == 0
    assert summary["pending"] == 2


def test_idempotent_retry_does_not_duplicate(exercise):
    client = exercise
    _receipt(client, UNIT_A, "CLAIM-A-DIRECT", "support")
    payload = {"request_ref": "REV-A-002", "chosen_claim_ref": "CLAIM-A-DIRECT",
               "basis_note": "网络重试场景：同一份复核决定只应落账一次。"}
    first = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews",
                        json=payload, headers=client.hdr("reviewer1"))
    assert first.status_code == 201
    second = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews",
                         json=payload, headers=client.hdr("reviewer1"))
    assert second.status_code == 201
    assert second.json()["idempotent"] is True
    assert second.json()["ledger"]["id"] == first.json()["ledger"]["id"]

    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews",
                   headers=client.hdr("reviewer1"))
    assert r.json()["review_count"] == 1


def test_concurrent_reviewers_only_one_decision_survives(exercise):
    client = exercise
    _receipt(client, UNIT_B, "CLAIM-B-DIRECT", "oppose")
    results = []
    barrier = threading.Barrier(2)

    def decide(username, request_ref):
        token = client.tokens[username]
        from fastapi.testclient import TestClient  # fresh client per thread
        local = TestClient(client.app)
        barrier.wait()
        resp = local.post(
            f"/canvasses/{CANVASS}/units/{UNIT_B}/reviews",
            json={"request_ref": request_ref, "chosen_claim_ref": "CLAIM-B-DIRECT",
                  "basis_note": f"{username} 现场复核，采信入户回执。"},
            headers={"Authorization": f"Bearer {token}"})
        results.append((username, resp.status_code, resp.json()))

    t1 = threading.Thread(target=decide, args=("reviewer1", "REV-B-001"))
    t2 = threading.Thread(target=decide, args=("reviewer2", "REV-B-002"))
    t1.start(); t2.start(); t1.join(); t2.join()

    statuses = sorted(status for _, status, _ in results)
    assert statuses == [201, 409], results
    winner = next(body for _, status, body in results if status == 201)
    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_B}/reviews",
                   headers=client.hdr("reviewer1"))
    assert r.json()["effective"]["id"] == winner["ledger"]["id"]
    assert r.json()["review_count"] == 1


def test_overturn_risk_reflects_history_and_new_submitter(exercise):
    client = exercise
    # Known submitter A1: latest era proxy overturns are frequent.
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_B}/proxy", json={
        "authorization_ref": "AUTH-B-1", "submitter_ref": "AGE-A1",
        "submitter_name": "周阿姨", "relationship": "子女"}, headers=client.hdr("admin"))
    assert r.status_code == 201
    _receipt(client, UNIT_B, "CLAIM-B-DIRECT", "support")
    _receipt(client, UNIT_B, "CLAIM-B-PROXY", "oppose", kind="proxy",
             authorization_ref="AUTH-B-1", submitter_ref="AGE-A1", submitter_name="周阿姨")
    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_B}/review-risk",
                   headers=client.hdr("reviewer1"))
    assert r.status_code == 200
    by_kind = {item["entry_kind"]: item["risk"] for item in r.json()["assessments"]}
    proxy_risk = by_kind["proxy"]
    assert proxy_risk["submitter_track_record"] is True
    assert proxy_risk["recent_era_overturned"] >= 1
    assert proxy_risk["recent_era_overturn_mean"] > proxy_risk["kind_prior_mean"]
    direct_risk = by_kind["direct"]
    assert direct_risk["recent_era_overturn_mean"] < proxy_risk["recent_era_overturn_mean"]

    # Brand-new submitter: no track record, only the kind-level prior applies.
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_C}/proxy", json={
        "authorization_ref": "AUTH-C-1", "submitter_ref": "AGE-NEW",
        "submitter_name": "新来的代交人", "relationship": "远亲"}, headers=client.hdr("admin"))
    assert r.status_code == 201
    _receipt(client, UNIT_C, "CLAIM-C-PROXY", "support", kind="proxy",
             authorization_ref="AUTH-C-1", submitter_ref="AGE-NEW",
             submitter_name="新来的代交人")
    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_C}/review-risk",
                   headers=client.hdr("reviewer1"))
    new_risk = r.json()["assessments"][0]["risk"]
    assert new_risk["submitter_track_record"] is False
    assert new_risk["submitter_cases"] == 0


def test_owner_changing_mind_reopens_review(exercise):
    client = exercise
    _receipt(client, UNIT_A, "CLAIM-A-1", "oppose")
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews", json={
        "request_ref": "REV-A-010", "chosen_claim_ref": "CLAIM-A-1",
        "basis_note": "首次复核，采信入户反对回执。"}, headers=client.hdr("reviewer1"))
    assert r.status_code == 201
    # The household head later changes their mind and files a fresh receipt.
    _receipt(client, UNIT_A, "CLAIM-A-2", "support")
    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews",
                   headers=client.hdr("reviewer1"))
    assert r.json()["review_status"] == "pending"
    assert len(r.json()["receipts"]) == 2


def test_viewer_sees_only_anonymous_counts(exercise):
    client = exercise
    _receipt(client, UNIT_A, "CLAIM-A-DIRECT", "support")
    # Per-household review and roster endpoints are forbidden to viewers.
    r = client.get(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews",
                   headers=client.hdr("viewer"))
    assert r.status_code == 403
    r = client.get(f"/canvasses/{CANVASS}/review-queue", headers=client.hdr("viewer"))
    assert r.status_code == 403
    r = client.get(f"/canvasses/{CANVASS}/units", headers=client.hdr("viewer"))
    assert r.status_code == 403


def test_review_required_before_freeze_and_statement_is_anonymous(exercise):
    client = exercise
    # Build enough historical cohorts for the estimator.
    for band, rows in (("lower", [(8, 4), (10, 4)]), ("middle", [(12, 7), (9, 6)]),
                       ("upper", [(8, 6), (14, 11)])):
        for index, (eligible, confirmed) in enumerate(rows, 1):
            r = client.post("/response-history", json={
                "code": f"HF-{band.upper()}-{index}", "floor_band": band,
                "eligible": eligible, "confirmed": confirmed},
                headers=client.hdr("admin"))
            assert r.status_code == 201, r.text

    for unit, sentiment in ((UNIT_A, "support"), (UNIT_B, "support"), (UNIT_C, "abstain")):
        _receipt(client, unit, f"CLAIM-{unit}-1", sentiment)

    # Quorum needs confirmed reviews; with all pending, freeze is impossible.
    job = client.post(f"/canvasses/{CANVASS}/estimates", headers=client.hdr("operator"))
    assert job.status_code == 202
    estimate_id = _drain_estimate(client, job.json()["job"]["id"])

    r = client.post(f"/canvasses/{CANVASS}/statement", json={
        "statement_ref": "STMT-001", "estimate_id": estimate_id},
        headers=client.hdr("admin"))
    assert r.status_code == 409

    for unit in (UNIT_A, UNIT_B, UNIT_C):
        r = client.post(f"/canvasses/{CANVASS}/units/{unit}/reviews", json={
            "request_ref": f"REV-{unit}-FINAL", "chosen_claim_ref": f"CLAIM-{unit}-1",
            "basis_note": "公示前最终复核，回执签字与资格一致。"},
            headers=client.hdr("reviewer1"))
        assert r.status_code == 201, r.text

    job = client.post(f"/canvasses/{CANVASS}/estimates", headers=client.hdr("operator"))
    estimate_id = _drain_estimate(client, job.json()["job"]["id"])
    r = client.post(f"/canvasses/{CANVASS}/statement", json={
        "statement_ref": "STMT-002", "estimate_id": estimate_id},
        headers=client.hdr("admin"))
    assert r.status_code == 201, r.text
    totals = r.json()["totals"]
    assert totals == {"eligible": 3, "confirmed": 3, "pending": 0,
                      "support": 2, "oppose": 0, "abstain": 1}

    # Viewer can read the frozen statement, which contains counts only.
    r = client.get(f"/canvasses/{CANVASS}/statement", headers=client.hdr("viewer"))
    assert r.status_code == 200
    assert set(r.json()["totals"].keys()) == {
        "eligible", "confirmed", "pending", "support", "oppose", "abstain"}

    # Frozen canvass rejects further receipts and reviews.
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/receipts",
                    json={"claim_ref": "CLAIM-LATE", "sentiment": "oppose",
                          "entry_kind": "direct", "signer_name": "户主"},
                    headers=client.hdr("operator"))
    assert r.status_code == 409
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews", json={
        "request_ref": "REV-LATE", "chosen_claim_ref": "CLAIM-A-1",
        "basis_note": "冻结后不应再受理。"}, headers=client.hdr("reviewer1"))
    assert r.status_code == 409


def _drain_estimate(client, job_id):
    """Run the queued estimate inline (no worker process in tests)."""
    from psycopg.types.json import Jsonb
    from core.db import transaction
    from domain.tasks import run
    with transaction() as conn:
        job = conn.execute("SELECT * FROM jobs WHERE id=%s", (job_id,)).fetchone()
        result = run(conn, job["kind"], job["payload"])
        conn.execute("UPDATE jobs SET status='succeeded',result=%s,completed_at=now() WHERE id=%s",
                     (Jsonb(result), job_id))
        return result["id"]


def test_proxy_receipt_requires_current_authorization(exercise):
    client = exercise
    _proxy(client, UNIT_A, "AUTH-A-OLD", "AGE-A1", "周阿姨")
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/proxy", json={
        "authorization_ref": "AUTH-A-OLD", "revoked": True}, headers=client.hdr("admin"))
    assert r.status_code == 201
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/receipts", json={
        "claim_ref": "CLAIM-STALE", "sentiment": "oppose", "entry_kind": "proxy",
        "signer_name": "周阿姨", "authorization_ref": "AUTH-A-OLD",
        "submitter_ref": "AGE-A1", "submitter_name": "周阿姨"},
        headers=client.hdr("operator"))
    assert r.status_code == 409


def test_reviewer_cannot_file_receipts(exercise):
    client = exercise
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/receipts", json={
        "claim_ref": "CLAIM-X", "sentiment": "support", "entry_kind": "direct",
        "signer_name": "户主"}, headers=client.hdr("reviewer1"))
    assert r.status_code == 403


def test_review_progress_and_ledger_append_only(exercise):
    client = exercise
    _receipt(client, UNIT_A, "CLAIM-A-1", "support")
    r = client.get(f"/canvasses/{CANVASS}/review-progress", headers=client.hdr("reviewer1"))
    assert r.status_code == 200
    assert r.json() == {"canvass_code": CANVASS, "eligible": 3, "confirmed": 0,
                        "pending": 3, "adjudications": 0}

    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews", json={
        "request_ref": "REV-A-100", "chosen_claim_ref": "CLAIM-A-1",
        "basis_note": "首次采信。"}, headers=client.hdr("reviewer1"))
    first_ledger = r.json()["ledger"]["id"]
    # A second, different request cannot overwrite the standing decision.
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews", json={
        "request_ref": "REV-A-101", "chosen_claim_ref": "CLAIM-A-1",
        "basis_note": "重复提交应被拒绝。"}, headers=client.hdr("reviewer2"))
    assert r.status_code == 409

    r = client.get(f"/canvasses/{CANVASS}/review-progress", headers=client.hdr("operator"))
    body = r.json()
    assert body["confirmed"] == 1 and body["pending"] == 2 and body["adjudications"] == 1
    # Viewer never reaches household-level review data.
    assert client.get(f"/canvasses/{CANVASS}/review-progress",
                      headers=client.hdr("viewer")).status_code == 403

    # New evidence (household head changes mind) reopens the slot; the old
    # ledger row stays on file and a new decision appends rather than mutates.
    _receipt(client, UNIT_A, "CLAIM-A-2", "abstain")
    r = client.post(f"/canvasses/{CANVASS}/units/{UNIT_A}/reviews", json={
        "request_ref": "REV-A-102", "chosen_claim_ref": "CLAIM-A-2",
        "basis_note": "户主改主意，新回执经复核采信。"}, headers=client.hdr("reviewer2"))
    assert r.status_code == 201
    assert r.json()["ledger"]["id"] != first_ledger
    from core.db import transaction
    with transaction() as conn:
        rows = conn.execute(
            "SELECT id,superseded FROM household_review_ledger WHERE canvass_code=%s AND unit_ref=%s ORDER BY id",
            (CANVASS, UNIT_A)).fetchall()
    assert [row["id"] for row in rows] == [first_ledger, r.json()["ledger"]["id"]]
    assert rows[0]["superseded"] is True and rows[1]["superseded"] is False
