"""Mount Kenya News video maker: local page + ffmpeg. Runs only on this computer."""
import base64, glob, json, os, re, shutil, subprocess, sys, tempfile, threading, time, uuid, webbrowser
import importlib.util, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(APP), "Finished videos")
PORT = int(os.environ.get("MKN_PORT", "8765"))
HOSTS = (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
WORK = tempfile.mkdtemp(prefix="mkn_")
jobs = {}

# The clip fills the 1080x636 area above the blue panel (centre crop); the frame goes on top.
COVER = "max(1080/iw\\,636/ih)"
GRAPH = (
    "[0:v]scale=iw*sar:ih,setsar=1,"
    f"scale=ceil(iw*{COVER}/2)*2:ceil(ih*{COVER}/2)*2:out_color_matrix=bt709:out_range=tv,"
    "crop=1080:636,fps=30,format=yuv420p,pad=1080:1080:0:0[bg];"
    "[1:v]scale=out_color_matrix=bt709:out_range=tv,format=yuva420p[top];"
    "[bg][top]overlay=0:0,format=yuv420p[v]"
)


def find_ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    hits = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "Apps", "*", "ffmpeg.exe"))
    hits.sort(key=lambda p: [int(n) for n in re.findall(r"\d+", os.path.basename(os.path.dirname(p)))])
    return hits[-1] if hits else None


