"""Create a single Bible-centered Short narration (ARA excerpt + original meditation).

Only one verse from SBB ARA © 1993; rest is original commentary.
Do not publish or upload automatically. This outputs phrase WAV + timing metadata
for manual visual quality checks and rights review.
"""
import json
import os
import subprocess as sp
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

OUT = Path('output/first-christian-short')
OUT.mkdir(parents=True,exist_ok=True)
SOURCE=Path('output/reference/01_Salmo_23_Deus_e_meu_Pastor')
reference_chunks=[]
for i in range(6):
    p=SOURCE/f'voice-{i:02d}.wav'
    if not p.exists():
        raise RuntimeError('Missing approved Impacto Studio 4.7 synthetic voice reference')
    y,sr=sf.read(p,dtype='float32')
    if sr!=24000:
        raise RuntimeError('Wrong audio sampling rate')
    if y.ndim>1:y=y.mean(axis=1)
    reference_chunks.extend((y,np.zeros(int(24000*.1),dtype=np.float32)))
reference=OUT/'synthetic_reference.wav'
sf.write(reference,np.concatenate(reference_chunks),24000,subtype='PCM_16')

SEGMENTS=[
    {'text':'Há dias em que o coração pesa, e o caminho parece impossível.', 'type':'reflection','scene':'storm'},
    {'text':'Você olha ao redor e não encontra respostas.', 'type':'reflection','scene':'clouds'},
    {'text':'Mas não permita que o medo decida o fim da sua história.', 'type':'reflection','scene':'transition'},
    {'text':'Quando suas forças acabam, lembre-se das palavras do salmista.', 'type':'reflection','scene':'mountain'},
    {'text':'O meu socorro vem do Senhor, que fez o céu e a terra.', 'type':'ARA','reference':'Salmos 121:2 — ARA © SBB 1993','scene':'mountain'},
    {'text':'Não é a altura da montanha que determina o seu destino.', 'type':'reflection','scene':'path'},
    {'text':'É a fé que o mantém de pé enquanto você atravessa o vale.', 'type':'reflection','scene':'sunrise'},
    {'text':'Hoje, confie. Respire fundo. Siga em frente. Deus permanece presente.', 'type':'reflection','scene':'sunrise'},
]
torch.set_num_threads(min(os.cpu_count() or 2,4))
model=ChatterboxMultilingualTTS.from_pretrained(device='cpu')
meta=[]
for i, seg in enumerate(SEGMENTS):
    torch.manual_seed(20261201+i)
    audio=model.generate(seg['text'],language_id='pt',audio_prompt_path=str(reference),
                         exaggeration=.81,cfg_weight=.30)
    y=audio.detach().cpu().numpy().flatten()
    if y.size < model.sr or not np.isfinite(y).all():
        raise RuntimeError(f'Invalid synthesized segment {i}')
    original=OUT/f'voice-{i:02d}.wav'
    sf.write(original,y,model.sr,subtype='PCM_16')
    processed=OUT/f'mastered-{i:02d}.wav'
    filt='highpass=f=65,equalizer=f=150:t=q:w=0.9:g=1.4,equalizer=f=270:t=q:w=1:g=-0.5,acompressor=threshold=0.19:ratio=1.55:attack=20:release=150,loudnorm=I=-16:TP=-2:LRA=8'
    sp.run(['ffmpeg','-v','error','-y','-i',str(original),'-af',filt,'-ar','24000','-ac','1','-c:a','pcm_s16le',str(processed)],check=True)
    inf=sf.info(processed)
    meta.append({**seg,'audio':processed.name,'duration_seconds':round(inf.frames/inf.samplerate,3)})
    original.unlink()
(OUT/'timing.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'credits.txt').write_text(
    'ARA: Salmos 121:2. Texto bíblico © 1993 Sociedade Bíblica do Brasil. '
    'Demais frases: reflexão original do Mente Inabalável. '
    'Verificar condições SBB de citação (500 versículos, até 25% da publicação), '
    'incluindo texto e vídeo antes da publicação. '
    'https://www.sbb.org.br/biblia/ARA/PSA.121\n'
    'Produção NÃO aprovada e NÃO agendada.\n',encoding='utf-8')
print('Created',len(meta),'segments, duration',round(sum(m['duration_seconds'] for m in meta),2))

# Trigger workflow run for first biblical launch preview.
