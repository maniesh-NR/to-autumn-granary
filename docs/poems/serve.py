"""Loopback server with byte ranges for seeking the included MP4s."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
import re
import sys
import threading
import webbrowser

ROOT = Path(__file__).resolve().parent

class PlayerHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        self.remaining = None
        local = (ROOT / unquote(urlsplit(self.path).path).lstrip("/")).resolve()
        if local == ROOT:
            local = ROOT / "index.html"
        if not local.is_relative_to(ROOT) or not local.is_file():
            self.send_error(404)
            return None
        header = self.headers.get("Range")
        if not header:
            return super().send_head()
        size = local.stat().st_size
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", header)
        if not match or not any(match.groups()):
            return self.invalid_range(size)
        first,last = match.groups()
        if first:
            start = int(first)
            stop = min(size - 1,int(last)) if last else size - 1
        else:
            start,stop = max(0,size-int(last)),size-1
        if start >= size or stop < start:
            return self.invalid_range(size)
        f=local.open("rb")
        f.seek(start)
        self.remaining = stop-start+1
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(local)))
        self.send_header("Content-Range", f"bytes {start}-{stop}/{size}")
        self.send_header("Content-Length", str(self.remaining))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return f

    def invalid_range(self,size):
        self.send_response(416)
        self.send_header("Content-Range",f"bytes */{size}")
        self.send_header("Content-Length","0")
        self.end_headers()
        return None

    def copyfile(self, source, outputfile):
        if self.remaining is None:
            return super().copyfile(source,outputfile)
        while self.remaining:
            data=source.read(min(65536,self.remaining))
            if not data:break
            outputfile.write(data)
            self.remaining-=len(data)

port = int(sys.argv[1]) if len(sys.argv)>1 else 0
handler = partial(PlayerHandler, directory=ROOT)
with ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Open {url} (Ctrl+C closes the player server)", flush=True)
    if "--open" in sys.argv:
        threading.Timer(.35,webbrowser.open,args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
