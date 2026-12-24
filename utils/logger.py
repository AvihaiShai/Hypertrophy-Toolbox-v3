"""
Structured logging configuration with request ID support.
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from utils.db_isolation import allows_log_folder
from utils.runtime_paths import ensure_directory, logs_dir


class RequestIdFilter(logging.Filter):
    """Filter to add request ID to log records."""
    
    def filter(self, record):
        from flask import g, has_request_context
        
        # Add request ID to log record if available
        if has_request_context():
            record.request_id = getattr(g, 'request_id', 'N/A')
        else:
            record.request_id = 'N/A'
        
        return True


def setup_logging():
    """
    Configure structured logging with file and console handlers.
    Includes request ID in log messages for correlation.
    """
    # Create logger
    logger = logging.getLogger('hypertrophy_toolbox')
    logger.setLevel(logging.DEBUG)
    
    # Prevent duplicate handlers
    if logger.handlers:
        return logger
    
    # Add request ID filter
    request_id_filter = RequestIdFilter()
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.addFilter(request_id_filter)
    console_handler.setFormatter(logging.Formatter(
        '[%(levelname)s] [%(request_id)s] %(message)s'
    ))
    
    # Add handlers
    start_file_log(logger)
    logger.addHandler(console_handler)
    
    return logger


def start_file_log(logger: logging.Logger | None = None) -> bool:
    """Attach the rotating file log once, and report whether one is attached.

    An isolated process gets one only inside its own active run. Until then it
    logs to the console alone, because importing almost any module calls
    ``get_logger()`` long before the runtime is checked, and opening the
    personal log can already rotate its oldest history away.
    """
    logger = logger if logger is not None else get_logger()
    if any(isinstance(handler, logging.FileHandler) for handler in logger.handlers):
        return True
    # Resolved here rather than at import so a relocated runtime root and the
    # frozen per-user path both take effect. A frozen install must never need
    # write access to its own installation directory just to log.
    folder = logs_dir()
    if not allows_log_folder(folder):
        return False
    log_directory = ensure_directory(folder)

    # File handler with rotation (10MB max, keep 5 backups)
    log_file = os.path.join(log_directory, 'app.log')
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.addFilter(RequestIdFilter())
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s [%(levelname)s] [%(request_id)s] %(name)s: %(message)s [%(filename)s:%(lineno)d]'
    ))
    logger.addHandler(file_handler)
    return True


# Global logger instance
_logger = None


def get_logger():
    """Get the global logger instance."""
    global _logger
    if _logger is None:
        _logger = setup_logging()
    return _logger

