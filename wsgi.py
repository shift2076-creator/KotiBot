from server_core.app_logging import configure_app_logging


# Route logging to the SSD log folder (when KOTIBOT_LOG_DIR is set) before
# anything can log, so no log line lands on the system card.
configure_app_logging()

from server_core.preflight import validate_requirements


# Validate the environment before kotibot_server.py initializes any subsystem.
try:
    validate_requirements()

    from kotibot_server import app
except Exception:
    import logging

    # Docker's own log is disabled, so a failed start must be recorded here.
    logging.getLogger("kotibot").critical("KotiBot failed to start", exc_info=True)
    raise


application = app
