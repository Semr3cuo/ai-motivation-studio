"""Autogenerate Scripture-grounded videos with the approved Oratória Impacto 7.0 narrator.

Only vetted Pexels nature photographs, a curated Almeida 1911 catalog,
the approved channel outro, a reproducible local Kokoro narrator, and original
instrumental music. Output is a reviewable YouTube artifact with SHA-256 and
rights provenance; the publication gate separately needs explicit approval.
"""
import argparse
import array
import datetime as dt
import hashlib
import json
import math
import os
import re
import subprocess as sp
import sys
import textwrap
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
from kokoro import KPipeline
from visual_variations import direction_plan, split_to_at_least_three
from voice_impacto7 import speech_v7

OUT=Path("output/biblical-current")
MEDIA=OUT/"footage"
TMP=OUT/"work"
APPROVED_CHANNEL="UCxOFjW_MRwbakr9364KreTQ"
PUBLIC_DOMAIN_EDITION="João Ferreira de Almeida 1911"
OUT.mkdir(parents=True,exist_ok=True)
MEDIA.mkdir(parents=True,exist_ok=True)
TMP.mkdir(parents=True,exist_ok=True)

def run(args):
    sp.run(args,check=True,stdout=sp.DEVNULL,timeout=480)

def probe(path):
    return json.loads(sp.check_output(["ffprobe","-v","error","-show_format",
        "-show_streams","-of","json",str(path)],text=True,timeout=30))

def stamp(seconds):
    m=round(seconds*1000)
    return f"{m//3600000:02}:{m//60000%60:02}:{m//1000%60:02},{m%1000:03}"

