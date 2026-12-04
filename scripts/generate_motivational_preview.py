"""Independent motivational Short preview: NEVER uploads or schedules.

The author's original motivational script contains no biblical verse.
It reuses the channel's approved Oratoria Impacto 7.0 narrator, a curated
Pexels image catalog and a newly synthesized instrumental score.
"""
import datetime as dt
import hashlib
import json
import math
import subprocess
import textwrap
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image,ImageDraw,ImageFont
from voice_impacto7 import speech_v7

ROOT=Path("output/motivational-preview")
ROOT.mkdir(parents=True,exist_ok=True)
MEDIA=ROOT/"media"
MEDIA.mkdir(exist_ok=True)
CHANNEL="Mente Inabalável"
TITLE="ACORDA ANTES QUE SEJA TARDE"

STORY=[
 {"line":"Acorda. O tempo não vai parar só porque você está esperando a coragem chegar.","heading":"ACORDA.","photo":0},
 {"line":"Quantas vezes você prometeu que amanhã seria diferente? E quantas vezes entregou mais um dia às mesmas desculpas?","heading":"QUANTOS AMANHÃS?","photo":4},
 {"line":"O que mais dói não é fracassar. É perceber que você desistiu de tentar antes mesmo de começar.","heading":"A DOR DE DESISTIR","photo":2},
 {"line":"Enquanto você adia, o seu futuro paga a conta. Ninguém pode dar o primeiro passo por você.","heading":"O TEMPO COBRA.","photo":3},
 {"line":"Não espere motivação. Levante com medo. Comece cansado. Faça o que precisa ser feito.","heading":"LEVANTE. COMECE.","photo":1},
 {"line":"Disciplina não aparece quando tudo está fácil. Ela nasce quando você decide continuar, mesmo no dia mais difícil.","heading":"ESCOLHA CONTINUAR.","photo":5},
 {"line":"Você não precisa mudar sua vida inteira hoje. Precisa parar de fugir da primeira atitude.","heading":"UMA DECISÃO.","photo":0},
 {"line":"O relógio está correndo. A sua próxima escolha começa agora. Acorda. Mude hoje.","heading":"MUDE HOJE.","photo":4}
]


def execute(argv,timeout=360):
    subprocess.run(argv,check=True,timeout=timeout)


def probe(path):
    return json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],text=True,timeout=30))


def fetch_approved_images():
    data=json.loads(Path("assets/footage/approved_pexels.json").read_text(encoding="utf-8"))
    photos=data["photos"]
    if len(photos)<6:
        raise RuntimeError("The vetted Pexels catalog is incomplete")
    images=[]
    credits=[]
    for item in photos:
        if item.get("rights_reviewed") is not True:
            raise RuntimeError("Unapproved photograph")
        url=item["image_url"]
        parsed=urllib.parse.urlparse(url)
        if parsed.scheme!="https" or parsed.hostname!="images.pexels.com":
            raise RuntimeError("Only Pexels's curated CDN URLs are permitted")
        path=MEDIA/f"pexels-{item['id']}.jpg"
        req=urllib.request.Request(url,headers={"User-Agent":"MenteInabalavelMotivationalPreview/1.0"})
        with urllib.request.urlopen(req,timeout=75) as resp:
            if urllib.parse.urlparse(resp.url).hostname!="images.pexels.com":
                raise RuntimeError("Unapproved image redirect")
            with path.open("wb") as out:
                total=0
                while True:
                    part=resp.read(65536)
                    if not part:break
                    total+=len(part)
                    if total>24000000:raise RuntimeError("Image exceeds download cap")
                    out.write(part)
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            if min(im.size)<1080:raise RuntimeError("Pexels image is not high resolution")
        images.append(path)
        credits.append({"name":item["label"],"author":item["author"],"url":item["source"],
                        "license":data["license"],"license_url":data["license_url"]})
    return images,credits


