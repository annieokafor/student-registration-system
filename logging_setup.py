import logging

from config import settings

_HANDLER_NAME = "app-stream"


def configure_logging() -> None:
    """Give the app's loggers ("app.access", "app.email") a handler and level. Safe to call more than once."""
    logger = logging.getLogger("app")
    logger.setLevel(settings.log_level)
    if not any(handler.get_name() == _HANDLER_NAME for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler.set_name(_HANDLER_NAME)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        logger.addHandler(handler)


def silence_uvicorn_access_log() -> None:
    """uvicorn's access log prints the full URL, query string included, which would put email-verification
    tokens in the log. The app's own middleware logs requests without query strings instead."""
    logging.getLogger("uvicorn.access").disabled = True
