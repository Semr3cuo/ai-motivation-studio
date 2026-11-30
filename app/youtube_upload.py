"""Upload an approved GitHub Actions artifact to the owner's YouTube channel.

The upload always starts PRIVATE. Scheduling occurs only after upload verification,
explicit approval, rights clearance, and a future publication timestamp.
"""
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

CHANNEL = "UCxOFjW_MRwbakr9364KreTQ"
YOUTUBE = "https://www.googleapis.com/youtube/v3"


def call(method, url, *, expected=(200,), **kwargs):
    try:
        response = requests.request(method, url, timeout=(15, 180), **kwargs)
    except requests.RequestException:
        raise RuntimeError("External request failed. Check YouTube Studio before retrying.") from None
    if response.status_code not in expected:
        raise RuntimeError(f"External API rejected {method} (HTTP {response.status_code}).")
    return response


def scheduling_datetime():
    raw = os.getenv("PUBLISH_AT_BRASILIA", "").strip()
    if not raw:
        return None
    try:
        naive = dt.datetime.strptime(raw, "%Y-%m-%d %H:%M")
        local = naive.replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
    except ValueError:
        raise RuntimeError("Schedule format must be YYYY-MM-DD HH:MM (Brasilia).") from None
    # A buffer prevents a past-dated publishAt from publishing instantly.
    if local.astimezone(dt.timezone.utc) <= dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10):
        raise RuntimeError("Scheduled time must be at least 10 minutes in the future.")
    return local.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def main(directory):
    publish_at = scheduling_datetime()
    video = directory / "mente-inabalavel.mp4"
    credits = json.loads((directory / "credits.json").read_text(encoding="utf-8"))
    if not isinstance(credits, list) or not credits:
        raise RuntimeError("Missing verified credits.")
    required = ("author", "license", "license_url", "source")
    for item in credits:
        if any(not item.get(k) for k in required):
            raise RuntimeError("Incomplete footage attribution.")
        if item.get("rights_reviewed") is not True:
            raise RuntimeError("Every footage item must explicitly pass rights_reviewed=true.")

    attribution = "\n".join(
        f"{item.get('title', 'Filmagem')} — {item['author']} | {item['license']} | "
        f"{item['license_url']} | {item['source']}"
        for item in credits
    )
    description = (
        "Domine sua mente. Transforme sua vida.\n\n"
        "Uma derrota nao define quem voce e. Continue lutando!\n\n"
        "Creditos de imagem\n" + attribution
    )
    title = "A vida vai te derrubar. Mas voce vai levantar! | Mente Inabalavel #Shorts"
    if len(description.encode("utf-8")) > 5000 or not video.is_file() or not video.stat().st_size:
        raise RuntimeError("Missing video or oversized attribution.")
    with video.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()

    repo = os.environ["GITHUB_REPOSITORY"]
    github = f"https://api.github.com/repos/{repo}/git"
    gh_headers = {
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
        "Accept": "application/vnd.github+json",
    }
    prefix = f"tags/youtube-upload/{digest}"
    history = call("GET", f"{github}/matching-refs/{prefix}", headers=gh_headers).json()
    for entry in history:
        if entry["ref"].startswith(f"refs/{prefix}/uploaded/"):
            print("Video already uploaded. Verify its schedule manually in YouTube Studio.")
            return
    if history:
        raise RuntimeError("Upload already reserved. Reconcile with YouTube Studio before retrying.")

    token = call("POST", "https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YOUTUBE_CLIENT_ID"],
        "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    channels = call("GET", f"{YOUTUBE}/channels", headers=headers,
                    params={"part": "id", "mine": "true"}).json()["items"]
    if [channel["id"] for channel in channels] != [CHANNEL]:
        raise RuntimeError("OAuth is not bound to the expected YouTube channel.")

    sha = os.environ["GITHUB_SHA"]
    def record(state):
        call("POST", f"{github}/refs", headers=gh_headers, expected=(201,),
             json={"ref": f"refs/{prefix}/{state}", "sha": sha})

    record("pending")
    size = str(video.stat().st_size)
    start = call(
        "POST", "https://www.googleapis.com/upload/youtube/v3/videos",
        headers={**headers, "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": size},
        params={"uploadType": "resumable", "part": "snippet,status"},
        json={"snippet": {"title": title, "description": description,
                          "categoryId": "22", "defaultLanguage": "pt-BR",
                          "tags": [f"ams-sha256:{digest}"]},
              "status": {"privacyStatus": "private"}},
    )
    session = start.headers["Location"]
    if not session.startswith("https://www.googleapis.com/"):
        raise RuntimeError("Unexpected YouTube upload endpoint.")
    with video.open("rb") as source:
        result = call("PUT", session,
                      headers={**headers, "Content-Type": "video/mp4",
                               "Content-Length": size},
                      data=source, expected=(200, 201)).json()
    video_id = result["id"]
    record(f"uploaded/{video_id}")
    verified = call("GET", f"{YOUTUBE}/videos", headers=headers,
                    params={"part": "snippet,status", "id": video_id}).json()["items"]
    if (len(verified) != 1 or verified[0]["snippet"]["channelId"] != CHANNEL
            or verified[0]["status"]["privacyStatus"] != "private"):
        raise RuntimeError("Video uploaded but channel/privacy verification failed.")

    if publish_at:
        # Status-only update, not a second upload; private remains until YouTube publishAt.
        call("PUT", f"{YOUTUBE}/videos", headers=headers,
             params={"part": "status"},
             json={"id": video_id,
                   "status": {"privacyStatus": "private", "publishAt": publish_at}})
        state = call("GET", f"{YOUTUBE}/videos", headers=headers,
                     params={"part": "status", "id": video_id}).json()["items"]
        if not state or state[0]["status"].get("publishAt") != publish_at:
            raise RuntimeError("Video uploaded privately, but schedule verification failed.")
        print(f"Verified scheduled video {video_id} for {publish_at}")
    else:
        print(f"Verified private video {video_id}. No publication scheduled.")


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except (RuntimeError, OSError, ValueError, KeyError, IndexError) as error:
        message = str(error) if isinstance(error, RuntimeError) else "Invalid configuration or API response."
        sys.exit(message)
