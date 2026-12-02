import json
import logging
from datetime import UTC, datetime

from nexusrag.config.settings import SERVICE_NAME


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname,
                "service": SERVICE_NAME,
                "event": record.getMessage(),
                **getattr(record, "request_fields", {}),
            }
        )


def configure_logging(level: str) -> logging.Logger:
    logger = logging.getLogger("nexusrag")
    logger.setLevel(level)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)

    return logger
