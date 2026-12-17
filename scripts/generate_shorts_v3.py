"""SISEON cinematic pilot: curated high-resolution AI storyboard, sample-aligned cuts.
Review output only. No YouTube publishing, and no substitution with stock images.
"""
import argparse
import datetime as dt
import json
import math
import shutil
import textwrap
import wave
from pathlib import Path

from PIL import Image
from generate_shorts_v2 import W,H,FPS,run,probe,sha,synthesize,write_srt,validate_video

BASE=Path("content/shorts-v3")
SAMPLES_PER_FRAME=48000//FPS

def load_storyboard(kind, root):
    plan=json.loads((BASE/f"{kind}.json").read_text(encoding="utf-8"))
    shots=plan["shots"]
    if len(shots)<8 or shots[-1]["visual"]!="brand" or shots[-1]["narration"]!="Domine sua mente. Transforme sua vida.":
        raise ValueError("Need a scene-by-scene storyboard and final slogan")
    media=root/"images"
    media.mkdir(parents=True,exist_ok=True)
    provenance=[]
    image_hashes=set()
    for n,shot in enumerate(shots,1):
        src=BASE/shot["asset"]
        if not src.is_file() or not shot["narration"].strip() or not shot["description"].strip():
            raise ValueError(f"Missing scene {n}")
        with Image.open(src) as im:
            im.verify()
        with Image.open(src) as im:
            pixels=im.size
        if shot["visual"]=="ai_scene":
            if pixels[0]<850 or pixels[1]<1450 or not 0.53<=pixels[0]/pixels[1]<=0.61:
                raise ValueError(f"Storyboard image {n} must be high-resolution portrait: {pixels}")
            if sha(src) in image_hashes:
                raise ValueError(f"Scene {n} repeats an image")
            image_hashes.add(sha(src))
        elif n!=len(shots) or shot["visual"]!="brand":
            raise ValueError("Only final shot may be a brand card")
        dest=media/(f"shot-{n:02}"+src.suffix.lower())
        shutil.copy2(src,dest)
        provenance.append({"scene":n,"file":dest.name,"description":shot["description"],
            "narration":shot["narration"],"native_size":list(pixels),"sha256":sha(dest),
            "visual":shot["visual"],"provenance":shot.get("provenance","User project SISEON brand artwork")})
    return plan,provenance

def render_shot(image,frames,out,idx,brand=False):
    if brand:
        vf="scale=850:850:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p"
        run(["ffmpeg","-v","error","-y","-loop","1","-framerate",FPS,"-i",image,
            "-vf",vf,"-frames:v",frames,"-an","-c:v","libx264","-threads","2","-preset","veryfast","-crf","18",out])
    else:
        zoom=("1+0.035*on/"+str(max(frames-1,1))) if idx%2 else ("1.035-0.035*on/"+str(max(frames-1,1)))
        vf=("scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
            f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps={FPS},"
            "setsar=1,format=yuv420p")
        run(["ffmpeg","-v","error","-y","-threads","2","-filter_threads","2","-i",image,
            "-vf",vf,"-frames:v",frames,"-an","-c:v","libx264","-threads","2","-preset","veryfast","-crf","18",out])
    actual=probe(out)["streams"][0]
    if int(actual.get("nb_frames",frames))!=frames:
        raise ValueError("Video frame count mismatch")

def assemble_voice(timeline,dest):
    # Render each pre-processed PCM voice stem at exactly the shot frame count.
    # Encode AAC only once after joining video: no gap/priming at every cut.
    with wave.open(str(dest),"wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(48000)
        for item in timeline:
            n=item["frames"]*SAMPLES_PER_FRAME
            with wave.open(item["voice_file"],"rb") as f:
                if (f.getnchannels(),f.getsampwidth(),f.getframerate())!=(1,2,48000):
                    raise RuntimeError("Unexpected voice PCM format")
                pcm=f.readframes(n)
            pcm=pcm[:n*2].ljust(n*2,bytes(1))
            output.writeframes(pcm)

def ass_time(sec):
    cs=round(sec*100)
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"

def write_ass(path,cues):
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,54,&H00FFFFFF,&H00FFFFFF,&H00101010,&H00000000,-1,0,0,0,100,100,0,0,1,4,0,2,98,142,285,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows=[]
    last=0
    for start,end,text in cues:
        if start<last-.015 or end<=start:
            raise RuntimeError("Overlapping subtitle cues")
        last=end
        lines=textwrap.wrap(text,width=31,break_long_words=False,break_on_hyphens=False)
        if len(lines)>2:
            raise RuntimeError("Subtitle exceeds 2 lines: "+text)
        rows.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,"
                    +"\\N".join(lines))
    path.write_text(header+"\n".join(rows)+"\n",encoding="utf-8")

