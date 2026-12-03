import json
import logging
from datetime import UTC, datetime

from mcp.client import session as mcp_session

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

    # SDK tracebacks can include untrusted stdio frames or notification payloads.
    # The application records its own sanitized tool outcomes.
    logging.getLogger("mcp.client.stdio").disabled = True
    logging.getLogger("mcp.shared.jsonrpc_dispatcher").disabled = True
    logging.getLogger("client").addFilter(_without_mcp_record)

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)

    return logger


def _without_mcp_record(record: logging.LogRecord) -> bool:
    return record.pathname != mcp_session.__file__
