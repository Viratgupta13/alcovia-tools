"""The HTTP contract: routes, envelope, and GET /tools."""

import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import helpers  # noqa: F401  (sets the temp action log before server import)
import server


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def request(self, method, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_tools_listing(self):
        status, body = self.request("GET", "/tools")
        self.assertEqual(status, 200)
        names = [t["name"] for t in body["tools"]]
        self.assertEqual(len(names), 8)
        for t in body["tools"]:
            self.assertGreater(len(t["description"]), 80)
            self.assertEqual(t["input_schema"]["type"], "object")
            self.assertFalse(t["input_schema"]["additionalProperties"])

    def test_call_and_reset(self):
        self.request("POST", "/reset")
        status, body = self.request("POST", "/tools/log_feedback",
                                    {"caller_id": "ST010", "role": "teen", "args": {"text": "hi"}})
        self.assertEqual((status, body["ok"]), (200, True))
        status, body = self.request("POST", "/reset")
        self.assertEqual((status, body["ok"]), (200, True))

    def test_error_envelopes(self):
        _, body = self.request("POST", "/tools/delete_student", {"caller_id": "C01", "role": "coach", "args": {}})
        self.assertEqual(body["error"]["code"], "not_found")
        _, body = self.request("POST", "/tools/list_students", raw=b"{not json")
        self.assertEqual(body["error"]["code"], "invalid_request")
        _, body = self.request("POST", "/tools/list_students", {"caller_id": "C01", "role": "coach", "args": []})
        self.assertEqual(body["error"]["code"], "invalid_request")

    def test_args_may_be_omitted(self):
        _, body = self.request("POST", "/tools/list_students", {"caller_id": "P001", "role": "parent"})
        self.assertEqual(body["data"]["students"][0]["student_id"], "ST001")


if __name__ == "__main__":
    unittest.main()
