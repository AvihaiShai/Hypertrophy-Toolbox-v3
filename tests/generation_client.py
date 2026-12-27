"""A new direct API client starts by reading Home, exactly once."""

import re

from flask import Flask
from flask.testing import FlaskClient


def pinned_client(app: Flask) -> FlaskClient:
    """Use app.test_client() directly for malformed or absent header tests."""
    client = app.test_client()
    response = client.get("/")
    assert response.status_code == 200
    generation = response.headers["X-HT-Generation"]
    assert re.fullmatch("[0-9a-f]{32}", generation)
    client.environ_base["HTTP_X_HT_GENERATION"] = generation
    return client
