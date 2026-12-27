"""End-to-end tests: they talk to the stack that `make up` started."""
import os

import httpx
import pytest

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000")
INFERENCE_BASE_URL = os.environ.get("INFERENCE_BASE_URL", "http://localhost:8002")

ADMIN_USERNAME = os.environ.get("TEST_ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin")


@pytest.fixture
async def auth_headers() -> dict:
    """Log in as admin and return the Authorization header."""
    async with httpx.AsyncClient(base_url=API_BASE_URL, timeout=30.0) as client:
        response = await client.post(
            "/api/v1/auth/login",
            json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        )
    assert response.status_code == 200, f"Admin login failed: {response.status_code} {response.text}"
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
