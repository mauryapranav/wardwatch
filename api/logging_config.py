"""Operational logging without HTTP-client URLs containing credentials/GPS."""

import logging


def configure_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    # Test runners and application servers may already own a root handler.
    logging.getLogger().setLevel(logging.INFO)
    # httpx INFO includes full query URLs; httpcore DEBUG may include headers.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
