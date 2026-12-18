"""Render two narrative AI-image pilots for review, never for automatic upload."""
import argparse
import datetime as dt
import gc
import hashlib
import json
import math
import os
import re
import subprocess as sp
import textwrap
from pathlib import Path

MODEL = "stable-diffusion-v1-5/stable-diffusion-v1-5"
ADAPTER = "latent-consistency/lcm-lora-sdv1-5"
W, H, FPS = 1080, 1920, 24
SOURCE_W, SOURCE_H = 512, 912

def run(args):
    sp.run([str(x) for x in args], check=True, timeout=1200)

def probe(path):
    return json.loads(sp.check_output(["ffprobe","-v","error","-show_streams",
        "-show_format","-of","json",str(path)], text=True, timeout=60))

def sha(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def stamp(seconds):
    ms = round(seconds*1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"

def phrase_groups(text):
    # Keep each cue comfortably within two short lines; use actual TTS duration.
    result, current = [], ""
    for word in text.split():
        next_text = (current + " " + word).strip()
        if current and (len(next_text) > 53 or current.endswith((".", "!", "?", ";"))):
            result.append(current)
            current = word
        else:
            current = next_text
    if current:
        result.append(current)
    return result

def gen_images(scenes, folder, kind, alternates):
    import torch
    from diffusers import StableDiffusionPipeline, LCMScheduler
    from PIL import Image, ImageStat
    torch.set_num_threads(min(4, os.cpu_count() or 1))
    torch.set_num_interop_threads(1)
    pipe = StableDiffusionPipeline.from_pretrained(MODEL, torch_dtype=torch.float32,
        use_safetensors=True, low_cpu_mem_usage=True)
    pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
    pipe.load_lora_weights(ADAPTER)
    pipe.fuse_lora()
    pipe.to("cpu")
    images = []
    if pipe.safety_checker is None:
        raise RuntimeError("Image safety checker unavailable")
    identity = ("elderly gray-bearded Daniel, ancient Persian-era Babylon"
        if kind=="biblico" else "adult Brazilian man, short dark hair, light brown skin")
    for i, (narration, scene) in enumerate(scenes):
        # Each alternative is a separately composed, family-friendly depiction
        # of the same narrative beat. Never use a rejected image.
        prompt_candidates=[scene, alternates[i]]
        seed_base = (62016 if kind=="biblico" else 83016) + i*1009
        image = None
        for attempt, composition in enumerate(prompt_candidates):
            seed=seed_base+attempt*101
            context = "ancient Persian-era Babylon" if kind=="biblico" and i==3 else identity
            prompt=f"Cinematic film photograph, {context}. {composition}. Fully clothed, vertical portrait."
            token_count=len(pipe.tokenizer(prompt, truncation=False)["input_ids"])
            if token_count>pipe.tokenizer.model_max_length:
                raise RuntimeError(f"Scene {i+1} prompt too long: {token_count}")
            result = pipe(prompt, width=SOURCE_W, height=SOURCE_H, num_inference_steps=6,
                guidance_scale=1.0, generator=torch.Generator(device="cpu").manual_seed(seed))
            if result.nsfw_content_detected is None or any(result.nsfw_content_detected):
                print(f"Scene {i+1}: rejected by active safety checker; discarding image.",flush=True)
                continue
            candidate = result.images[0].convert("RGB")
            if candidate.size != (SOURCE_W,SOURCE_H) or max(ImageStat.Stat(candidate).stddev) < 8:
                print(f"Scene {i+1}: invalid image discarded.",flush=True)
                continue
            image=candidate
            break
        if image is None:
            raise RuntimeError(f"Scene {i+1}: no acceptable family-friendly image; review required")
        path = folder/f"scene-{i+1:02}.png"
        image.save(path)
        images.append({"scene":i+1,"narration":narration,"prompt":prompt,"seed":seed,
            "file":path.name,"sha256":sha(path),"native_size":list(image.size),
            "model":MODEL,"adapter":ADAPTER,"safety_check":"passed","composition_attempt":attempt+1})
        print("AI image ready:",path,flush=True)
    if len({i["sha256"] for i in images}) != len(scenes):
        raise RuntimeError("Duplicate generated image")
    del pipe
    gc.collect()
    return images

def trim_tts_edges(signal, samplerate=24000):
    """Remove TTS-generated edge silence without touching the spoken waveform.

    Keep 30 ms context on both sides of detected speech. Work on the dry
    narration, before mixing music. Never force pauses at image/caption cuts.
    """
    import numpy as np
    x=np.asarray(signal,dtype=np.float32)
    if x.ndim!=1 or not len(x) or not np.isfinite(x).all():
        raise RuntimeError("Invalid dry narration")
    hop=max(1,round(.010*samplerate))
    padded=np.pad(x,(0,(-len(x))%hop))
    rms=np.sqrt(np.mean(padded.reshape(-1,hop)**2,axis=1))
    peak=float(np.max(rms))
    if peak<.001:
        raise RuntimeError("Dry narration contains no speech")
    threshold=max(1e-5,min(.0008,peak*.003))
    activity=np.flatnonzero(rms>=threshold)
    guard=round(.035*samplerate)
    start=max(0,int(activity[0])*hop-guard)
    end=min(len(x),(int(activity[-1])+1)*hop+guard)
    result=x[start:end].copy()
    if len(result)<round(.10*samplerate):
        raise RuntimeError("Trimmed narration too short")
    return result


def natural_gap(text):
    """Pauses follow punctuation and cadence, not scene boundaries."""
    ending=text.rstrip()
    if ending.endswith((".", "!", "?")):
        return .16
    if ending.endswith((";",":",",")):
        return .085
    return .04


def synthesize(scenes, work, kind):
    import soundfile as sf
    import numpy as np
    from kokoro import KPipeline
    pipeline=KPipeline(lang_code="p",repo_id="hexgrad/Kokoro-82M",device="cpu")
    voice = "pm_alex" if kind=="biblico" else "pm_alex,pm_santa"
    master, timing, srt = [], [], []
    position=0
    for index, (text,_) in enumerate(scenes):
        parts, cues=[],[]
        stage_start=position
        for cue in phrase_groups(text):
            speed=(1.00 if kind=="biblico" else 1.02)
            if index==0 or index==len(scenes)-1:
                speed=.98
            chunks=[np.asarray(p.audio,dtype=np.float32) for p in pipeline(cue,voice=voice,speed=speed) if p.audio is not None]
            if not chunks:
                raise RuntimeError("No narration")
            audio=trim_tts_edges(np.concatenate(chunks))
            if not np.isfinite(audio).all() or len(audio)<2400 or np.max(np.abs(audio))<.001:
                raise RuntimeError("Invalid narration")
            start=position
            parts.append(audio)
            position+=len(audio)/24000
            cues.append((start-stage_start,position-stage_start,cue))
            srt.append((start,position,cue))
            pause=np.zeros(round(24000*natural_gap(cue)),dtype=np.float32)
            parts.append(pause)
            position+=len(pause)/24000
        length_frames=math.ceil((position-stage_start-1e-9)*FPS)
        length=length_frames/FPS
        audio=np.concatenate(parts)
        extra = round(length*24000)-len(audio)
        audio=np.pad(audio,(0,max(0,extra)))
        position=stage_start+length
        raw=work/f"raw-{index:02}.wav"
        fixed=work/f"voice-{index:02}.wav"
        sf.write(raw,audio,24000,subtype="PCM_16")
        # Preserve the selected voice profile. Motivational v4.7 uses its established pitch chain.
        filters=("highpass=f=58,equalizer=f=250:t=q:w=1:g=-0.8,"
            "equalizer=f=2900:t=q:w=0.85:g=1.1,acompressor=threshold=0.25:ratio=1.16:attack=30:release=210,alimiter=limit=0.96:level=disabled"
            if kind=="biblico" else
            "asetrate=23400,aresample=24000,atempo=1.025641,highpass=f=75,equalizer=f=160:t=q:w=0.8:g=1,equalizer=f=300:t=q:w=1:g=-1.5,equalizer=f=2800:t=q:w=1:g=1.2,acompressor=threshold=0.20:ratio=1.7:attack=25:release=130,loudnorm=I=-16:TP=-2:LRA=9")
        run(["ffmpeg","-v","error","-y","-i",raw,"-af",filters,"-ar","48000","-ac","1","-c:a","pcm_s16le",fixed])
        timing.append({"frames":length_frames,"duration":length,"cues":cues,"voice_file":str(fixed),"scene":index+1})
    return timing,srt,voice

def write_srt(path,cues):
    rendered=[]
    for i,(start,end,caption) in enumerate(cues,1):
        if end<=start:
            raise ValueError("Invalid subtitle time")
        lines="\n".join(textwrap.wrap(caption, width=30,break_long_words=False,break_on_hyphens=False))
        rendered.append(f"{i}\n{stamp(start)} --> {stamp(end)}\n{lines}\n")
    path.write_text("\n".join(rendered),encoding="utf-8")

def render_clip(image,wav,subtitle,frames,out):
    duration=frames/FPS
    # Overscale, then gentle center zoom, no bars or stretching.
    vf=("scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
        f"zoompan=z='1+0.055*on/{max(1,frames-1)}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps={FPS},"
        "setsar=1,format=yuv420p,"
        f"subtitles={subtitle}:force_style='FontName=DejaVu Sans,FontSize=15,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00141414,BorderStyle=1,Outline=1.5,Shadow=0,Alignment=2,MarginV=90,MarginL=35,MarginR=50'")
    run(["ffmpeg","-v","error","-y","-threads","2","-filter_threads","2","-i",image,
        "-i",wav,"-map","0:v:0","-map","1:a:0","-vf",vf,"-af","apad",
        "-t",f"{duration:.6f}","-c:v","libx264","-threads","2","-preset","veryfast",
        "-crf","19","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000","-ac","1",out])

def join_mix(clips, music, out, work):
    listing=work/"concat.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in clips),encoding="utf-8")
    joined=work/"joined.mp4"
    run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",listing,"-c","copy",joined])
    run(["ffmpeg","-v","error","-y","-i",joined,"-i",music,"-filter_complex",
        "[0:a]volume=1[v];[1:a]volume=0.23[m];[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=disabled[a]",
        "-map","0:v:0","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k",
        "-ar","48000","-movflags","+faststart",out])

def validate_video(out, srt, planned):
    data=probe(out)
    video=next(x for x in data["streams"] if x["codec_type"]=="video")
    audio=next(x for x in data["streams"] if x["codec_type"]=="audio")
    duration=float(data["format"]["duration"])
    if (video["width"],video["height"])!=(W,H) or video["codec_name"]!="h264" or audio["codec_name"]!="aac":
        raise RuntimeError("Wrong output format")
    if not 15<=duration<=65 or abs(duration-planned)>.8 or not srt.stat().st_size:
        raise RuntimeError(f"Unexpected duration {duration:.2f}s (planned {planned:.2f})")
    run(["ffmpeg","-v","error","-xerror","-i",out,"-map","0:v","-map","0:a","-f","null","-"])
    return {"width":W,"height":H,"duration_seconds":duration,"video_codec":"h264",
        "audio_codec":"aac","decode_ok":True,"sha256":sha(out),"bytes":out.stat().st_size}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--kind",choices=["biblico","motivacional"],required=True)
    args=parser.parse_args()
    kind=args.kind
    plan=json.loads(Path("content/shorts-v2/pilots.json").read_text(encoding="utf-8"))[kind]
    scenes=plan["scenes"]
    if len(scenes)<5 or not scenes[-1][0].endswith("Domine sua mente. Transforme sua vida."):
        raise RuntimeError("Narrative or slogan incomplete")
    root=Path("output/shorts-v2")/kind
    root.mkdir(parents=True,exist_ok=True)
    work=root/"work"
    work.mkdir(exist_ok=True)
    image_folder=root/"images"
    image_folder.mkdir(exist_ok=True)
    images=gen_images(scenes,image_folder,kind,plan['alternate_scene_prompts'])
    (root/"images.json").write_text(json.dumps(images,ensure_ascii=False,indent=2))
    timeline,cues,voice=synthesize(scenes,work,kind)
    full_srt=root/"legendas.srt"
    write_srt(full_srt,cues)
    clips=[]
    for item in timeline:
        index=item["scene"]-1
        subtitle=work/f"scene-{index:02}.srt"
        write_srt(subtitle,item["cues"])
        clip=work/f"clip-{index:02}.mp4"
        render_clip(image_folder/images[index]["file"],item["voice_file"],subtitle,item["frames"],clip)
        clips.append(clip)
    # Reuse the repository's rights-aware soundtrack selection (licensed hymn if present,
    # otherwise original instrumental rather than falsely labeling it Harpa Cristã).
    import generate_biblical_daily as bible
    bible.TMP=work
    planned=sum(x["duration"] for x in timeline)
    music, soundtrack=bible.select_soundtrack(planned,"esperanca" if kind=="biblico" else "impacto",dt.date.today())
    out=root/("Daniel_na_cova_dos_leoes_V2.mp4" if kind=="biblico" else "Ninguem_vira_salvar_voce_V2.mp4")
    join_mix(clips,music,out,work)
    validation=validate_video(out,full_srt,planned)
    metadata={"title":plan["title"],"version":"shorts-cinematograficos-v2",
        "source_reference":plan.get("reference"),"narration_language":"pt-BR","voice":voice,
        "narration_profile":"Oratoria Impacto 7 (base)" if kind=="biblico" else "Impacto Studio 4.7 (base)",
        "slogan":"Domine sua mente. Transforme sua vida.","soundtrack":soundtrack,"ai_image_count":len(images),
        "model_native_resolution":[SOURCE_W,SOURCE_H],"video":validation,
        "technical_validation":"passed","human_audiovisual_review":"pending",
        "limitations":"Image prompts and source files establish provenance, but narrative fit, character continuity, voice quality and subtitle legibility require human review. Full HD is output size, not native AI image size.",
        "timeline":[{"scene":t["scene"],"duration":t["duration"],"captions":t["cues"]} for t in timeline]}
    (root/"validation.json").write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(metadata,ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()