def text_overlay(line,heading,index):
    im=Image.new("RGBA",(1080,1920),(0,0,0,0))
    d=ImageDraw.Draw(im)
    # A transparent lower-third is part of the production graphic, not an image license.
    for y in range(1040,1920,7):
        strength=int(195*(y-1040)/880)
        d.rectangle((0,y,1080,min(y+6,1920)),fill=(5,8,14,strength))
    d.rounded_rectangle((65,125,550,202),radius=15,fill=(0,0,0,125))
    regular="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    d.text((88,147),"MENTE INABALÁVEL",font=ImageFont.truetype(bold,34),fill=(242,200,104))
    hfont=ImageFont.truetype(bold,59)
    d.text((73,1170),heading,font=hfont,fill=(244,198,87),stroke_width=1,stroke_fill=(4,4,4))
    size=50
    while True:
        f=ImageFont.truetype(regular,size)
        words=line.split()
        lines=[]
        current=""
        for word in words:
            candidate=(current+" "+word).strip()
            if d.textbbox((0,0),candidate,font=f)[2]>920 and current:
                lines.append(current)
                current=word
            else:
                current=candidate
        if current:lines.append(current)
        if len(lines)<=6 and size>=38:break
        size-=2
    row_height=size+17
    for j,row in enumerate(lines):
        d.text((74,1280+j*row_height),row,font=f,fill=(252,252,251))
    d.rounded_rectangle((74,1830,262,1840),radius=5,fill=(244,194,80))
    result=MEDIA/f"caption-{index:02}.png"
    im.save(result)
    return result


def score(duration):
    """A newly synthesized, generic minor-chord score; no sampled music or hymns."""
    sr=16000
    n=int(math.ceil((duration+1)*sr))
    audio=np.zeros(n,dtype=np.float32)
    chords=[[110.00,130.81,164.81],[87.31,110.00,130.81],
            [130.81,164.81,196.00],[98.00,123.47,146.83]]
    chord_seconds=8.0
    for start in np.arange(0,duration+1,chord_seconds):
        idx=int(start*sr)
        end=min(n,idx+int((chord_seconds+1)*sr))
        if idx>=end:continue
        t=np.arange(end-idx,dtype=np.float32)/sr
        frequencies=chords[int(start/chord_seconds)%len(chords)]
        voice=np.zeros_like(t)
        for freq in frequencies:
            voice+=(np.sin(2*np.pi*freq*t)+0.24*np.sin(4*np.pi*freq*t))/len(frequencies)
        # Soft swells and a restrained beat to build dramatic energy.
        envelope=np.minimum(1,t/1.6)*np.minimum(1,(end-idx-np.arange(end-idx))/float(sr))
        audio[idx:end]+=0.13*voice*envelope.astype(np.float32)
    # Original low rhythmic pulse grows towards the turning point.
    for second in np.arange(0,duration,1.25):
        idx=int(second*sr)
        length=min(4500,n-idx)
        if length<=0:break
        t=np.arange(length,dtype=np.float32)/sr
        pulse=0.04*np.sin(2*np.pi*70*t)*np.exp(-t*18)
        audio[idx:idx+length]+=pulse*min(1,0.20+second/max(1,duration))
    t=np.arange(n)/sr
    audio*=np.minimum(1,t/1.4)*np.minimum(1,(n-np.arange(n))/(sr*2.2))
    audio=np.clip(audio,-0.7,0.7)
    path=MEDIA/"original-motivational-score.wav"
    sf.write(path,audio,sr,subtype="PCM_16")
    return path


