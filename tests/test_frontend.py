import pytest
from fastapi.testclient import TestClient

from backend.app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_homepage_is_served(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Discover Something New" in response.text


def test_categories_api_returns_categories(client):
    response = client.get("/api/categories")

    assert response.status_code == 200

    categories = response.json()

    assert isinstance(categories, list)
    assert len(categories) == 12

    slugs = {category["slug"] for category in categories}

    assert "history" in slugs
    assert "science" in slugs
    assert "wildcard" in slugs


def test_category_response_has_required_fields(client):
    response = client.get("/api/categories")

    category = response.json()[0]

    assert "id" in category
    assert "name" in category
    assert "slug" in category
    assert "description" in category


@pytest.mark.parametrize(
    "asset_path",
    [
        "/static/css/style.css",
        "/static/js/app.js",
    ],
)
def test_frontend_assets_are_served(client, asset_path):
    response = client.get(asset_path)

    assert response.status_code == 200
    assert len(response.text) > 0


def test_health_endpoint_still_works(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}