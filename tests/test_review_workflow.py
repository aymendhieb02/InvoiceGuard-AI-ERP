from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.main import app
from app.repositories.reviews import ReviewRepository


@pytest.fixture
def review_client(tmp_path: Path) -> TestClient:
    routes._review_repository = ReviewRepository(tmp_path / "review-data")
    try:
        yield TestClient(app)
    finally:
        routes._review_repository = None


def _create_review(client: TestClient) -> dict:
    response = client.post(
        "/api/v1/reviews",
        files={"file": ("invoice.png", b"image-bytes", "image/png")},
    )
    assert response.status_code == 201
    return response.json()


def test_review_source_is_persisted(review_client: TestClient) -> None:
    review = _create_review(review_client)

    response = review_client.get(f"/api/v1/reviews/{review['id']}/source")

    assert response.status_code == 200
    assert response.content == b"image-bytes"
    assert response.headers["content-type"] == "image/png"


def test_corrections_validate_approve_and_export(review_client: TestClient) -> None:
    review = _create_review(review_client)
    document = review["document"]
    document["invoice"]["date"] = "2026-08-03"
    document["line_items"][0]["additional_fields"]["pack_size"] = "12x1L"

    saved = review_client.put(
        f"/api/v1/reviews/{review['id']}",
        json={"expected_revision": review["revision"], "document": document},
    )
    assert saved.status_code == 200
    assert saved.json()["document"]["validation"]["is_valid"] is True
    assert saved.json()["approved"] is False

    before_approval = review_client.get(
        f"/api/v1/reviews/{review['id']}/export"
    )
    assert before_approval.status_code == 409

    approved = review_client.post(f"/api/v1/reviews/{review['id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["approved"] is True
    assert approved.json()["document"]["validation"]["erp_export_allowed"] is True

    exported = review_client.get(f"/api/v1/reviews/{review['id']}/export")
    assert exported.status_code == 200
    assert "attachment" in exported.headers["content-disposition"]
    assert exported.json()["line_items"][0]["additional_fields"]["pack_size"] == "12x1L"


def test_edit_after_approval_invalidates_export(review_client: TestClient) -> None:
    review = _create_review(review_client)
    document = review["document"]
    document["invoice"]["date"] = "2026-08-03"
    saved = review_client.put(
        f"/api/v1/reviews/{review['id']}",
        json={"expected_revision": review["revision"], "document": document},
    ).json()
    approved = review_client.post(f"/api/v1/reviews/{review['id']}/approve")
    assert approved.status_code == 200

    document = approved.json()["document"]
    document["supplier"]["name"] = "Corrected supplier"
    saved = review_client.put(
        f"/api/v1/reviews/{review['id']}",
        json={
            "expected_revision": approved.json()["revision"],
            "document": document,
        },
    )

    assert saved.json()["approved"] is False
    assert saved.json()["document"]["validation"]["erp_export_allowed"] is False
    assert review_client.get(f"/api/v1/reviews/{review['id']}/export").status_code == 409


def test_invalid_review_cannot_be_approved(review_client: TestClient) -> None:
    review = _create_review(review_client)

    response = review_client.post(f"/api/v1/reviews/{review['id']}/approve")

    assert response.status_code == 409
    assert "invoice.date" in str(response.json()["detail"]["errors"])


def test_stale_revision_cannot_overwrite_newer_corrections(
    review_client: TestClient,
) -> None:
    review = _create_review(review_client)
    document = review["document"]
    document["supplier"]["name"] = "First editor"
    first = review_client.put(
        f"/api/v1/reviews/{review['id']}",
        json={"expected_revision": review["revision"], "document": document},
    )
    assert first.status_code == 200

    document["supplier"]["name"] = "Stale editor"
    stale = review_client.put(
        f"/api/v1/reviews/{review['id']}",
        json={"expected_revision": review["revision"], "document": document},
    )

    assert stale.status_code == 409
    current = review_client.get(f"/api/v1/reviews/{review['id']}").json()
    assert current["document"]["supplier"]["name"] == "First editor"
