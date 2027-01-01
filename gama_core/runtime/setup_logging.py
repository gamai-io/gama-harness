"""Extracted from gama_harness (_setup_logging) into gama_core.runtime.setup_logging; live harness context resolved at call time."""


def _setup_logging(harness):
    _h = harness
    LOG_PATH = _h.LOG_PATH
    RotatingFileHandler = _h.RotatingFileHandler
    logging = _h.logging
    logger = logging.getLogger("gama_harness")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        try:
            h = RotatingFileHandler(LOG_PATH, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
            h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            logger.addHandler(h)
        except Exception:
            pass
    return logger

