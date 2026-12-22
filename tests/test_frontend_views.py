from fastapi.testclient import TestClient

from backend.app.main import app


def test_index_contains_every_view_and_control_the_script_uses():
    with TestClient(app) as client:
        html = client.get("/").text

    for view in ("home", "discover", "explore", "saved", "history", "settings"):
        assert f'data-page="{view}"' in html
        assert f'data-view="{view}"' in html

    for element_id in (
        "daily-slot", "generate-discovery", "discovery-result",
        "category-picker", "categories-grid", "category-search",
        "saved-grid", "history-grid", "history-filter", "settings-form",
        "settings-daily-time", "settings-timezone", "stat-discovered",
        "recent-rail", "toast", "ai-fieldset", "privacy-fieldset", "delete-data",
    ):
        assert f'id="{element_id}"' in html, element_id


def test_page_has_no_inline_scripts_or_handlers():
    with TestClient(app) as client:
        html = client.get("/").text

    assert "<script>" not in html
    assert " onclick=" not in html
    assert 'src="/static/js/app.js"' in html


def test_static_assets_are_served():
    with TestClient(app) as client:
        assert client.get("/static/css/style.css").status_code == 200
        assert client.get("/static/js/app.js").status_code == 200


def test_security_headers_restrict_scripts_and_images():
    with TestClient(app) as client:
        response = client.get("/api/categories")

    policy = response.headers["content-security-policy"]

    assert "script-src 'self'" in policy
    assert "object-src 'none'" in policy
    assert "https://upload.wikimedia.org" in policy
    assert response.headers["x-content-type-options"] == "nosniff"
