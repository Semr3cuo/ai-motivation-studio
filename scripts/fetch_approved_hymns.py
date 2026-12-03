"""Download only user-reviewed licensed hymns from this repository's Releases.

Composition and phonogram licenses are independently confirmed in the manifest.
Nothing is downloaded if there are no approved and verified hymns.
"""
import json
import os
import re
import subprocess
from pathlib import Path

manifest=json.loads(Path("assets/music/approved_hymns.json").read_text(encoding="utf-8"))
out=Path("branding/licensed_hymns")
out.mkdir(parents=True,exist_ok=True)
for track in manifest.get("approved_tracks",[]):
    if track.get("rights_reviewed") is not True:
        continue
    required=("title","composer","composition_license","composition_evidence_url",
              "recording_owner","recording_license","recording_evidence_url",
              "release_tag","asset_name","sha256")
    if not all(track.get(x) for x in required):
        raise SystemExit("Approved hymn lacks required license, authorship or source evidence")
    tag=track["release_tag"]
    filename=track["asset_name"]
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,100}",tag):
        raise SystemExit("Invalid release tag")
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,100}\\.(?:wav|mp3|ogg|flac|m4a)",filename):
        raise SystemExit("Invalid hymn filename")
    subprocess.run(["gh","release","download",tag,"--repo",
                    os.environ["GITHUB_REPOSITORY"],"--pattern",filename,
                    "--dir",str(out)],check=True,timeout=120)
    print(f"Downloaded user-reviewed instrumental: {track['title']}")
print("Licensed hymns ready:",len(list(out.iterdir())))
