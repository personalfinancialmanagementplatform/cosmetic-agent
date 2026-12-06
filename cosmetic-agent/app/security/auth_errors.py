"""Stable browser-facing authentication service errors; no credential details."""
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from app.services.agent_harness import trace_failure


class AuthServiceUnavailable(HTTPException):
    def __init__(self, error, *, request=None, code="auth_unavailable"):
        ids = trace_failure(error, operation="authentication")
        self.body = {"detail": "登入服務暫時無法使用，請稍後再試。", "error_code": code,
                     "retryable": True, **ids}
        super().__init__(503, self.body["detail"], headers={"Cache-Control": "no-store",
            "Retry-After": "5", "X-Error-Code": code, "X-Trace-ID": ids["trace_id"]})


async def auth_unavailable_handler(request, error):
    return JSONResponse(error.body, status_code=503, headers=error.headers)


def auth_http(function):
    """Preserve intentional 4xx responses, normalize unexpected service failures."""
    from functools import wraps
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except AuthServiceUnavailable:
            raise
        except HTTPException as error:
            if error.status_code < 500:
                raise
            raise AuthServiceUnavailable(error) from None
        except Exception as error:
            raise AuthServiceUnavailable(error) from None
    return wrapped
