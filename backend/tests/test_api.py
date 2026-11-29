
from fastapi.testclient import TestClient

from app.main import app


# ---------------------------------
# TEST 1: HOME ENDPOINT
# ---------------------------------

def test_home_endpoint():
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200

    assert response.json()["message"] == (
        "CloudVault API Running"
    )


# ---------------------------------
# TEST 2: API HEALTH
# ---------------------------------

def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "OK"
    assert data["service"] == "cloudvault-api"


# ---------------------------------
# TEST 3: HTTP SECURITY HEADERS
# ---------------------------------

def test_security_headers():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200

    assert response.headers[
        "x-content-type-options"
    ] == "nosniff"

    assert response.headers[
        "x-frame-options"
    ] == "DENY"

    assert response.headers[
        "referrer-policy"
    ] == "no-referrer"


# ---------------------------------
# TEST 4: REGISTERED API ROUTES
# ---------------------------------

def test_cloudvault_routes_exist():
    with TestClient(app) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    required_paths = [
        "/files/upload",
        "/files/my-files",
        "/dashboard/stats",
        "/health/ready",
    ]

    for path in required_paths:
        assert path in paths


# ---------------------------------
# TEST 5: FILES REQUIRE LOGIN
# ---------------------------------

def test_file_list_requires_auth():
    with TestClient(app) as client:
        response = client.get(
            "/files/my-files"
        )

    assert response.status_code in (401, 403)


# ---------------------------------
# TEST 6: DASHBOARD REQUIRES LOGIN
# ---------------------------------

def test_dashboard_requires_auth():
    with TestClient(app) as client:
        response = client.get(
            "/dashboard/stats"
        )

    assert response.status_code in (401, 403)
