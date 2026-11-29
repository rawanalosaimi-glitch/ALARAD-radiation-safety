"""
Phase 4 §9 — structured logging and a global unhandled-exception handler.

No new dependency: Python's own logging module, formatted as single-line
structured text (timestamp | level | logger | message) rather than plain
prose. Every cloud host surveyed for Phase 4 (Render, Railway, Google
Cloud Run, Fly.io) captures stdout/stderr as its log stream by default —
this project does not need a separate log-shipping agent, only logs that
are actually structured and informative once captured.
"""
import logging
import sys


_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def configure_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(_FORMAT))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)


def install_unhandled_exception_logging(app):
    """Logs the full exception server-side (so it reaches the host's log
    viewer / any error-monitoring add-on) while still returning a generic
    500 to the client — never leaking a stack trace or internal detail to
    an API caller, device or dashboard alike."""
    from fastapi import Request
    from fastapi.responses import JSONResponse

    logger = logging.getLogger("alarad.unhandled")

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})
