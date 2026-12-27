"""
Thread-safe localhost HTTP bridge for K40 Whisperer (Tier 2 MCP).

Binds strictly to 127.0.0.1 and marshals all GUI/hardware actions onto the
Tkinter main thread via a queue so Tk widgets are never touched off-thread.
Laser-firing operations are intentionally NOT exposed.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import queue
import threading


class MCPGuiBridge:
    """Localhost HTTP bridge that dispatches MCP requests onto the Tk main thread."""

    def __init__(self, dispatch_fn, host="127.0.0.1", port=8765):
        self._dispatch_fn = dispatch_fn
        self.host = host
        self.port = int(port)
        self._queue = queue.Queue()
        self._server = None
        self._thread = None
        self._running = False

    @property
    def is_running(self):
        return self._running

    def start(self):
        if self._running:
            return
        bridge = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                # Keep stdout/stderr quiet inside GUI app
                return

            def _send_json(self, status_code, payload):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status_code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _handle(self, method):
                path = self.path.split("?", 1)[0].strip("/")
                params = {}
                if method == "POST":
                    try:
                        length = int(self.headers.get("Content-Length", "0"))
                    except ValueError:
                        length = 0
                    if length > 0:
                        raw = self.rfile.read(length)
                        try:
                            params = json.loads(raw.decode("utf-8"))
                            if not isinstance(params, dict):
                                self._send_json(400, {"ok": False, "error": "JSON body must be an object"})
                                return
                        except Exception as exc:
                            self._send_json(400, {"ok": False, "error": "Invalid JSON: %s" % exc})
                            return

                done = threading.Event()
                result_box = {}
                bridge._queue.put((path, params, done, result_box))
                if not done.wait(timeout=30.0):
                    self._send_json(504, {"ok": False, "error": "Timed out waiting for K40 Whisperer GUI"})
                    return

                status = result_box.get("status", 200)
                payload = result_box.get("payload", {"ok": False, "error": "Empty response"})
                self._send_json(status, payload)

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        self._server = ThreadingHTTPServer((self.host, self.port), _Handler)
        self._server.daemon_threads = True
        self._running = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        if not self._running:
            return
        self._running = False
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
        self._thread = None

    def process_pending(self):
        """Call periodically from the Tk main thread (e.g. via root.after)."""
        while True:
            try:
                action, params, done, result_box = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                res = self._dispatch_fn(action, params)
                result_box["status"] = 200
                result_box["payload"] = {"ok": True, "result": res}
            except KeyError as exc:
                result_box["status"] = 404
                result_box["payload"] = {"ok": False, "error": str(exc)}
            except Exception as exc:
                result_box["status"] = 400
                result_box["payload"] = {"ok": False, "error": str(exc)}
            finally:
                done.set()
