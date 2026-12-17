"""Transport-free entry point: one function per endpoint. server.py only
handles HTTP; tests can call these directly."""

import threading

from .access import authenticate
from .errors import ToolError, invalid, not_found
from .schemas import TOOLS
from .store import Store
from .tools import HANDLERS


class Service:
    def __init__(self):
        self.store = Store()
        self.lock = threading.Lock()  # one call at a time: actions are read-check-write

    def list_tools(self):
        return {"tools": TOOLS}

    def reset(self):
        with self.lock:
            self.store.reset(clear_log=True)
        return {"ok": True, "data": {"reset": True}}

    def call(self, tool, body):
        try:
            handler = HANDLERS.get(tool)
            if handler is None:
                raise not_found(f"No tool named {tool!r}. See GET /tools.")
            if not isinstance(body, dict):
                raise invalid("Request body must be a JSON object.")
            args = body.get("args", {})
            if args is None:
                args = {}
            if not isinstance(args, dict):
                raise invalid("args must be a JSON object.")
            with self.lock:
                caller = authenticate(self.store, body.get("caller_id"), body.get("role"))
                return {"ok": True, "data": handler(self.store, caller, args)}
        except ToolError as e:
            return e.to_response()
