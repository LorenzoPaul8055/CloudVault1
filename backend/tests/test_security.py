
from fastapi.testclient import TestClient

from app.main import app


# ==========================================
# TEST 1 - SECURITY RESPONSE HEADERS
# ==========================================

def test_security_response_headers():

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200

    assert (
        response.headers["x-content-type-options"]
        == "nosniff"
    )

    assert (
        response.headers["x-frame-options"]
        == "DENY"
    )

    assert (
        response.headers["referrer-policy"]
        == "no-referrer"
    )

    assert (
        "permissions-policy"
        in response.headers
    )


# ==========================================
# TEST 2 - PRIVATE ROUTES ARE NOT CACHED
# ==========================================

def test_private_routes_disable_caching():

    with TestClient(app) as client:
        response = client.get(
            "/files/my-files"
        )

    assert response.status_code in (401, 403)

    assert (
        response.headers["cache-control"]
        == "no-store"
    )


# ==========================================
# TEST 3 - ALLOW LOCAL FRONTEND CORS
# ==========================================

def test_cors_allows_local_frontend():

    with TestClient(app) as client:

        response = client.options(
            "/files/my-files",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 200

    assert (
        response.headers[
            "access-control-allow-origin"
        ]
        == "http://localhost:5173"
    )


# ==========================================
# TEST 4 - REJECT UNKNOWN CORS ORIGIN
# ==========================================

def test_cors_rejects_unknown_origin():

    with TestClient(app) as client:

        response = client.options(
            "/files/my-files",
            headers={
                "Origin": "https://unknown.example",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert (
        "access-control-allow-origin"
        not in response.headers
    )
