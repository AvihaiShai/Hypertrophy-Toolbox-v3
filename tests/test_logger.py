"""
Tests for utils/logger.py - Logging configuration.
"""

import logging
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch, MagicMock

import pytest


@pytest.mark.parametrize("workers", [1, 2], ids=["serial", "xdist"])
def test_pytest_logs_while_runtime_log_is_held_open(tmp_path, workers):
    runtime = tmp_path / "runtime"
    shared = runtime / "logs" / "app.log"
    shared.parent.mkdir(parents=True)
    probe = tmp_path / "test_probe.py"
    probe.write_text("""
from logging.handlers import RotatingFileHandler
from pathlib import Path
from utils.logger import get_logger

def test_log(capsys, worker_id):
    logger = get_logger()
    logger.debug("private log probe")
    stderr = capsys.readouterr().err
    assert stderr == "", stderr
    handler, = (h for h in logger.handlers if isinstance(h, RotatingFileHandler))
    assert (handler.maxBytes, handler.backupCount) == (10 * 1024 * 1024, 5)
    log = Path(handler.baseFilename)
    assert b"private log probe" in log.read_bytes()
    Path(__file__).with_name(f"{worker_id}.txt").write_text(str(log), encoding="utf-8")
""", encoding="utf-8")

    # Run the same single probe on both workers, regardless of scheduling.
    args = [] if workers == 1 else ["-n", "2", "--dist", "each"]
    with shared.open("wb") as held:
        held.truncate(10 * 1024 * 1024)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "tests.conftest", "-p", "no:cacheprovider", "-q", *args, str(probe)],
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "HT_RUNTIME_DIR": str(runtime), "PYTEST_ADDOPTS": ""},
            capture_output=True, text=True, timeout=60,
        )

    assert result.returncode == 0, result.stdout + result.stderr
    paths = {Path(p.read_text(encoding="utf-8")) for p in tmp_path.glob("*.txt")}
    assert len(paths) == workers
    assert shared.resolve() not in paths
    assert shared.stat().st_size == 10 * 1024 * 1024
    assert not shared.with_suffix(".log.1").exists()


class TestRequestIdFilter:
    """Tests for RequestIdFilter class."""

    def test_filter_adds_request_id_from_request_context(self):
        """Should add request_id from Flask g object."""
        from utils.logger import RequestIdFilter
        
        filter_obj = RequestIdFilter()
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="test message", args=(), exc_info=None
        )
        
        # Mock Flask's has_request_context and g at the flask module level
        with patch('flask.has_request_context', return_value=True):
            mock_g = MagicMock()
            mock_g.request_id = "test-request-123"
            with patch('flask.g', mock_g):
                result = filter_obj.filter(record)
        
        assert result is True
        assert record.request_id == "test-request-123"  # type: ignore[attr-defined]

    def test_filter_adds_na_without_request_context(self):
        """Should add 'N/A' when not in request context."""
        from utils.logger import RequestIdFilter
        
        filter_obj = RequestIdFilter()
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="test message", args=(), exc_info=None
        )
        
        with patch('flask.has_request_context', return_value=False):
            result = filter_obj.filter(record)
        
        assert result is True
        assert record.request_id == "N/A"  # type: ignore[attr-defined]

    def test_filter_returns_true(self):
        """Filter should always return True (don't suppress records)."""
        from utils.logger import RequestIdFilter
        
        filter_obj = RequestIdFilter()
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="test message", args=(), exc_info=None
        )
        
        with patch('flask.has_request_context', return_value=False):
            result = filter_obj.filter(record)
        
        assert result is True


