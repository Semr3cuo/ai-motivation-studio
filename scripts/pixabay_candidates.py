"""Download a small, traceable set of Pixabay video candidates for internal review.

Do not interpret metadata as model releases or commercial clearance.
"""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import urllib.parse
import urllib.request
import urllib.error

ROOT = Path("output/pixabay")
ROOT.mkdir(parents=True, exist_ok=True)
API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
if not API_KEY:
    raise SystemExit("PIXABAY_API_KEY secret is missing")
SEARCHES = [
    ("adversidade", "storm ocean"),
    ("disciplina", "running shoes"),
    ("esforco", "training gym"),
    ("persistencia", "mountain climbing"),
    ("superacao", "runner silhouette"),
    ("conquista", "sunrise mountain"),
]
MAX_FILE_BYTES = 24 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
received_bytes = 0
candidate_records = []
seen_ids = set()

def get_json(query):
    params = urllib.parse.urlencode({
        "key": API_KEY, "q": query, "per_page": 12, "safesearch": "true",
        "video_type": "film",
    })
    req = urllib.request.Request(
        "https://pixabay.com/api/videos/?" + params,
        headers={"User-Agent": "MenteInabalavelVideoProduction/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.load(response)

def choose_variant(hit):
    variants = hit.get("videos") or {}
    for quality in ("medium", "small", "large"):
        entry = variants.get(quality) or {}
        url = entry.get("url")
        size = entry.get("size") or 0
        if not url or size > MAX_FILE_BYTES:
            continue
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme == "https" and parsed.hostname in ("cdn.pixabay.com", "player.vimeo.com"):
            return url, quality
    return None, None

def download(url, path, available):
    req = urllib.request.Request(url, headers={"User-Agent": "MenteInabalavelVideoProduction/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=35) as response, path.open("wb") as fp:
            if response.url and urllib.parse.urlparse(response.url).hostname not in ("cdn.pixabay.com",):
                raise ValueError("Unexpected download domain")
            length = int(response.headers.get("Content-Length") or "0")
            if length > available:
                raise ValueError("Download exceeds configured size limit")
            downloaded = 0
            while True:
                block = response.read(65536)
                if not block:
                    break
                downloaded += len(block)
                if downloaded > available:
                    raise ValueError("Download exceeds configured size limit")
                fp.write(block)
            return downloaded
    except Exception:
        path.unlink(missing_ok=True)
        raise

for category, query in SEARCHES:
    try:
        results = get_json(query)
    except (urllib.error.URLError, ValueError) as exc:
        print(f"{category}: query failed ({type(exc).__name__})")
        continue
    for hit in results.get("hits", []):
        video_id = hit.get("id")
        if not video_id or video_id in seen_ids:
            continue
        url, quality = choose_variant(hit)
        if not url:
            continue
        output = ROOT / f"{category}-{video_id}.mp4"
        try:
            size = download(url, output, min(MAX_FILE_BYTES, MAX_TOTAL_BYTES - received_bytes))
            if size < 50000:
                raise ValueError("Downloaded file is too small")
            info = subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,duration",
                "-of", "json", str(output)
            ], timeout=15, text=True)
            stream = json.loads(info)["streams"][0]
            if int(stream.get("width") or 0) < 640 or int(stream.get("height") or 0) < 360:
                raise ValueError("Low resolution")
            thumbnail = ROOT / f"{category}-{video_id}.jpg"
            subprocess.run([
                "ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(output),
                "-frames:v", "1", "-vf", "scale=480:-2", str(thumbnail)
            ], check=True, timeout=30)
        except Exception as exc:
            output.unlink(missing_ok=True)
            print(f"{category}: skipped candidate ({type(exc).__name__})")
            continue
        seen_ids.add(video_id)
        received_bytes += size
        candidate_records.append({
            "category": category, "pixabay_id": video_id,
            "file": output.name, "thumbnail": thumbnail.name,
            "source": hit.get("pageURL"), "author": hit.get("user"),
            "license": "Pixabay Content License",
            "license_url": "https://pixabay.com/service/license-summary/",
            "retrieved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "bytes": size, "quality": quality,
            "width": stream["width"], "height": stream["height"],
            "duration": stream.get("duration") or hit.get("duration"),
            "reviewed": False,
            "rights_review": "PENDING: examine every frame for recognizable people, brands and other third-party rights",
        })
        print(f"{category}: downloaded candidate id {video_id}, {size} bytes")
        break

(ROOT / "candidates.json").write_text(
    json.dumps(candidate_records, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
print(f"Prepared {len(candidate_records)} candidates, total {received_bytes} bytes")
if len(candidate_records) < 3:
    raise SystemExit("Too few usable Pixabay clips; inspect logs")
