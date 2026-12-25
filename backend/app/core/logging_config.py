"""Plain logging so a student can read the server window."""

import logging


def setup_logging() -> None:
    # basicConfig does nothing if logging was already configured, which is fine.
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
