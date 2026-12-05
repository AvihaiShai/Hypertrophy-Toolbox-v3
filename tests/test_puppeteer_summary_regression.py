from unittest.mock import Mock

import pytest

from e2e import puppeteer_mcp_summary_regression as runner


@pytest.mark.parametrize(
    ("routine", "effective_sets", "expected_pass"),
    [
        pytest.param("Seed Routine", 10.2, True, id="seeded-count"),
        pytest.param("Other Routine", 10.2, False, id="missing-seed"),
        pytest.param("Seed Routine", 40.8, False, id="inflated-count"),
    ],
)
def test_session_log_check_reads_summary_response(routine, effective_sets, expected_pass):
    client = Mock(spec=runner.PuppeteerMcpClient)
    row = {"routine": routine, "muscle_group": "Chest", "effective_sets": effective_sets}
    client.evaluate_json.return_value = {
        "ok": True,
        "status": "success",
        "data": {"session_summary": [row]},
    }

    result = runner.test_session_not_inflated_by_logs(client)

    assert result.passed is expected_pass, result.details
