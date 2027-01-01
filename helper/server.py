"""Link helper for the Mount Kenya News website: fetches a video from a social media link.

Settings (environment): TEAM_PASSWORD (required), SITE (the website allowed to use it), PORT.
"""
import glob, hmac, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

PASSWORD = os.environ.get("TEAM_PASSWORD", "")
SITE = os.environ.get("SITE", "https://shadrack152.github.io")
PORT = int(os.environ.get("PORT", "10000"))
# Only these sites, so the helper can't be pointed at anything else (such as private addresses).
HOSTS = re.compile(r"(^|\.)(youtube\.com|youtu\.be|facebook\.com|fb\.watch|tiktok\.com|instagram\.com|x\.com|twitter\.com"
                   r"|vimeo\.com|dailymotion\.com)$", re.I)
MAX_JOBS, MAX_MINUTES, MAX_MB, KEEP_SECONDS, TIME_LIMIT = 2, 15, 300, 600, 300
WORK = tempfile.mkdtemp(prefix="mknhelper_")
jobs, wrong, lock = {}, [], threading.Lock()


def fetch(key, url):
    job, path = jobs[key], os.path.join(WORK, key)
    try:
        cmd = [sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist", "--no-progress", "--socket-timeout", "20",
               "--match-filters", f"!is_live & duration<=?{MAX_MINUTES * 60}", "--max-filesize", f"{MAX_MB}M",
               "-S", "vcodec:h264,res:1080,acodec:aac", "--merge-output-format", "mp4", "-o", path + ".%(ext)s"]
        if os.environ.get("FFMPEG"):
            cmd += ["--ffmpeg-location", os.environ["FFMPEG"]]
        p = subprocess.run(cmd + ["--", url], capture_output=True, timeout=TIME_LIMIT, env={**os.environ, "PYTHONUTF8": "1"})
        saved = [f for f in glob.glob(path + ".*") if not f.endswith((".part", ".ytdl"))]
        if p.returncode == 0 and len(saved) == 1:
            job.update(state="done", file=saved[0])
            return
        errors = p.stderr.decode("utf-8", "replace")
        print("fetch failed:", urlsplit(url).hostname, errors.strip()[-300:], flush=True)
        if p.returncode == 0:
            message = f"That video is live, longer than {MAX_MINUTES} minutes, or too large."
        elif re.search(r"sign in|log ?in|cookies|blocked|not a bot|403", errors, re.I):
            message = "That site refused to give the video."
        else:
            message = "Could not get a video from that link."
        job.update(state="error", message=message)
    except subprocess.TimeoutExpired:
        job.update(state="error", message="That video took too long to fetch.")
    except Exception as e:
        print("error:", e, flush=True)
        job.update(state="error", message="Something went wrong. Try again.")


def tidy():
    while True:
        time.sleep(30)
        for key, job in list(jobs.items()):
            if time.time() - job["at"] > KEEP_SECONDS and job["state"] != "working":
                jobs.pop(key, None)
                for f in glob.glob(os.path.join(WORK, key + "*")):
                    try:
                        os.remove(f)
                    except OSError:
                        pass


class Handler(BaseHTTPRequestHandler):
    timeout = 60

    def log_message(self, *a):
        pass

    def head(self, code, kind, size):
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin", SITE)
        self.send_header("Access-Control-Allow-Headers", "Authorization")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def reply(self, code, data):
        body = json.dumps(data).encode()
        self.head(code, "application/json", len(body))
        self.wfile.write(body)

    def allowed(self):
        now = time.time()
        with lock:
            wrong[:] = [t for t in wrong if now - t < 300]
            if len(wrong) >= 20:
                self.reply(429, {"error": "Too many wrong passwords. Wait five minutes."})
                return False
            given = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if hmac.compare_digest(unquote(given).encode(), PASSWORD.encode()):
                return True
            wrong.append(now)
        self.reply(401, {"error": "Wrong team password."})
        return False

    def do_OPTIONS(self):
        self.head(204, "text/plain", 0)

    def do_GET(self):
        if self.path == "/":
            return self.reply(200, {"ok": True})
        if not self.allowed():
            return
        what, _, key = self.path.strip("/").partition("/")
        job = jobs.get(key)
        if what == "job" and job:
            return self.reply(200, {k: job[k] for k in ("state", "message") if k in job})
        if what == "clip" and job and job["state"] == "done":
            with open(job["file"], "rb") as f:
                self.head(200, "video/mp4", os.path.getsize(job["file"]))
                shutil.copyfileobj(f, self.wfile, 1 << 20)
            return
        self.reply(404, {"error": "That video is no longer here. Get it again."})

    def do_POST(self):
        if not self.allowed():
            return
        size = int(self.headers.get("Content-Length") or 0)
        if self.path != "/fetch" or not 0 < size < 4000:
            return self.reply(400, {"error": "Paste a video link."})
        url = self.rfile.read(size).decode("utf-8", "replace").strip()
        try:
            parts = urlsplit(url)
            good = parts.scheme in ("http", "https") and HOSTS.search(parts.hostname or "")
        except ValueError:
            good = False
        if not good:
            return self.reply(400, {"error": "That site is not supported."})
        with lock:
            if sum(j["state"] == "working" for j in jobs.values()) >= MAX_JOBS:
                return self.reply(429, {"error": "Other videos are being fetched. Try again in a minute."})
            key = secrets.token_hex(16)
            jobs[key] = {"state": "working", "at": time.time()}
        threading.Thread(target=fetch, args=(key, url), daemon=True).start()
        self.reply(200, {"job": key})


if __name__ == "__main__":
    if len(PASSWORD) < 8:
        sys.exit("Set TEAM_PASSWORD to at least 8 characters.")
    threading.Thread(target=tidy, daemon=True).start()
    print("helper ready", flush=True)
    ThreadingHTTPServer(("0.0.0.0" if os.environ.get("RENDER") or os.path.exists("/.dockerenv") else "127.0.0.1", PORT), Handler).serve_forever()