def render(job, clip, overlay):
    part = os.path.join(WORK, uuid.uuid4().hex + ".mp4")
    errors = ""
    try:
        # Use the first encoder that works on this computer.
        for codec in ("libx264", "h264_nvenc", "h264_qsv", "h264_mf"):
            cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", clip, "-i", overlay,
                   "-filter_complex", GRAPH, "-map", "[v]", "-map", "0:a:0?",
                   "-c:v", codec, "-b:v", "10M", "-maxrate", "14M", "-bufsize", "20M",
                   "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                   "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart", part]
            p = subprocess.run(cmd, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if p.returncode == 0 and os.path.getsize(part) > 1000:
                os.makedirs(OUT, exist_ok=True)
                target = os.path.join(OUT, job["file"])
                # The prefix lets Windows save even when the folder path is very long.
                shutil.move(part, "\\\\?\\" + target if os.name == "nt" and target[1:2] == ":" else target)
                job["state"] = "done"
                return
            errors = p.stderr.decode("utf-8", "replace") or errors
        job.update(state="error", message="The video could not be made. " + errors.strip()[-400:])
    except Exception as e:
        job.update(state="error", message=str(e))
    finally:
        for f in (clip, overlay, part):
            if os.path.exists(f):
                os.remove(f)


def fetch(job, url):
    """Save the video behind a link: a direct video file, or a page that yt-dlp understands."""
    clip = uuid.uuid4().hex
    path = os.path.join(WORK, clip)
    try:
        direct = False
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                kind = r.headers.get_content_type()
                direct = kind.startswith("video/") or (kind == "application/octet-stream")
                if direct:
                    with open(path, "wb") as f:
                        shutil.copyfileobj(r, f, 1 << 20)
        except OSError:
            if direct:
                raise OSError("The download stopped early. Try again.")
        if not direct:
            if not importlib.util.find_spec("yt_dlp"):
                raise OSError("This link is not a direct video file. Links to YouTube, Facebook or TikTok pages need the yt-dlp add-on.")
            p = subprocess.run([sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist", "--no-progress",
                                "--socket-timeout", "20", "--ffmpeg-location", FFMPEG,
                                "-S", "vcodec:h264,res:1080,acodec:aac", "--merge-output-format", "mp4",
                                "-o", path + ".%(ext)s", "--", url],
                               capture_output=True, env={**os.environ, "PYTHONUTF8": "1"},
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            saved = glob.glob(path + ".*")
            if p.returncode or len(saved) != 1:
                lines = p.stderr.decode("utf-8", "replace").strip().splitlines()
                if re.search(r"sign in|log ?in|cookies", lines[-1] if lines else "", re.I):
                    raise OSError("The website wants a sign-in for this video, so it can't be fetched by link. "
                                  "If it is your video, download it from your account and choose the file instead.")
                raise OSError("Could not get a video from that link. " + (lines[-1][:300] if lines else ""))
            os.replace(saved[0], path)
        job.update(state="done", clip=clip)
    except Exception as e:
        for f in glob.glob(path + "*"):
            os.remove(f)
        job.update(state="error", message=str(e))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def trusted(self):
        """Only this app's own page may talk to the server."""
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in HOSTS and (origin is None or origin in ["http://" + h for h in HOSTS])

    def do_GET(self):
        if not self.trusted():
            return self.reply(403, {"error": "forbidden"})
        if self.path in ("/", "/frame.png"):
            name, kind = ("index.html", "text/html; charset=utf-8") if self.path == "/" else ("frame.png", "image/png")
            with open(os.path.join(APP, name), "rb") as f:
                return self.reply(200, f.read(), kind)
        if re.fullmatch(r"/clip/[0-9a-f]{32}", self.path) and os.path.exists(os.path.join(WORK, self.path[6:])):
            path = os.path.join(WORK, self.path[6:])
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(os.path.getsize(path)))
            self.end_headers()
            with open(path, "rb") as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)
            os.remove(path)   # the page now holds the video
            return
        if self.path.startswith("/job/") and self.path[5:] in jobs:
            return self.reply(200, jobs[self.path[5:]])
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        if not self.trusted():
            return self.reply(403, {"error": "forbidden"})
        size = int(self.headers.get("Content-Length") or 0)
        if self.path == "/upload":
            clip = uuid.uuid4().hex
            with open(os.path.join(WORK, clip), "wb") as f:
                while size > 0:
                    chunk = self.rfile.read(min(size, 1 << 20))
                    if not chunk:
                        break
                    f.write(chunk)
                    size -= len(chunk)
            if size:
                os.remove(os.path.join(WORK, clip))
                return
            return self.reply(200, {"clip": clip})
        if self.path == "/render":
            opt = json.loads(self.rfile.read(size))
            clip = str(opt.get("clip", ""))
            if not re.fullmatch(r"[0-9a-f]{32}", clip) or not os.path.exists(os.path.join(WORK, clip)):
                return self.reply(400, {"error": "Choose the video again."})
            overlay = os.path.join(WORK, uuid.uuid4().hex + ".png")
            with open(overlay, "wb") as f:
                f.write(base64.b64decode(opt["overlay"].split(",", 1)[1]))
            title = re.sub(r"[^\w -]", "", str(opt.get("title", ""))).strip()[:60] or "video"
            key = uuid.uuid4().hex
            jobs[key] = {"state": "working", "file": f"{title} {time.strftime('%Y-%m-%d %H%M%S')}.mp4"}
            threading.Thread(target=render, args=(jobs[key], os.path.join(WORK, clip), overlay), daemon=True).start()
            return self.reply(200, {"job": key})
        if self.path == "/fetch":
            link = self.rfile.read(size).decode("utf-8", "replace").strip()
            if not re.match(r"https?://[^\s/]", link, re.I):
                return self.reply(400, {"error": "Paste a full link that starts with https://"})
            key = uuid.uuid4().hex
            jobs[key] = {"state": "working"}
            threading.Thread(target=fetch, args=(jobs[key], link), daemon=True).start()
            return self.reply(200, {"job": key})
        if self.path == "/open":
            os.makedirs(OUT, exist_ok=True)
            os.startfile(OUT)
            return self.reply(200, {})
        self.reply(404, {"error": "not found"})


class Server(ThreadingHTTPServer):
    allow_reuse_address = False   # so a second copy is noticed instead of sharing the port


if __name__ == "__main__":
    url = f"http://127.0.0.1:{PORT}/"
    FFMPEG = find_ffmpeg()
    if not FFMPEG:
        sys.exit("No video engine found. Install CapCut for desktop (or ffmpeg), then start again.")
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        print("The video maker is already running. Opening it.")
        webbrowser.open(url)
        sys.exit()
    # Closing the window skips the tidy-up below, so clear what earlier runs left behind.
    for old in glob.glob(os.path.join(tempfile.gettempdir(), "mkn_*")):
        if old != WORK:
            shutil.rmtree(old, ignore_errors=True)
    print(f"Mount Kenya News video maker is open at {url}\nKeep this window open while you work. Close it when finished.", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
