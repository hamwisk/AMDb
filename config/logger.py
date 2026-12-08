import logging
from logging.handlers import RotatingFileHandler


logger = logging.getLogger("amdb")
log_info = logger.info
log_warning = logger.warning
log_error = logger.error


def setup_logging(log_file_path):
    logger.setLevel(logging.INFO)
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()

    try:
        handler = RotatingFileHandler(
            log_file_path, maxBytes=256 * 1024, backupCount=1, encoding="utf-8"
        )
    except OSError:
        handler = logging.StreamHandler()
        logger.addHandler(handler)
        logger.exception("Could not open the AMDb log file")
    else:
        logger.addHandler(handler)

    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s]: %(message)s"))
    logger.propagate = False