def main():
    images,credits=fetch_approved_images()
    spoken=speech_v7([item["line"] for item in STORY],"monday")
    segments=[]
    audio=[]
    elapsed=0.0
    for i,(entry,(wav,dur,pause,profile)) in enumerate(zip(STORY,spoken)):
        if dur<=0:raise RuntimeError("Invalid TTS duration")
        data,sr=sf.read(wav,dtype="float32")
        if sr!=48000:raise RuntimeError("Unexpected TTS sample rate")
        if data.ndim>1:data=data.mean(axis=1)
        audio.append(data)
        hold=round(pause*48000)
        audio.append(np.zeros(hold,dtype=np.float32))
        length=(len(data)+hold)/48000
        segments.append((length,entry))
        elapsed+=length
    voice=MEDIA/"narration-7.wav"
    sf.write(voice,np.concatenate(audio),48000,subtype="PCM_24")
    music=score(elapsed)
    parts=[]
    timeline=[]
    begin=0.0
    for i,(length,entry) in enumerate(segments):
        source=images[entry["photo"]]
        layer=text_overlay(entry["line"],entry["heading"],i)
        frames=max(24,math.ceil(length*24))
        part=MEDIA/f"scene-{i:02}.mp4"
        # Fixed crop and one restrained camera push, portrait 1080x1920.
        vf=("[0:v]scale=1160:2060:force_original_aspect_ratio=increase,"
            "crop=1080:1920:x=(in_w-out_w)/2:y=(in_h-out_h)/2,"
            "zoompan=z='min(zoom+0.00038,1.055)':"
            "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=24,"
            "eq=contrast=1.10:saturation=1.04:brightness=-0.012[bg];"
            "[bg][1:v]overlay=0:0:shortest=0:format=auto,format=yuv420p[v]")
        execute(["ffmpeg","-y","-v","error","-loop","1","-framerate","24","-i",str(source),
                 "-loop","1","-i",str(layer),"-filter_complex",vf,
                 "-map","[v]","-frames:v",str(frames),"-r","24",
                 "-c:v","libx264","-preset","ultrafast","-crf","23",
                 "-pix_fmt","yuv420p","-threads","2",str(part)],timeout=360)
        parts.append(part)
        timeline.append({"start":round(begin,2),"end":round(begin+length,2),
                         "text":entry["line"],"image_url":credits[entry["photo"]]["url"]})
        begin+=length
    listing=MEDIA/"parts.txt"
    listing.write_text("".join("file '"+str(p.resolve())+"'\n" for p in parts),encoding="utf-8")
    joined=MEDIA/"joined.mp4"
    execute(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",str(listing),
             "-c","copy",str(joined)],timeout=200)
    video=ROOT/"mente-inabalavel-acorda-antes-que-seja-tarde.mp4"
    execute(["ffmpeg","-y","-v","error","-i",str(joined),"-i",str(voice),
             "-i",str(music),
             "-filter_complex","[1:a]highpass=f=62,volume=1.0[v];"
                               "[2:a]volume=0.52[m];"
                               "[v][m]amix=inputs=2:duration=first:normalize=0,"
                               "loudnorm=I=-16:TP=-1.5:LRA=10[a]",
             "-map","0:v:0","-map","[a]","-c:v","copy","-c:a","aac",
             "-b:a","192k","-ar","48000","-movflags","+faststart",
             "-t",str(elapsed),str(video)],timeout=240)
    info=probe(video)
    vs=[s for s in info["streams"] if s.get("codec_type")=="video"]
    au=[s for s in info["streams"] if s.get("codec_type")=="audio"]
    length=float(info["format"]["duration"])
    if not vs or (vs[0].get("width"),vs[0].get("height"))!=(1080,1920):
        raise RuntimeError("Preview not in native Full HD portrait")
    if not au or length<30 or length>150:
        raise RuntimeError("Unusable preview duration or sound")
    with video.open("rb") as f:sha=hashlib.file_digest(f,"sha256").hexdigest()
    metadata={"title":TITLE,"channel":CHANNEL,"format":"cinematic-motivational-short",
              "purpose":"PRIVATE DEMO FOR HUMAN REVIEW, NOT AUTOMATED PUBLICATION",
              "narration":"Oratória Impacto 7.0",
              "no_bible_verses":True,"original_music":True,
              "approved":False,"rights_cleared":False,
              "duration_seconds":length,"video_sha256":sha,
              "sources":credits,"timeline":timeline}
    (ROOT/"metadata.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding="utf-8")
    execute(["ffmpeg","-y","-v","error","-ss","3","-i",str(video),
             "-frames:v","1",str(ROOT/"previa.jpg")],timeout=30)
    print(json.dumps({"video":str(video),"duration":round(length,1),"sha256":sha,
                      "size_bytes":video.stat().st_size,"status":"DEMO_ONLY"},ensure_ascii=False))


if __name__=="__main__":
    main()
