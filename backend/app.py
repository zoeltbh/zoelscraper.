import ipaddress
import os
import re
import socket
import tempfile
import threading
import uuid
import zipfile
from urllib.parse import urljoin, urlparse, urldefrag

import requests
from bs4 import BeautifulSoup
from flask import Flask, jsonify, render_template, request, send_file, abort
from flask_cors import CORS

app = Flask(__name__)
allowed_origins = [x.strip() for x in os.environ.get("FRONTEND_ORIGIN", "*").split(",") if x.strip()]
CORS(app, resources={r"/api/*": {"origins": allowed_origins}})
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
JOBS = {}
LOCK = threading.Lock()

MAX_PAGES = 15
MAX_VIDEOS = 30
MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_TOTAL_BYTES = 500 * 1024 * 1024
TIMEOUT = (6, 20)
VIDEO_EXTS = (".mp4", ".webm", ".mov", ".m4v", ".ogv", ".avi")
UA = "ZoeScraper/1.0 (public-page media collector)"


def safe_public_url(url):
    """Allow only public HTTP(S) destinations; reject local/private network targets."""
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            return False
        host = p.hostname.rstrip(".")
        if host.lower() in ("localhost",):
            return False
        try:
            infos = socket.getaddrinfo(host, p.port or (443 if p.scheme == "https" else 80))
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if not ip.is_global:
                    return False
        except (socket.gaierror, ValueError):
            return False
        return True
    except Exception:
        return False


def checked_get(url, stream=False):
    current = url
    for _ in range(4):
        if not safe_public_url(current):
            raise ValueError("That URL does not point to a public website.")
        response = requests.get(
            current, headers={"User-Agent": UA}, timeout=TIMEOUT,
            stream=stream, allow_redirects=False
        )
        if response.is_redirect or response.is_permanent_redirect:
            nxt = urljoin(current, response.headers.get("Location", ""))
            response.close()
            current = nxt
            continue
        return response, current
    raise ValueError("Too many redirects.")


def is_video_url(url):
    path = urlparse(url).path.lower()
    return path.endswith(VIDEO_EXTS)


def scan_site(start_url):
    parsed = urlparse(start_url)
    host = parsed.netloc.lower()
    queue = [start_url]
    visited = set()
    candidates = []
    seen_media = set()

    while queue and len(visited) < MAX_PAGES and len(candidates) < MAX_VIDEOS:
        page_url = urldefrag(queue.pop(0))[0]
        if page_url in visited:
            continue
        visited.add(page_url)
        try:
            resp, final_url = checked_get(page_url)
            ctype = resp.headers.get("Content-Type", "").lower()
            if resp.status_code != 200 or "text/html" not in ctype:
                resp.close()
                continue
            html = resp.text[:2_000_000]
            resp.close()
            soup = BeautifulSoup(html, "html.parser")

            for tag in soup.find_all(["video", "source"]):
                src = tag.get("src")
                if src:
                    media = urljoin(final_url, src)
                    if is_video_url(media) and media not in seen_media:
                        seen_media.add(media)
                        candidates.append(media)

            for tag in soup.find_all("a", href=True):
                link = urljoin(final_url, tag["href"])
                lp = urlparse(link)
                if lp.netloc.lower() != host or lp.scheme not in ("http", "https"):
                    continue
                link = urldefrag(link)[0]
                if is_video_url(link):
                    if link not in seen_media:
                        seen_media.add(link)
                        candidates.append(link)
                elif link not in visited and link not in queue and len(queue) < MAX_PAGES:
                    queue.append(link)

        except Exception:
            continue

    return candidates[:MAX_VIDEOS], len(visited)


def download_and_zip(urls, job_id):
    workdir = tempfile.mkdtemp(prefix="zoelscraper_")
    files = []
    total = 0
    errors = []
    for idx, url in enumerate(urls, 1):
        if len(files) >= MAX_VIDEOS or total >= MAX_TOTAL_BYTES:
            break
        try:
            response, final_url = checked_get(url, stream=True)
            if response.status_code != 200:
                response.close()
                errors.append("A video URL could not be downloaded.")
                continue
            ctype = response.headers.get("Content-Type", "").lower()
            if not (ctype.startswith("video/") or is_video_url(final_url)):
                response.close()
                errors.append("A detected link was not a direct video file.")
                continue
            name = os.path.basename(urlparse(final_url).path) or f"video_{idx}.mp4"
            name = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:100] or f"video_{idx}.mp4"
            if not any(name.lower().endswith(ext) for ext in VIDEO_EXTS):
                response.close()
                continue
            path = os.path.join(workdir, f"{idx:02d}_{name}")
            written = 0
            with open(path, "wb") as f:
                for chunk in response.iter_content(1024 * 128):
                    if not chunk:
                        continue
                    written += len(chunk)
                    if written > MAX_FILE_BYTES or total + written > MAX_TOTAL_BYTES:
                        raise ValueError("Download size limit reached.")
                    f.write(chunk)
            response.close()
            if written:
                files.append(path)
                total += written
            else:
                os.remove(path)
        except Exception:
            errors.append("One or more files could not be downloaded.")

    zip_path = os.path.join(workdir, "zoelscraper_videos.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, arcname=os.path.basename(path))
    with LOCK:
        JOBS[job_id] = {
            "zip_path": zip_path, "count": len(files), "bytes": total,
            "errors": errors[:5], "ready": True
        }


@app.get("/")
def index():
    return jsonify(service="ZoeScraper API", status="online")


@app.post("/api/scan")
def api_scan():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    if not safe_public_url(url):
        return jsonify(error="Enter a valid public HTTP or HTTPS website URL."), 400
    try:
        videos, pages = scan_site(url)
    except Exception:
        return jsonify(error="Could not scan that website. It may block automated access."), 400
    return jsonify(videos=videos, pages_scanned=pages)


@app.post("/api/download")
def api_download():
    data = request.get_json(silent=True) or {}
    urls = data.get("videos") or []
    if not isinstance(urls, list) or not urls or len(urls) > MAX_VIDEOS:
        return jsonify(error=f"Select between 1 and {MAX_VIDEOS} videos."), 400
    # Revalidate every destination; only direct public video URLs are accepted.
    if any(not isinstance(u, str) or not is_video_url(u) or not safe_public_url(u) for u in urls):
        return jsonify(error="Only direct video files on public websites are supported."), 400
    job_id = uuid.uuid4().hex
    with LOCK:
        JOBS[job_id] = {"ready": False}
    thread = threading.Thread(target=download_and_zip, args=(urls, job_id), daemon=True)
    thread.start()
    return jsonify(job_id=job_id)


@app.get("/api/status/<job_id>")
def api_status(job_id):
    with LOCK:
        job = JOBS.get(job_id)
    if not job:
        return jsonify(error="Job not found."), 404
    if not job.get("ready"):
        return jsonify(ready=False)
    return jsonify(ready=True, count=job["count"], bytes=job["bytes"], errors=job["errors"],
                   download_url=f"/api/zip/{job_id}")


@app.get("/api/zip/<job_id>")
def api_zip(job_id):
    with LOCK:
        job = JOBS.get(job_id)
    if not job or not job.get("ready") or not os.path.isfile(job.get("zip_path", "")):
        abort(404)
    return send_file(job["zip_path"], as_attachment=True, download_name="zoelscraper_videos.zip")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
