from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["vision_provider"] == "mock"
    assert response.headers["X-Request-ID"]


def test_review_ui_placeholder() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "Révision de facture" in response.text
    assert "Extraction en cours" in response.text
    assert "Moteur : chargement" in response.text
    assert "/static/review.js" in response.text


def test_upload_placeholder_accepts_invoice_image() -> None:
    response = client.post(
        "/api/v1/invoices/upload",
        files={"file": ("invoice.png", b"fake-image-data", "image/png")},
    )

    assert response.status_code == 202
    assert response.json()["filename"] == "invoice.png"
    assert response.json()["status"] == "accepted"


def test_upload_placeholder_rejects_unknown_type() -> None:
    response = client.post(
        "/api/v1/invoices/upload",
        files={"file": ("invoice.txt", b"not-an-invoice", "text/plain")},
    )

    assert response.status_code == 415


def test_mock_extraction_endpoint_preserves_export_gate() -> None:
    response = client.post(
        "/api/v1/invoices/extract/mock",
        files={"file": ("invoice.png", b"fake-image-data", "image/png")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["invoice"]["number"] == "MOCK-001"
    assert payload["line_items"][0]["status"] == "needs_review"
    assert payload["validation"]["is_valid"] is False
    assert payload["validation"]["erp_export_allowed"] is False
    assert payload["metadata"]["source_file"] == "invoice.png"


def test_validation_endpoint_never_assumes_human_approval() -> None:
    document = {
        "supplier": {"name": "Supplier"},
        "invoice": {"number": "INV-1", "date": "2026-08-03", "currency": "EUR"},
        "amounts": {"subtotal_ht": 100, "vat_amount": 20, "total_ttc": 120, "tax_rate": 20},
        "line_items": [{"description": "Service", "quantity": 1, "unit_price": 100, "total_ht": 100}],
    }

    response = client.post("/api/v1/invoices/validate", json=document)

    assert response.status_code == 200
    assert response.json()["validation"]["is_valid"] is True
    assert response.json()["validation"]["erp_export_allowed"] is False