def load_content(slot,date):
    if slot=="monday":
        bank=json.loads(Path("content/approved_biblical_stories.json").read_text(encoding="utf-8"))
        items=bank["stories"]
    else:
        bank=json.loads(Path("content/approved_short_passages.json").read_text(encoding="utf-8"))
        items=bank["shorts"]
    if bank.get("translation","").startswith(PUBLIC_DOMAIN_EDITION) is False:
        raise RuntimeError("Unexpected Bible edition")
    # Deterministic selection rotates without a random or AI-generated Scripture.
    elapsed=(date-dt.date(2026,12,1)).days
    # Each new calendar day advances to the next curated passage, without
    # repeating a Tuesday passage on Wednesday the following week.
    index=((elapsed//7) if slot=="monday" else elapsed)%len(items)
    choice=items[index]
    if slot=="monday":
        paragraphs=choice["sections"]
        segments=[]
        for para in paragraphs:
            sentences=re.split(r"(?<=[.!?])\s+",para)
            for sent in sentences:
                clauses=re.split(r"(?<=[,;:.!?])\s+",sent.strip())
                chunk=""
                for clause in clauses:
                    proposed=(chunk+" "+clause).strip()
                    if chunk and len(proposed)>92:
                        segments.append(chunk)
                        chunk=clause
                    else:
                        chunk=proposed
                if chunk:
                    # A long unpunctuated phrase can still exceed the display budget.
                    words=chunk.split()
                    part=""
                    for word in words:
                        proposed=(part+" "+word).strip()
                        if part and len(proposed)>92:
                            segments.append(part)
                            part=word
                        else:
                            part=proposed
                    if part:segments.append(part)
    else:
        segments=[]
        # Carefully authored rhetorical breaths for the opening Bible Short:
        # preserve every original word; improve expressive shape, not wording.
        if choice["id"]=="isaias-41-10":
            segments=[
                "Não temas,",
                "porque eu estou contigo;",
                "não te assombres,",
                "porque eu sou teu Deus:",
                "eu te esforço, e te ajudo,",
                "e te sustento com a destra da minha justiça."
            ]
            normalized=lambda x:re.sub(r"\\s+"," ",x).strip()
            if normalized(" ".join(segments))!=normalized(" ".join(choice["verses"])):
                raise RuntimeError("Rhetorical phrasing changed the literal Bible quotation")
        else:
            for verse in choice["verses"]:
                clauses=re.split(r"(?<=[,;:.!?])\\s+",verse.strip())
                phrase=""
                for clause in clauses:
                    proposed=(phrase+" "+clause).strip()
                    if phrase and len(proposed)>56:
                        segments.append(phrase)
                        phrase=clause
                    else:
                        phrase=proposed
                if phrase:segments.append(phrase)
    if not segments or any(not s.strip() for s in segments):
        raise RuntimeError("Incomplete curated Bible content")
    if slot!="monday":
        segments=split_to_at_least_three(segments)
    if slot!="monday":
        segments=split_to_at_least_three(segments)
    return choice,segments

def download_approved(date):
    """Use the curated Pexels photo library for cinematic 9:16 video backgrounds.

    The image list is fixed and curated in the repository, not scraped from
    arbitrary search results. Each final assembled video still needs review.
    """
    manifest=json.loads(Path("assets/footage/approved_pexels.json").read_text(encoding="utf-8"))
    if manifest.get("provider")!="Pexels":
        raise RuntimeError("Unexpected stock photo provider")
    records=manifest.get("photos",[])
    if len(records)<3:
        raise RuntimeError("At least three vetted Pexels photographs are required")
    # Rotate a subset every day to avoid repeated openings or visual sequences.
    day=(date-dt.date(2026,12,1)).days
    start=day%len(records)
    selected=[records[(start+i)%len(records)] for i in range(min(4,len(records)))]
    clips=[]
    credits=[]
    for item in selected:
        if item.get("rights_reviewed") is not True:
            raise RuntimeError("Pexels photo has not been reviewed")
        url=item["image_url"]
        parsed=urllib.parse.urlparse(url)
        if parsed.scheme!="https" or parsed.hostname!="images.pexels.com":
            raise RuntimeError("Unexpected Pexels image host")
        dest=MEDIA/f'pexels-{int(item["id"])}.jpg'
        req=urllib.request.Request(url,headers={"User-Agent":"MenteInabalavelProduction/3.0"})
        try:
            with urllib.request.urlopen(req,timeout=70) as resp,open(dest,"wb") as fh:
                final_url=urllib.parse.urlparse(resp.url)
                if final_url.hostname!="images.pexels.com":
                    raise RuntimeError("Pexels image redirected to an unknown host")
                count=0
                while True:
                    piece=resp.read(65536)
                    if not piece: break
                    count+=len(piece)
                    if count>24000000:
                        raise RuntimeError("Pexels photo exceeds 24 MB download cap")
                    fh.write(piece)
        except Exception as exc:
            raise RuntimeError(f'Unable to download vetted Pexels image {item["id"]}: {type(exc).__name__}: {exc}') from exc
        with Image.open(dest) as photo:
            photo.verify()
        with Image.open(dest) as photo:
            width,height=photo.size
        if width<1080 or height<1080:
            raise RuntimeError(f'Pexels photo {item["id"]} is too small: {width}x{height}')
        clips.append(dest)
        credits.append({"title":item["label"],"source":item["source"],
            "author":item["author"],"pexels_id":item["id"],
            "license":manifest["license"],"license_url":manifest["license_url"],
            "rights_reviewed":True,"review_note":item.get("review_note","Curated Pexels photo")})
    return clips,credits

def font(size,bold=False):
    name="/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if bold else "")+".ttf"
    return ImageFont.truetype(name,size)

def wrap(draw,text,f,max_width):
    tokens=text.split()
    lines=[]
    row=""
    for word in tokens:
        test=(row+" "+word).strip()
        if draw.textbbox((0,0),test,font=f)[2]>max_width and row:
            lines.append(row)
            row=word
        else:
            row=test
    if row:lines.append(row)
    return lines

def overlay(text,reference,slot,index):
    """Native Full HD portrait graphics with readable, restrained typography."""
    im=Image.new("RGBA",(1080,1920),(0,0,0,0))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((210,195,870,312),radius=25,fill=(8,12,22,151))
    d.text((540,232),reference.upper(),font=font(47,True),
           fill=(244,202,98),anchor="mm")
    d.text((540,279),"JOÃO FERREIRA DE ALMEIDA · 1911",
           font=font(20),fill=(238,238,238),anchor="mm")
    f=font(50)
    lines=wrap(d,text,f,900)
    if len(lines)>3:
        f=font(43)
        lines=wrap(d,text,f,910)
    if len(lines)>4:
        raise RuntimeError("Subtitle passage too long to display legibly")
    stride=f.size+15
    box_height=len(lines)*stride+32
    y=1385-(len(lines)-1)*stride//2
    d.rounded_rectangle((72,y-14,1008,y+box_height),radius=24,fill=(6,10,17,162))
    for j,line in enumerate(lines):
        d.text((540,y+10+j*stride),line,font=f,fill=(255,255,255),anchor="mt")
    out=TMP/f'overlay-{index:03d}.png'
    im.save(out)
    return out

def expressive_profile(text, index, total, slot):
    """Clear, credible Brazilian biblical reading with varied rhetorical intention.

    A good orator avoids stretching every syllable. Keep the voice's natural
    pitch and speech rate, reserving small changes for meaningful transitions.
    """
    clean=text.strip().lower()
    if slot=="monday":
        speeds=(0.99,1.00,0.98,1.02,0.99,1.00)
        return {"speed":speeds[index%len(speeds)],"intent":"narrativa natural"}
    if clean.startswith(("não temas", "esforça-te", "espera no senhor")):
        return {"speed":0.98,"intent":"convicção, sem gritar"}
    if clean.startswith(("porque eu estou", "o senhor é meu", "o senhor é o meu")):
        return {"speed":1.00,"intent":"acolhimento"}
    if clean.startswith(("não te assombres", "aquietai-vos")):
        return {"speed":0.97,"intent":"firmeza respeitosa"}
    if clean.startswith(("porque eu sou", "deus é o nosso")):
        return {"speed":0.97,"intent":"afirmação"}
    if "eu te esforço" in clean or "te sustento" in clean:
        return {"speed":1.01,"intent":"crescimento e esperança"}
    if index==total-1:
        return {"speed":0.98,"intent":"fecho solene"}
    return {"speed":(0.99,1.01,0.98,1.00)[index%4],"intent":"fluência natural"}


def breath_after(text, index, total, slot):
    """Punctuation-informed pauses, never a mechanical delay after each phrase."""
    if index==total-1:
        return 0.52 if slot!="monday" else 0.36
    ending=text.rstrip()
    if ending.endswith((".", "!", "?")):
        return 0.39
    if ending.endswith((":",";")):
        return 0.30
    if ending.endswith(","):
        return 0.20
    return 0.16 if index%3 else 0.23


def speech(segments,slot):
    """TTS as natural 24 kHz source; preserve pitch and word articulation.

    Main improvements over Oratoria 5.0:
    - no manual resampling that shifts the male voice's pitch;
    - faster, closer-to-natural inference speech instead of blanket slow-down;
    - modest low-mid cleanup and consonant clarity without harsh high boost;
    - no loudness normalization per phrase (normalize once on final narration);
    - PCM 24-bit intermediate, AAC 192 kbps at 48 kHz final output.
    """
    pipeline=KPipeline(lang_code="p",repo_id="hexgrad/Kokoro-82M",device="cpu")
    sounds=[]
    for i,text in enumerate(segments):
        profile=expressive_profile(text,i,len(segments),slot)
        chunks=[]
        for part in pipeline(text,voice="pm_alex,pm_santa",speed=profile["speed"]):
            if part.audio is not None:
                chunks.append(np.asarray(part.audio,dtype=np.float32))
        if not chunks:
            raise RuntimeError("TTS did not generate narration")
        raw=TMP/f'raw-{i:03}.wav'
        fixed=TMP/f'voice-{i:03}.wav'
        sf.write(raw,np.concatenate(chunks),24000,subtype="PCM_24")
        samples=sf.info(raw).frames
        duration=samples/24000
        if not 0.3<duration<60:
            raise RuntimeError(f"Unexpected TTS segment length: {duration:.2f}s")
        # Do not alter pitch via asetrate. Moderate compression avoids a
        # robotic, consistently loud delivery. Natural pauses remain audible.
        filters=("highpass=f=65,"
                 "equalizer=f=245:t=q:w=1:g=-1.3,"
                 "equalizer=f=3050:t=q:w=0.9:g=1.45,"
                 "lowpass=f=10800,"
                 "acompressor=threshold=0.20:ratio=1.28:attack=24:release=190,"
                 "afade=t=in:st=0:d=0.024,"
                 f"afade=t=out:st={max(0.0,duration-0.045):.3f}:d=0.045")
        run(["ffmpeg","-y","-v","error","-i",str(raw),"-af",filters,
             "-ar","48000","-ac","1","-c:a","pcm_s24le",str(fixed)])
        info=sf.info(fixed)
        fixed_duration=info.frames/info.samplerate
        if not 0.30<fixed_duration<60:
            raise RuntimeError("Narration processing produced invalid duration")
        pause=breath_after(text,i,len(segments),slot)
        sounds.append((fixed,fixed_duration,pause,profile))
    return sounds


def select_soundtrack(seconds, style, date):
    """Use a fully cleared hymn recording if present, otherwise original music.

    The manifest requires independent checks for the musical composition and
    the recorded performance. A recording with a recognizable hymn arrangement
    must not be reused without the required permissions.
    """
    manifest=json.loads(Path("assets/music/approved_hymns.json").read_text(encoding="utf-8"))
    approved=manifest.get("approved_tracks",[])
    candidates=[]
    for entry in approved:
        if entry.get("rights_reviewed") is not True:
            continue
        required=("title","composer","composition_license",
                  "composition_evidence_url","recording_owner","recording_license",
                  "recording_evidence_url","release_tag","asset_name","sha256")
        if not all(entry.get(k) for k in required):
            continue
        path=Path("branding/licensed_hymns")/entry["asset_name"]
        if not path.is_file():
            raise RuntimeError("Licensed hymn listed but audio asset is absent")
        with path.open("rb") as fd:
            if hashlib.file_digest(fd,"sha256").hexdigest()!=entry["sha256"]:
                raise RuntimeError("Licensed hymn audio checksum mismatch")
        # Avoid music stopping abruptly: loop a verified instrumental file.
        candidates.append((path,entry))
    if candidates:
        path,record=candidates[(date-dt.date(2026,12,1)).days%len(candidates)]
        out=TMP/"approved-hymn-soundtrack.wav"
        run(["ffmpeg","-y","-v","error","-stream_loop","-1","-i",str(path),
             "-t",str(seconds),"-af","afade=t=in:st=0:d=1,"
                                  f"afade=t=out:st={max(0,seconds-2):.3f}:d=2",
             "-ar","16000","-ac","1",str(out)])
        info={"kind":"licensed_hymn_instrumental","title":record["title"],
              "composer":record["composer"],"composition_license":record["composition_license"],
              "recording_license":record["recording_license"],
              "composition_evidence_url":record["composition_evidence_url"],
              "recording_evidence_url":record["recording_evidence_url"]}
        return out,info
    output=devotional_instrumental(seconds,style,date)
    return output,{"kind":"original_devotional_instrumental",
                   "title":"Instrumental devocional original (não é hino específico da Harpa Cristã)",
                   "composer":"Mente Inabalável (síntese programática)",
                   "rights":"Composição e gravação sintetizadas pelo projeto"}


def devotional_instrumental(seconds, style, date):
    """Original soft hymn-like accompaniment. Not an existing Harpa Cristã hymn.

    No copyrighted MIDI, melody, recording or reference arrangement is used.
    Warm organ harmonics and restrained bell over a newly synthesized progression.
    """
    rate=16000
    output=TMP/"instrumental-original.wav"
    chords={
      "contemplativo":((110.,130.81,164.81),(98.,123.47,146.83),(87.31,110.,130.81),(82.41,103.83,130.81)),
      "impacto":((98.,123.47,146.83),(82.41,103.83,123.47),(110.,130.81,164.81),(87.31,110.,146.83)),
      "esperanca":((130.81,164.81,196.),(110.,146.83,174.61),(98.,130.81,164.81),(110.,146.83,196.)),
      "reflexao":((82.41,98.,123.47),(73.42,92.50,110.),(65.41,82.41,98.),(73.42,92.50,123.47)),
    }[style]
    seed=(date-dt.date(2026,12,1)).days
    with wave.open(str(output),"wb") as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(rate)
        for start in range(0,int(seconds*rate),rate):
            samples=array.array("h")
            for i in range(start,min(start+rate,int(seconds*rate))):
                t=i/rate
                chord=chords[int(t/7.5+seed%4)%4]
                env=min(1.,t/1.4,max(0.,(seconds-t)/2.0))
                core=sum(.58*math.sin(2*math.pi*f*t)+
                         .21*math.sin(4*math.pi*f*t)+
                         .06*math.sin(6*math.pi*f*t) for f in chord)/3.
                bell=.08*math.sin(2*math.pi*chord[(int(t/3)+seed)%3]*4*t)*max(0.,1.-(t%3)/3.)
                value=(core+bell)*env
                samples.append(int(max(-32760,min(32760,950*value))))
            if sys.byteorder!="little":samples.byteswap()
            wav.writeframes(samples.tobytes())
    return output


def clip_scene(video_file,caption,voice,duration,pause,idx,reference,slot,direction,offset):
    """Render a Pexels photograph with subtle Ken Burns movement in native Full HD."""
    layer=overlay(caption,reference,slot,idx)
    dest=TMP/f'scene-{idx:03d}.mp4'
    length=math.ceil((duration+pause)*24)/24
    grade=direction["grade"]
    contrast=float(grade["contrast"])
    saturation=float(grade["saturation"])
    brightness=float(grade["brightness"])
    if Path(video_file).suffix.lower() not in (".jpg",".jpeg",".png"):
        raise RuntimeError("Expected a Pexels photograph for the cinematic scene")
    crop_x=f"(in_w-out_w)*{float(direction['crop_anchor']):.3f}"
    # Vertical crop, then a restrained 1.0x to 1.08x camera push.
    # The imagery is not stretched, and the original still is credited.
    filters=("[0:v]scale=1230:2190:force_original_aspect_ratio=increase,"
             f"crop=1080:1920:x={crop_x}:y=(in_h-out_h)/2,"
             "zoompan=z='min(zoom+0.0005,1.08)':"
             "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=24,"
             f"eq=contrast={contrast:.3f}:saturation={saturation:.3f}:brightness={brightness:.3f}[bg];"
             "[bg][1:v]overlay=0:0:shortest=0:format=auto,format=yuv420p[v]")
    run(["ffmpeg","-y","-v","error","-loop","1","-framerate","24","-i",str(video_file),
         "-loop","1","-i",str(layer),"-i",str(voice),"-filter_complex",filters,
         "-map","[v]","-map","2:a:0","-af","apad","-t",str(length),
         "-r","24","-c:v","libx264","-preset","veryfast","-crf","21",
         "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000",
         "-ac","1",str(dest)])
    return dest,length


def ending(reference_movie):
    if not reference_movie.is_file(): raise RuntimeError("Approved outro reference missing")
    total=float(probe(reference_movie)["format"]["duration"])
    if total<5:raise RuntimeError("Approved outro source too short")
    dest=TMP/"closing-logo.mp4"
    run(["ffmpeg","-y","-v","error","-ss",str(total-2.3),"-i",str(reference_movie),
         "-f","lavfi","-i","anullsrc=r=48000:cl=mono",
         "-vf","scale=1080:1920,fps=24,format=yuv420p","-t","2.3",
         "-map","0:v","-map","1:a","-c:v","libx264","-preset","veryfast",
         "-crf","21","-c:a","aac","-b:a","192k","-ar","48000","-ac","1",str(dest)])
    return dest,2.3

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--slot",required=True,choices=("monday","tuesday","wednesday","thursday","friday","saturday","sunday"))
    parser.add_argument("--date",help="YYYY-MM-DD in Brasília; defaults to local today")
    parser.add_argument("--approved-outro",default="branding/approved.mp4")
    args=parser.parse_args()
    local=dt.datetime.now(ZoneInfo("America/Sao_Paulo"))
    date=dt.date.fromisoformat(args.date) if args.date else local.date()
    target_day={"monday":0,"tuesday":1,"wednesday":2,"thursday":3,"friday":4,"saturday":5,"sunday":6}[args.slot]
    if date.weekday()!=target_day:
        raise RuntimeError("Selected slot differs from target date")
    choice,segments=load_content(args.slot,date)
    clips,credits=download_approved(date)
    sounds=speech_v7(segments,args.slot)
    visual_config=json.loads(Path("content/visual_direction.json").read_text(encoding="utf-8"))
    sources=[c["pexels_id"] for c in credits]
    directions=direction_plan(date,choice["id"],args.slot,
                              [x[1] for x in sounds],segments,sources,visual_config)
    visual_style=directions[0]["style"]
    clip_lookup=dict(zip(sources,clips))
    parts=[]
    elapsed=0.0
    captions=[]
    timeline=[]
    for i,(sentence,(voice,duration,pause,profile)) in enumerate(zip(segments,sounds)):
        direction=directions[i]
        footage=clip_lookup[direction["source_id"]]
        offset=0.0  # Pexels photographs have no playback timeline
        clip,length=clip_scene(footage,sentence,voice,duration,pause,i,
                               choice["reference"],args.slot,direction,offset)
        captions.append(f"{i+1}\n{stamp(elapsed)} --> {stamp(elapsed+duration)}\n{sentence}\n")
        timeline.append({"text":sentence,"start":round(elapsed,3),"end":round(elapsed+duration,3),
                         "clip_id":direction["source_id"],"visual_style":visual_style,
                         "shot_group":direction["group"],"crop_anchor":direction["crop_anchor"],
                         "source_offset_s":offset,"pause_after_s":pause,
                         "speaking_rate":profile["speed"],"oratory_intent":profile["intent"]})
        parts.append(clip)
        elapsed+=length
    outro,outro_length=ending(Path(args.approved_outro))
    parts.append(outro)
    listing=TMP/"segments.txt"
    listing.write_text("".join("file '"+p.name+"'\n" for p in parts),encoding="utf-8")
    intermediate=TMP/"joined.mp4"
    run(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(listing),
         "-c","copy",str(intermediate)])
    bed,soundtrack=select_soundtrack(elapsed+outro_length,visual_style,date)
    final=OUT/"mente-inabalavel.mp4"
    run(["ffmpeg","-y","-v","error","-i",str(intermediate),"-i",str(bed),
         "-filter_complex","[0:a]highpass=f=62,volume=1.0[voice];"
                           "[1:a]volume=0.20[music];"
                           "[voice][music]amix=inputs=2:duration=first:normalize=0,"
                           "loudnorm=I=-16:TP=-1.5:LRA=10[mix]",
         "-map","0:v","-map","[mix]","-c:v","copy","-c:a","aac",
         "-b:a","192k","-ar","48000","-movflags","+faststart",str(final)])
    run(["ffmpeg","-v","error","-i",str(final),"-f","null","-"])
    info=probe(final)
    seconds=float(info["format"]["duration"])
    streams=[x for x in info["streams"] if x.get("codec_type")=="video"]
    if len(streams)!=1 or (streams[0].get("width"),streams[0].get("height"))!=(1080,1920):
        raise RuntimeError("Final video is not 1080x1920 Full HD portrait")
    audios=[x for x in info["streams"] if x.get("codec_type")=="audio"]
    if not audios or int(audios[0].get("sample_rate",0))!=48000:
        raise RuntimeError("Final audio must have 48 kHz sampling")
    if args.slot!="monday" and not 7<=seconds<=120:
        raise RuntimeError(f"Unexpected Short duration {seconds:.2f}")
    if args.slot=="monday" and not 130<=seconds<=540:
        raise RuntimeError(f"Unexpected long-form duration {seconds:.2f}")

    with final.open("rb") as fd: sha=hashlib.file_digest(fd,"sha256").hexdigest()
    title=(choice["title"]+" | "+choice["reference"]+" #Shorts"
           if args.slot!="monday" else choice["title"]+" | Histórias da Bíblia")
    description=(f"{choice['reference']} — {PUBLIC_DOMAIN_EDITION}, com grafia atualizada.\n"
                 f"Fonte do texto bíblico: {choice['source_url']}\n"
                 "Mente Inabalável — Domine sua mente. Transforme sua vida.\n"
                 "Narração por IA; instrumental devocional original, sem reproduzir hino protegido.\n")
    if args.slot=="monday":
        description+="Narrativa original baseada na passagem bíblica indicada; não é transcrição literal da tradução.\n"
    else:
        description+="#Bíblia #Versículos #Fé #Shorts\n"
    (OUT/"mente-inabalavel.srt").write_text("\n".join(captions),encoding="utf-8")
    (OUT/"soundtrack.json").write_text(json.dumps(soundtrack,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"credits.json").write_text(json.dumps(credits,ensure_ascii=False,indent=2),encoding="utf-8")
    metadata={"approved":False,"rights_cleared":False,
              "channel_id":APPROVED_CHANNEL,"format":"long_biblical_story" if args.slot=="monday" else "bible_verse_short",
              "slot":args.slot,"service_date":str(date),"translation":PUBLIC_DOMAIN_EDITION,
              "title":title[:100],"description":description,
              "video_sha256":sha,"script_id":choice["id"],"reference":choice["reference"],
              "source_url":choice["source_url"],"duration_seconds":round(seconds,2),
              "approval_status":"PENDING HUMAN REVIEW: exact MP4, captions, rights and voice",
              "voice_profile":"Oratória Impacto 7.0 — voz masculina consistente, dicção clara, ritmo narrativo e pausas expressivas",
              "visual_style":visual_style,
              "visual_source_count":len(set(x["source_id"] for x in directions)),
              "visual_provider":"Pexels",
              "music_style":soundtrack["kind"],"music_provenance":soundtrack}
    (OUT/"metadata.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding="utf-8")
    (OUT/"timeline.json").write_text(json.dumps(timeline,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"status":"READY_FOR_REVIEW","title":title,"slot":args.slot,
                      "sha256":sha,"duration":round(seconds,2)},ensure_ascii=False))
    summary=os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary,"a",encoding="utf-8") as f:
            f.write(f"## Vídeo bíblico — Aguardando revisão\n\n**{title}**\n\n"
                    f"Data: {date} | Duração: {seconds:.1f}s\n\n"
                    f"SHA-256: \`{sha}\`\n\n"
                    "A arte, o texto, a voz e os direitos devem ser revisados antes da publicação. "
                    "O arquivo NÃO foi enviado ao YouTube.\n")

if __name__=="__main__":
    try: main()
    except Exception as exc:
        sys.exit(f"Bible production failed safely: {type(exc).__name__}: {exc}")

# Expressive oratory smoke-test trigger: 2026-12-01, draft approval remains closed.

# Visual diversity and instrumental-license safe rendering smoke-test (2026-12-03).

# Oratoria Impacto 6.0 and Full HD portrait regression test.
