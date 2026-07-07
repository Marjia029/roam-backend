"""Central DRF exception handler: log every API error once, keep DRF's
default response shape ({"detail": ...})."""

import logging

from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger("roam")


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    view = context.get("view").__class__.__name__

    if response is None:
        # Not a DRF-handled exception — Django will turn it into a 500.
        logger.exception("Unhandled exception in %s", view)
        return None

    if response.status_code >= 500:
        logger.exception("Server error in %s", view)
    else:
        logger.warning(
            "API error in %s: %s (HTTP %s)", view, exc, response.status_code
        )
    return response
