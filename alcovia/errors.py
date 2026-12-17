"""The one exception type every tool raises to refuse a call."""

CODES = {"forbidden", "not_found", "invalid_request", "needs_clarification"}


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        assert code in CODES, code
        super().__init__(message)
        self.code = code
        self.message = message

    def to_response(self) -> dict:
        return {"ok": False, "error": {"code": self.code, "message": self.message}}


def forbidden(msg):
    return ToolError("forbidden", msg)


def not_found(msg):
    return ToolError("not_found", msg)


def invalid(msg):
    return ToolError("invalid_request", msg)


def clarify(msg):
    return ToolError("needs_clarification", msg)