def mux_final(clips,voice,music,subtitle,out,work):
    listing=work/"concat_video.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in clips),encoding="utf-8")
    joined=work/"video_only.mp4"
    run(["ffmpeg","-v","error","-y","-f","concat","-safe","0","-i",listing,"-c","copy",joined])
    # One continuous voice, one music bed; captions burned at global voice timestamps.
    run(["ffmpeg","-v","error","-y","-threads","2","-filter_threads","2","-i",joined,"-i",voice,"-i",music,
         "-filter_complex","[1:a]volume=1[v];[2:a]volume=0.18[m];[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95:level=disabled[a]",
         "-map","0:v:0","-map","[a]","-vf",f"ass={subtitle}","-c:v","libx264","-preset","veryfast","-threads","2",
         "-crf","18","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-ar","48000",
         "-movflags","+faststart","-shortest",out])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--kind",choices=["biblico","motivacional"],required=True)
    args=parser.parse_args()
    kind=args.kind
    root=Path("output/shorts-v3")/kind
    root.mkdir(parents=True,exist_ok=True)
    work=root/"work";work.mkdir(exist_ok=True)
    plan,media=load_storyboard(kind,root)
    scenes=[(s["narration"],s["description"]) for s in plan["shots"]]
    # Split at natural phrase boundaries, not at arbitrary character counts.
    import generate_shorts_v2 as v2
    planned_cues={}
    for shot in plan["shots"]:
        groups=shot.get("cues",[])
        if " ".join(groups)!=shot["narration"] or not all(groups):
            raise ValueError("Invalid hand-authored phrase timing plan")
        planned_cues[shot["narration"]]=groups
    v2.phrase_groups=lambda text: planned_cues[text]
    timeline,cues,voice=synthesize(scenes,work,kind)
    full_srt=root/"legendas.srt"
    write_srt(full_srt,cues)
    full_ass=root/"legendas.ass"
    write_ass(full_ass,cues)
    clips=[]
    timeline_report=[]
    position=0
    for idx,(item,source) in enumerate(zip(timeline,media)):
        clip=work/f"shot-{idx:02}.mp4"
        render_shot(root/"images"/source["file"],item["frames"],clip,idx,source["visual"]=="brand")
        clips.append(clip)
        finish=position+item["frames"]/FPS
        timeline_report.append({**source,"start":position,"end":finish,"duration":finish-position,
                                "captions":[[position+a,position+b,t] for a,b,t in item["cues"]]})
        position=finish
    master=work/"voice_master.wav"
    assemble_voice(timeline,master)
    import generate_biblical_daily as bible
    bible.TMP=work
    music,soundtrack=bible.select_soundtrack(position,"esperanca" if kind=="biblico" else "impacto",dt.date.today())
    out=root/plan["filename"]
    mux_final(clips,master,music,full_ass,out,work)
    validation=validate_video(out,full_srt,position)
    report={"brand":"SISEON","title":plan["title"],"version":"shorts-cinematograficos-v3",
        "source_reference":plan.get("reference"),"narration_language":"pt-BR","voice":voice,
        "soundtrack":soundtrack,"slogan":scenes[-1][0],"ai_image_count":sum(x["visual"]=="ai_scene" for x in media),
        "video":validation,"timeline":timeline_report,"technical_validation":"passed",
        "human_audiovisual_review":"pending","limitations":"Curated AI images from supplied storyboard; this workflow automates the edit, not ImageGen generation itself. Check actual scene fit, subtitle timing, voice and music visually and audibly. No YouTube publication."}
    (root/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=="__main__":
    main()