class TestSetupLogging:
    """Tests for setup_logging function."""

    @patch('utils.logger.RotatingFileHandler')
    def test_creates_the_resolved_logs_directory(
        self, mock_handler, tmp_path, monkeypatch
    ):
        """Should create the logs directory the resolver points at.

        Asserted through the filesystem rather than through a mocked
        os.makedirs: the point is that a relocated runtime root gets its logs
        directory, not which call creates it.
        """
        mock_handler.return_value = MagicMock()
        import utils.logger
        from utils.runtime_paths import RUNTIME_ROOT_ENV

        runtime_root = tmp_path / "runtime"
        monkeypatch.setenv(RUNTIME_ROOT_ENV, str(runtime_root))
        utils.logger._logger = None
        original_handlers = logging.getLogger('hypertrophy_toolbox').handlers
        logging.getLogger('hypertrophy_toolbox').handlers = []
        try:
            utils.logger.setup_logging()
        finally:
            logging.getLogger('hypertrophy_toolbox').handlers = original_handlers
            utils.logger._logger = None

        assert (runtime_root.resolve() / "logs").is_dir()

    @patch('utils.logger.RotatingFileHandler')
    @patch('utils.logger.os.makedirs')
    def test_returns_logger(self, mock_makedirs, mock_handler):
        """Should return a logger instance."""
        mock_handler.return_value = MagicMock()
        
        import utils.logger
        utils.logger._logger = None
        
        logger = utils.logger.setup_logging()
        
        assert isinstance(logger, logging.Logger)

    @patch('utils.logger.RotatingFileHandler')
    @patch('utils.logger.os.makedirs')
    def test_logger_name(self, mock_makedirs, mock_handler):
        """Logger should have correct name."""
        mock_handler.return_value = MagicMock()
        
        import utils.logger
        utils.logger._logger = None
        
        logger = utils.logger.setup_logging()
        
        assert logger.name == 'hypertrophy_toolbox'

    @patch('utils.logger.RotatingFileHandler')
    @patch('utils.logger.os.makedirs')
    def test_logger_level_is_debug(self, mock_makedirs, mock_handler):
        """Logger should be set to DEBUG level."""
        mock_handler.return_value = MagicMock()
        
        import utils.logger
        utils.logger._logger = None
        
        logger = utils.logger.setup_logging()
        
        assert logger.level == logging.DEBUG

    def test_prevents_duplicate_handlers(self):
        """Should not add duplicate handlers on multiple calls."""
        import utils.logger
        
        # Clear and setup
        utils.logger._logger = None
        
        with patch('utils.logger.RotatingFileHandler') as mock_handler:
            mock_handler.return_value = MagicMock()
            with patch('utils.logger.os.makedirs'):
                logger1 = utils.logger.setup_logging()
                handler_count_1 = len(logger1.handlers)
                
                # Call again
                logger2 = utils.logger.setup_logging()
                handler_count_2 = len(logger2.handlers)
        
        # Should not have added more handlers
        assert handler_count_2 == handler_count_1


class TestGetLogger:
    """Tests for get_logger function."""

    def test_returns_logger(self):
        """Should return a logger instance."""
        from utils.logger import get_logger
        
        with patch('utils.logger.setup_logging') as mock_setup:
            mock_logger = MagicMock()
            mock_setup.return_value = mock_logger
            
            import utils.logger
            utils.logger._logger = None
            
            logger = get_logger()
        
        assert logger is not None

    def test_caches_logger(self):
        """Should cache and return same logger instance."""
        import utils.logger
        utils.logger._logger = None
        
        with patch('utils.logger.setup_logging') as mock_setup:
            mock_logger = MagicMock()
            mock_setup.return_value = mock_logger
            
            logger1 = utils.logger.get_logger()
            logger2 = utils.logger.get_logger()
        
        # Should only call setup once
        assert mock_setup.call_count == 1
        assert logger1 is logger2

    def test_calls_setup_logging_if_no_logger(self):
        """Should call setup_logging if no cached logger."""
        import utils.logger
        utils.logger._logger = None
        
        with patch('utils.logger.setup_logging') as mock_setup:
            mock_setup.return_value = MagicMock()
            utils.logger.get_logger()
        
        mock_setup.assert_called_once()


class TestLoggingFormat:
    """Tests for logging format configuration."""

    def test_file_handler_log_file_path(self):
        """File handler should write to logs directory."""
        import utils.logger
        
        # Clear existing logger
        utils.logger._logger = None
        logger = utils.logger.setup_logging()
        
        # Check that a file handler was added (or handlers exist)
        assert len(logger.handlers) >= 1

    def test_logger_has_debug_level(self):
        """Logger should have DEBUG level set."""
        import utils.logger
        utils.logger._logger = None
        
        logger = utils.logger.setup_logging()
        
        assert logger.level == logging.DEBUG


class TestFlaskIntegration:
    """Tests for Flask app integration."""

    def test_setup_logging_takes_no_app_argument(self):
        """Logging setup accepts no Flask application (Q-WS3-2H)."""
        import utils.logger

        with pytest.raises(TypeError):
            utils.logger.setup_logging(app=object())  # pyright: ignore[reportCallIssue]
