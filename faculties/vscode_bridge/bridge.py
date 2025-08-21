#!/usr/bin/env python3
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

class BridgeHandler(BaseHTTPRequestHandler):
    def _set_json(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
    def do_POST(self):
        length = int(self.headers.get('content-length', 0))
        payload = json.loads(self.rfile.read(length))
        # just echo back for demo – real implementation would forward to the bus
        self._set_json()
        json.dump({"received": payload}, self.wfile)

def main():
    server = HTTPServer(("0.0.0.0", 5000), BridgeHandler)
    print("VS‑Code bridge listening on :5000")
    server.serve_forever()

if __name__ == "__main__":
    main()
