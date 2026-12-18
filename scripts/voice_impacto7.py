"""Approved natural, restrained Brazilian Portuguese narration.

Oratória Impacto 7.0 was selected by the channel owner for production.
Changes compared with 6.0:
- single consistent pt-BR narrator (no multi-voice interpolation);
- subtle rhetorical tempo, not pitch manipulation or forced deepening;
- punctuation-aware pauses and gentle, low-ratio mastering;
- no rewriting of the Scripture or staged dramatic dialogue.

The production generator and comparison workflow now use this same voice
module; demonstration files are independent of publishing authorization.
"""
import subprocess as sp
import numpy as np
import soundfile as sf
from pathlib import Path
from kokoro import KPipeline

# Define paths locally to avoid circular imports with the production generator.
TMP=Path("output/biblical-current/work")
TMP.mkdir(parents=True,exist_ok=True)


def run(args):
    sp.run(args,check=True,stdout=sp.DEVNULL,timeout=480)


def delivery(text,index,total,slot):
    """Modest prosody choices; no false promises about emotion controls."""
    lower=text.strip().lower()
    if slot=="monday":
        # Move lightly through the setup; make consequences more reflective.
        speeds=(1.00,.97,1.00,.99,.98,.96,.97,1.01)
        speed=speeds[index%len(speeds)]
        intention=("abertura clara","tensao contida","contexto natural",
                   "decisao","preparacao","detalhe importante",
                   "afirmacao firme","desfecho dramatico")[index%8]
    else:
        # On Shorts, keep the sacred text legible and refrain from acting.
        if index==0: speed,intention=.97,"abertura atenta"
        elif index==total-1: speed,intention=.96,"fecho solene"
        elif lower.startswith(("não temas","o senhor é","deus é")):
            speed,intention=.98,"afirmacao reverente"
        else: speed,intention=1.00,"leitura natural"
    return {"speed":speed,"intent":intention,"voice":"pm_alex"}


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


def pause_after(text,index,total,slot):
    if index==total-1:return .24
    return natural_gap(text)


def speech_v7(segments,slot):
    """Produce approved pitch-faithful 48 kHz PCM narration."""
    if not segments: raise ValueError("No narration to synthesize")
    pipeline=KPipeline(lang_code="p",repo_id="hexgrad/Kokoro-82M",device="cpu")
    sounds=[]
    for i,text in enumerate(segments):
        if not isinstance(text,str) or not text.strip():
            raise ValueError(f"Empty speech segment {i}")
        profile=delivery(text,i,len(segments),slot)
        chunks=[np.asarray(part.audio,dtype=np.float32)
                for part in pipeline(text,voice=profile["voice"],speed=profile["speed"])
                if part.audio is not None]
        if not chunks:raise RuntimeError(f"No speech from segment {i}")
        signal=trim_tts_edges(np.concatenate(chunks))
        if not np.all(np.isfinite(signal)):
            raise RuntimeError("Non-finite TTS samples")
        raw=TMP/f'v7-raw-{i:03}.wav'
        fixed=TMP/f'v7-voice-{i:03}.wav'
        sf.write(raw,signal,24000,subtype="PCM_24")
        duration=len(signal)/24000
        if not .3<duration<60:
            raise RuntimeError("Abnormal TTS segment duration")
        # Keep vocal dynamics and avoid brittle over-compression.
        chain=("highpass=f=58,"
               "equalizer=f=250:t=q:w=1:g=-0.8,"
               "equalizer=f=2900:t=q:w=0.85:g=1.1,"
               "lowpass=f=11000,"
               "acompressor=threshold=0.25:ratio=1.16:attack=30:release=210,"
               "alimiter=limit=0.96:level=disabled,"
               "afade=t=in:st=0:d=0.018,"
               f"afade=t=out:st={max(0,duration-.035):.3f}:d=0.035")
        run(["ffmpeg","-y","-v","error","-i",str(raw),"-af",chain,
             "-ar","48000","-ac","1","-c:a","pcm_s24le",str(fixed)])
        inf=sf.info(fixed)
        fixed_duration=inf.frames/inf.samplerate
        if not .3<fixed_duration<60 or inf.samplerate!=48000:
            raise RuntimeError("Invalid mastered narration sample")
        sounds.append((fixed,fixed_duration,pause_after(text,i,len(segments),slot),profile))
    return sounds
