"""Upload an approved, rights-cleared video to the correct YouTube channel.

Fails closed. No upload from an unapproved queue entry. A scheduled upload uses
status.publishAt in videos.insert, so the existing youtube.upload OAuth scope
suffices (videos.update would require a broader scope).
"""
import datetime as dt
import hashlib
import json
import os
import re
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
        raise RuntimeError("API request failed; inspect YouTube Studio before retrying.") from None
    if response.status_code not in expected:
        # Report only allowlisted error identifiers, never tokens, bodies or URLs.
        service = ("Google OAuth" if url == "https://oauth2.googleapis.com/token"
                   else "GitHub" if url.startswith("https://api.github.com/")
                   else "YouTube")
        known = {"invalid_grant", "invalid_client", "unauthorized_client",
                 "invalid_request", "invalid_scope", "unsupported_grant_type",
                 "access_denied", "insufficientPermissions", "quotaExceeded",
                 "uploadLimitExceeded", "forbidden", "invalidValue",
                 "invalidVideoMetadata", "badRequest"}
        reason = "unclassified"
        try:
            error = response.json().get("error")
            if isinstance(error, str) and error in known:
                reason = error
            elif isinstance(error, dict):
                for entry in error.get("errors", []):
                    if isinstance(entry, dict) and entry.get("reason") in known:
                        reason = entry["reason"]
                        break
        except (ValueError, TypeError, AttributeError):
            pass
        raise RuntimeError(f"{service} rejected {method}: HTTP {response.status_code}; reason={reason}.")
    return response


def scheduling_datetime(value=None):
    raw = (value if value is not None else os.getenv("PUBLISH_AT_BRASILIA", "")).strip()
    if not raw:
        return None
    try:
        local = dt.datetime.strptime(raw, "%Y-%m-%d %H:%M").replace(
            tzinfo=ZoneInfo("America/Sao_Paulo"))
    except ValueError:
        raise RuntimeError("Schedule must use YYYY-MM-DD HH:MM in Brasilia time.") from None
    utc = local.astimezone(dt.timezone.utc)
    if utc <= dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=15):
        raise RuntimeError("Schedule must be at least 15 minutes in the future.")
    return utc


def check_credits(credits):
    if not isinstance(credits, list) or not credits:
        raise RuntimeError("Footage credits must be a nonempty list.")
    for item in credits:
        if not isinstance(item, dict):
            raise RuntimeError("Malformed footage credit.")
        if any(not item.get(key) for key in ("author", "license", "license_url", "source")):
            raise RuntimeError("Footage attribution missing.")
        if item.get("rights_reviewed") is not True:
            raise RuntimeError("Video footage rights are not fully cleared.")


