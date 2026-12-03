"""Strict standing-approval gate for recurring Bible videos made from curated assets.

Does not change the Bible, video or music. This authorizes *only* scheduled,
source-verified videos from the known catalog following the channel owner's
2026-12-03 request to automate scheduling and publishing. Any mismatch fails.
"""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

CHANNEL="UCxOFjW_MRwbakr9364KreTQ"
EDITION="João Ferreira de Almeida 1911"
SLOTS={"monday":(0,"19:00"),"tuesday":(1,"12:00"),
       "thursday":(3,"19:00"),"saturday":(5,"09:00")}
BASE=Path("upload-input")

def fail(message):
    raise SystemExit("AUTO-PUBLICATION BLOCKED: "+message)

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def run():
    # A scheduled production run is the only automatic publishing authority.
    # Manually run drafts remain drafts and cannot publish via this gate.
    if os.getenv("GITHUB_EVENT_NAME") != "schedule":
        fail("Requires GitHub's scheduled production event")
    meta=load(BASE/"metadata.json")
    credits=load(BASE/"credits.json")
    soundtrack=load(BASE/"soundtrack.json")
    video=BASE/"mente-inabalavel.mp4"
    if not video.is_file() or video.stat().st_size<10000:fail("Video missing")
    if meta.get("channel_id")!=CHANNEL or meta.get("translation")!=EDITION:
        fail("Wrong channel or Bible edition")
    if meta.get("approved") is not False or meta.get("rights_cleared") is not False:
        fail("Expected freshly generated unapproved draft")
    slot=meta.get("slot")
    if slot not in SLOTS:fail("Not a scheduled publication day")
    try: date=dt.date.fromisoformat(meta["service_date"])
    except (ValueError,KeyError):fail("Missing service date")
    weekday,clock=SLOTS[slot]
    now=dt.datetime.now(ZoneInfo("America/Sao_Paulo"))
    if date!=now.date() or date.weekday()!=weekday:
        fail("Only videos produced for today's configured slot may be published")
    target=dt.datetime.combine(date,dt.time.fromisoformat(clock),tzinfo=now.tzinfo)
    if target<=now+dt.timedelta(minutes=15):fail("Publication deadline already too close")
    # Bank is selected deterministically by the producer, validate it.
    catalog=load("content/approved_biblical_stories.json" if slot=="monday"
                 else "content/approved_short_passages.json")
    bank=catalog["stories"] if slot=="monday" else catalog["shorts"]
    offset=(date-dt.date(2026,12,1)).days
    expected=bank[((offset//7) if slot=="monday" else offset)%len(bank)]
    if (meta.get("script_id")!=expected["id"] or
        meta.get("reference")!=expected["reference"] or
        meta.get("source_url")!=expected["source_url"]):
        fail("Script does not match the curated Bible catalog")
    if meta.get("visual_provider")!="Pexels":fail("Unexpected visual provider")
    vetted=load("assets/footage/approved_pexels.json")
    permitted={int(p["id"]):p for p in vetted["photos"] if p.get("rights_reviewed") is True}
    if len(permitted)<3 or not isinstance(credits,list) or len(credits)<3:
        fail("Insufficient curated Pexels sources")
    if len({c.get("pexels_id") for c in credits})!=len(credits):
        fail("Duplicate/invalid visual source")
    for c in credits:
        original=permitted.get(c.get("pexels_id"))
        if not original or c.get("rights_reviewed") is not True:
            fail("Unvetted visual")
        for key,left in (("source","source"),("author","author"),("license","license")):
            val=vetted.get(left) if key=="license" else original.get(left)
            if c.get(key)!=val:fail("Visual source or license changed")
        if c.get("license_url")!=vetted.get("license_url"):
            fail("Missing approved Pexels license URL")
    if soundtrack.get("kind")!="original_devotional_instrumental" or meta.get("music_style")!=soundtrack.get("kind"):
        fail("Automatic publication only allows the original, project-produced soundtrack")
    # The audio source manifest must not silently substitute third-party music.
    if load("assets/music/approved_hymns.json").get("approved_tracks"):
        fail("Re-review soundtrack selection after changes to licensed music library")
    with video.open("rb") as fd:sha=hashlib.file_digest(fd,"sha256").hexdigest()
    if sha!=meta.get("video_sha256"):fail("MP4 SHA-256 differs from producer metadata")
    probe=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(video)],
                         capture_output=True,text=True,check=True)
    streams=json.loads(probe.stdout)["streams"]
    videos=[s for s in streams if s.get("codec_type")=="video"]
    audios=[s for s in streams if s.get("codec_type")=="audio"]
    if len(videos)!=1 or (videos[0].get("width"),videos[0].get("height"))!=(1080,1920) or not audios:
        fail("Video/audio not in required Full HD portrait format")
    if not meta.get("title") or not meta.get("description"):
        fail("Incomplete metadata")
    # Standing approval was explicitly requested for recurring channel operations,
    # not for arbitrary assets, outside dates, music or text.
    meta["approved"]=True
    meta["rights_cleared"]=True
    meta["approval_status"]="Standing owner authorization 2026-12-03; curated source/license/hash and schedule gate verified"
    (BASE/"metadata.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    line="PUBLISH_AT_BRASILIA="+target.strftime("%Y-%m-%d %H:%M")
    with Path(os.environ["GITHUB_ENV"]).open("a",encoding="utf-8") as f:f.write(line+"\n")
    print("VERIFIED: scheduled",target.isoformat(),"SHA-256",sha,"channel",CHANNEL)

if __name__=="__main__":
    run()
