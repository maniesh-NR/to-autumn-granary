"""Serve this portable player only on the local machine."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

port=int(sys.argv[1]) if len(sys.argv)>1 else 8765
handler=partial(SimpleHTTPRequestHandler,directory=Path(__file__).resolve().parent)
with ThreadingHTTPServer(("127.0.0.1",port),handler) as server:
    print(f"Open http://127.0.0.1:{server.server_port}/",flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
