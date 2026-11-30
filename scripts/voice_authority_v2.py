"""Voice audition for a strong, authoritative Christian narrator.

Uses only original devotional speech. The conditioned reference is our
own previously synthesized Impacto Studio 4.7 voice, NOT a real person's voice.
No Bible passages from copyrighted editions are reproduced here.
"""
from pathlib import Path
import json
import os
import subprocess as sp

import numpy as np
import soundfile as sf
import torch
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

ROOT = Path("output/authority")
ROOT.mkdir(parents=True,exist_ok=True)
REF = Path("output/reference/01_Salmo_23_Deus_e_meu_Pastor")
sources = [REF / f"voice-{n:02d}.wav" for n in range(6)]
if not all(p.is_file() for p in sources):
    raise RuntimeError("Approved synthetic voice reference WAV segments are missing")

# Conditioning reference from a single synthetic speaker, without foreign
# voices, any third-party speaker recordings or other persons' identities.
parts = []
for p in sources:
    samples, sr = sf.read(p, dtype="float32")
    if sr != 24000:
        raise RuntimeError("Unexpected reference sampling rate")
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    parts.extend((samples, np.zeros(round(sr*.12),dtype=np.float32)))
reference = ROOT / "impacto_studio_reference.wav"
sf.write(reference,np.concatenate(parts),24000,subtype="PCM_16")

TEXT = (
    "Quando a noite parecer mais escura, mantenha a sua fé. "
    "O medo não tem a última palavra. "
    "Erga a cabeça. Permaneça firme. "
    "E avance, com coragem e esperança."
)
# Two interpretations, not variants of the same mastered waveform.
PROFILES = [
    ("01_firme_autoridade", 0.75, 0.34, 0.98),
    ("02_marcante_intenso", 0.93, 0.22, 1.02)
]
torch.set_num_threads(min(os.cpu_count() or 2,4))
model = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
details = []
for idx, (name,exaggeration,cfg_weight,tempo) in enumerate(PROFILES):
    torch.manual_seed(20261130+idx)
    audio = model.generate(TEXT, language_id="pt", audio_prompt_path=str(reference),
                           exaggeration=exaggeration, cfg_weight=cfg_weight)
    wav_path = ROOT / f"{name}.wav"
    # Save source, then carefully master without caricature pitch-shifting.
    x=audio.detach().cpu().numpy().flatten()
    if len(x)<model.sr*3:
        raise RuntimeError("Voice generation too short")
    sf.write(wav_path,x,model.sr,subtype="PCM_16")
    mp3=ROOT/f"{name}.mp3"
    filt=(
        f"atempo={tempo},highpass=f=65,"
        "equalizer=f=150:t=q:w=0.9:g=1.6,"
        "equalizer=f=260:t=q:w=1:g=-0.8,"
        "equalizer=f=2600:t=q:w=1:g=0.9,"
        "acompressor=threshold=0.19:ratio=1.65:attack=19:release=155,"
        "loudnorm=I=-16:TP=-2:LRA=8"
    )
    sp.run(["ffmpeg","-y","-v","error","-i",str(wav_path),"-af",filt,
            "-ar","48000","-c:a","libmp3lame","-b:a","192k",str(mp3)],
           check=True,timeout=120)
    probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_entries",
        "format=duration","-of","json",str(mp3)],text=True))
    seconds=float(probe["format"]["duration"])
    if not 6<=seconds<=90:
        raise RuntimeError(f"Unexpected duration: {seconds}")
    details.append({"name":name,"duration":round(seconds,2),
                    "exaggeration":exaggeration,"cfg_weight":cfg_weight,
                    "tempo":tempo,"reference":"Impacto Studio 4.7 synthetic voice"})
(ROOT/"details.json").write_text(json.dumps(details,ensure_ascii=False,indent=2),encoding="utf-8")
(ROOT/"README.txt").write_text(
    "Mente Inabalavel — teste de voz masculina com autoridade.\n"
    "Texto devocional original, NAO e passagem biblica ARA.\n"
    "Referência vocal: narração sintética Impacto Studio 4.7 já utilizada no canal.\n"
    "01_firme_autoridade: controle, firmeza, dicção.\n"
    "02_marcante_intenso: maior força interpretativa.\n"
    "Amostras para avaliacao. Sem permissao de publicacao.\n",
    encoding="utf-8")
print("Amplas amostras de locucao geradas:",details)
