import logging

import structlog


def redact_sensitive_fields(
    logger: object, method_name: str, event_dict: dict[str, object]
) -> dict[str, object]:
    sensitive_fields = {"password", "token", "api_key", "authorization", "secret"}
    for key in event_dict:
        if key.lower() in sensitive_fields:
            event_dict[key] = "***"
    return event_dict


def configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact_sensitive_fields,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    logging.getLogger("app").setLevel(logging.INFO)
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        root_logger.addHandler(logging.StreamHandler())