def main(directory):
    video = directory / "mente-inabalavel.mp4"
    if not video.is_file() or not video.stat().st_size:
        raise RuntimeError("Approved MP4 is missing.")
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    credits = json.loads((directory / "credits.json").read_text(encoding="utf-8"))
    check_credits(credits)

    if metadata.get("approved") is not True or metadata.get("rights_cleared") is not True:
        raise RuntimeError("Explicit approval and rights clearance required.")
    if metadata.get("channel_id") != CHANNEL:
        raise RuntimeError("Unexpected channel ID.")
    title = metadata.get("title")
    base_description = metadata.get("description")
    translation = metadata.get("translation")
    if (not isinstance(title, str) or len(title) > 100 or not title.strip()
            or not isinstance(base_description, str) or not base_description.strip()
            or translation != "João Ferreira de Almeida 1911"):
        raise RuntimeError("Bible-specific approved title/description/translation missing.")
    credit_text = "\n".join(
        f"{item.get('title', 'Filmagem')} — {item['author']} | {item['license']} | "
        f"{item['license_url']} | {item['source']}"
        for item in credits)
    description = base_description.strip() + "\n\nCréditos das imagens:\n" + credit_text
    if len(description) > 5000:
        raise RuntimeError("Description exceeds YouTube limit.")

    scheduled = scheduling_datetime()
    immediate = os.getenv("APPROVED_IMMEDIATE_UPLOAD") == "true"
    if immediate and (scheduled is not None or metadata.get("release_tag") != "davi-golias-cinematografica-final-v1" or metadata.get("video_sha256") != "3156f35b5c13370d635d427f0bac824157e6965d1a41effc9cae167236d345d6"):
        raise RuntimeError("Immediate upload is restricted to the exact approved Davi e Golias release.")
    with video.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != metadata.get("video_sha256"):
        raise RuntimeError("Video SHA does not match the explicitly approved file.")

    repo = os.environ["GITHUB_REPOSITORY"]
    gh_url = f"https://api.github.com/repos/{repo}/git"
    gh_headers = {"Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                  "Accept": "application/vnd.github+json"}
    tagbase = f"tags/youtube-upload/{digest}"
    history = call("GET", f"{gh_url}/matching-refs/{tagbase}",
                   headers=gh_headers).json()
    if any(item.get("ref", "").startswith(f"refs/{tagbase}/uploaded/")
           for item in history):
        print("Previously uploaded; verify status in YouTube Studio.")
        return
    if history:
        raise RuntimeError("A prior upload was reserved. Manually reconcile before retry.")

    # Protect an entire scheduled day, not just the MP4 hash. Two TTS
    # renders of the same passage can have different SHA-256 values.
    automatic = os.getenv("AUTO_SCHEDULED_UPLOAD") == "true"
    date_refbase = None
    if automatic:
        service_date = metadata.get("service_date", "")
        slot = metadata.get("slot", "")
        if not re.fullmatch(r"20[0-9]{2}-[01][0-9]-[0-3][0-9]", service_date):
            raise RuntimeError("Invalid automatic video service date.")
        if slot not in ("monday", "tuesday", "thursday", "saturday"):
            raise RuntimeError("Invalid automatic video slot.")
        if scheduled is None:
            raise RuntimeError("An automatic upload must have a future time.")
        date_refbase = f"tags/youtube-scheduled-date/{service_date}/{slot}"
        existing = call("GET", f"{gh_url}/matching-refs/{date_refbase}",
                        headers=gh_headers).json()
        if existing:
            raise RuntimeError("Date already reserved or uploaded; inspect YouTube Studio before retrying.")

    data = call("POST", "https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YOUTUBE_CLIENT_ID"],
        "client_secret": os.environ["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": os.environ["YOUTUBE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError("No OAuth access token returned.")
    auth = {"Authorization": f"Bearer {token}"}
    channels = call("GET", f"{YOUTUBE}/channels", headers=auth,
                    params={"part": "id", "mine": "true"}).json().get("items", [])
    if [c.get("id") for c in channels] != [CHANNEL]:
        raise RuntimeError("OAuth credentials belong to another YouTube channel.")

    if immediate:
        old = call("GET", f"{YOUTUBE}/videos", headers=auth,
                   params={"part": "snippet,status", "id": "RRwpo5DiuJ0"}).json().get("items")
        if not isinstance(old, list) or len(old) > 1:
            raise RuntimeError("Could not reconcile previous video; no upload attempted.")
        if old:
            previous = old[0]
            state = previous.get("status", {})
            if previous.get("id") != "RRwpo5DiuJ0" or previous.get("snippet", {}).get("channelId") != CHANNEL or state.get("privacyStatus") != "private" or state.get("publishAt"):
                raise RuntimeError("Previous video may be public or scheduled; reconcile in Studio before uploading.")
            print("Previous video verified private and not scheduled.")
        else:
            print("Previous video not returned by authenticated channel API; owner reports not published.")

    def record(name):
        call("POST", f"{gh_url}/refs", headers=gh_headers, expected=(201,),
             json={"ref": f"refs/{tagbase}/{name}", "sha": os.environ["GITHUB_SHA"]})

    def record_date(name):
        if date_refbase:
            call("POST", f"{gh_url}/refs", headers=gh_headers, expected=(201,),
                 json={"ref": f"refs/{date_refbase}/{name}", "sha": os.environ["GITHUB_SHA"]})

    # Before sending any bytes, reserve the date as well as the exact MP4.
    # If a process dies mid-upload, a later run will stop rather than duplicate.
    record_date("pending")
    record("pending")
    status = {"privacyStatus": "public" if immediate else "private", "selfDeclaredMadeForKids": False}
    if immediate:
        status["containsSyntheticMedia"] = True
    if scheduled is not None:
        status["publishAt"] = scheduled.isoformat(timespec="seconds").replace("+00:00", "Z")
    start = call(
        "POST", "https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={**auth, "X-Upload-Content-Type": "video/mp4",
                 "X-Upload-Content-Length": str(video.stat().st_size)},
        json={"snippet": {"title": title.strip(), "description": description,
                          "categoryId": "22", "defaultLanguage": "pt-BR",
                          "tags": ["Mente Inabalável", "versículos bíblicos",
                                   f"ams-sha256:{digest}"]},
              "status": status},
        expected=(200,),
    )
    location = start.headers.get("Location", "")
    if not location.startswith("https://www.googleapis.com/"):
        raise RuntimeError("Unexpected resumable upload URL.")
    with video.open("rb") as f:
        uploaded = call(
            "PUT", location, headers={**auth, "Content-Type": "video/mp4",
                                      "Content-Length": str(video.stat().st_size)},
            data=f, expected=(200, 201)).json()
    video_id = uploaded.get("id", "")
    if not re.fullmatch(r"[\w-]{11}", video_id):
        raise RuntimeError("Upload returned an invalid video ID.")
    record(f"uploaded/{video_id}")

    verified = call("GET", f"{YOUTUBE}/videos",
                    headers=auth, params={"part": "snippet,status", "id": video_id}).json().get("items", [])
    if len(verified) != 1 or verified[0].get("snippet", {}).get("channelId") != CHANNEL:
        raise RuntimeError("Uploaded video channel could not be verified.")
    yt_status = verified[0].get("status", {})
    if immediate:
        if yt_status.get("privacyStatus") != "public":
            raise RuntimeError(f"Upload recorded but public visibility not confirmed: https://youtu.be/{video_id}; inspect Studio, do not retry.")
        print(f"Confirmed PUBLIC upload: https://youtu.be/{video_id}; processing/playability may still be pending.")
        return
    if yt_status.get("privacyStatus") != "private":
        raise RuntimeError("Video privacy status is not private.")
    if scheduled is not None:
        found = yt_status.get("publishAt")
        if not found:
            raise RuntimeError("Uploaded privately, but YouTube did not confirm scheduling.")
        actual = dt.datetime.fromisoformat(found.replace("Z", "+00:00"))
        if abs((actual - scheduled).total_seconds()) > 2:
            raise RuntimeError("YouTube schedule does not match the approved time.")
        record_date(f"uploaded/{video_id}")
        print(f"Confirmed scheduled upload: https://youtu.be/{video_id} at {found}")
    else:
        print(f"Confirmed PRIVATE upload: https://youtu.be/{video_id}")


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except (RuntimeError, OSError, ValueError, KeyError, IndexError) as exc:
        sys.exit(str(exc) if isinstance(exc, RuntimeError)
                 else "Upload failed due to invalid input or API response.")
