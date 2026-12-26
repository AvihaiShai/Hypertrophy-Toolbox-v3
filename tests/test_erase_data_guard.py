"""Regression tests for the ``/erase-data`` confirmation guard.

F5 of the retired app.py review plan
(https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/APP_PY_REVIEW_PLAN.md).
The guard lives in ``app.py``'s real
route: it requires ``confirm == "ERASE_ALL_DATA"`` and snapshots before wiping.

These drive the module-level app on a seeded scratch database. Only the
rejection paths are covered, deliberately: the guard returns before
``prepare_erase()`` and before ``erase_user_data()``, so nothing
here can erase anything.
"""
import pytest

# ``real_app_client`` comes from tests/conftest.py. It is used rather than the
# ``app`` fixture because the last test needs a seeded catalog to prove nothing
# changed. The ``app`` fixture's schema is empty.


def test_app_py_registers_the_fallback_handlers(real_app_client):
    """`app.py`'s own layering, which nothing else asserts.

    `test_priority7_error_handling.py` builds its own Flask app and calls the
    shared registration itself, so it proves the *functions* work — not that
    `app.py` calls them. Deleting `register_fallback_handlers(app)` from `app.py`
    left all 28 of those tests green. These three run against the real object.
    """
    # F1: the negotiator gives unclaimed HTTP errors their real status.
    method_not_allowed = real_app_client.get(
        '/export_to_workout_log', headers={'Accept': 'application/json'}
    )
    assert method_not_allowed.status_code == 405
    assert 'POST' in method_not_allowed.headers.get('Allow', '')

    # F7: the 404 handler, in its XHR shape.
    not_found = real_app_client.get(
        '/__no_such_route__', headers={'Accept': 'application/json'}
    )
    assert not_found.status_code == 404
    assert not_found.get_json()['error']['code'] == 'NOT_FOUND'

    # The favicon short-circuit, which is asserted nowhere else.
    assert real_app_client.get('/favicon.ico').status_code == 204


def _assert_rejected(response):
    assert response.status_code == 400
    body = response.get_json()
    assert body['ok'] is False
    assert body['error']['code'] == 'VALIDATION_ERROR'


def test_erase_data_rejects_request_with_no_body(real_app_client):
    """The exact shape six tests used to send against the old conftest twin."""
    _assert_rejected(real_app_client.post('/erase-data'))


@pytest.mark.parametrize('payload', [
    {},
    {'confirm': ''},
    {'confirm': None},
    {'confirm': 'erase_all_data'},
    {'confirm': 'ERASE_ALL_DATA '},
    {'confirmed': 'ERASE_ALL_DATA'},
])
def test_erase_data_rejects_wrong_confirm_token(real_app_client, payload):
    """Comparison is exact: case, whitespace and key name all matter."""
    _assert_rejected(real_app_client.post('/erase-data', json=payload))


@pytest.mark.parametrize('payload', [['test'], ['ERASE_ALL_DATA'], 'ERASE_ALL_DATA', 1, True])
def test_erase_data_rejects_json_that_is_not_an_object(real_app_client, payload):
    """These have no ``get``, so the route used to answer 500 and not a rejection."""
    _assert_rejected(real_app_client.post('/erase-data', json=payload))


def test_erase_data_rejects_non_json_body(real_app_client):
    """A body that is not JSON must degrade to a rejection, not a 500."""
    _assert_rejected(real_app_client.post(
        '/erase-data', data='confirm=ERASE_ALL_DATA',
        content_type='application/x-www-form-urlencoded',
    ))


def test_rejected_erase_leaves_the_catalog_intact(real_app_client):
    """Even a successful Erase keeps the catalog. Check an erasable row too."""
    from utils.database import DatabaseHandler
    from utils.schema_snapshot import schema_fingerprint

    profile = "SELECT age FROM user_profile WHERE id = 1"
    with DatabaseHandler(migration=True) as db:
        assert db.fetch_one("SELECT 1 FROM exercises LIMIT 1")
        db.execute_query("INSERT INTO user_profile (id, age) VALUES (1, 37)")
        assert db.fetch_one(profile) == {"age": 37}
        before = schema_fingerprint(db.connection)

    _assert_rejected(real_app_client.post('/erase-data', json={'confirm': 'nope'}))

    with DatabaseHandler(migration=True) as db:
        assert db.fetch_one(profile) == {"age": 37}
        assert schema_fingerprint(db.connection) == before
