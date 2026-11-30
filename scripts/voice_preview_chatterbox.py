"""Two original-language, rights-safe voice previews. No copyrighted Bible text.

Run only manually; results are for listening, not automatic publication.
"""
import json
import os
import subprocess
from pathlib import Path

import torch
import torchaudio
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

ROOT = Path('output/voice-preview')
ROOT.mkdir(parents=True, exist_ok=True)

# Original devotional prose, deliberately NOT labeled or quoted as ARA Scripture.
TEXT = (
    'Mesmo quando o caminho parecer incerto, há esperança. '
    'Em meio ao silêncio, encontre forças para recomeçar. '
    'Que a paz de Deus acompanhe cada passo do seu dia.'
)

# Multiple expressive renderings of the same speaker/engine to compare cadence.
STYLES = {
    '01_sereno': {'exaggeration': 0.45, 'cfg_weight': 0.50},
    '02_expressivo': {'exaggeration': 0.68, 'cfg_weight': 0.33},
}

torch.set_num_threads(min(4, os.cpu_count() or 2))
import inspect
kwargs={'device':'cpu'}
model_version='v2'
if 't3_model' in inspect.signature(ChatterboxMultilingualTTS.from_pretrained).parameters:
    kwargs['t3_model']='v3'
    model_version='v3'
print(f'Chatterbox multilingual voice model: {model_version}',flush=True)
model = ChatterboxMultilingualTTS.from_pretrained(**kwargs)

results = []
for name, params in STYLES.items():
    torch.manual_seed(20261130)
    wav = model.generate(TEXT, language_id='pt', **params)
    path = ROOT / f'{name}.wav'
    torchaudio.save(str(path), wav.cpu(), model.sr)
    p = subprocess.check_output([
        'ffprobe','-v','error','-show_entries','format=duration',
        '-of','default=nokey=1:noprint_wrappers=1',str(path)],text=True)
    duration = float(p.strip())
    if not 6 < duration < 90:
        raise RuntimeError(f'Unexpected voice duration for {name}: {duration:.2f}')
    mp3 = ROOT / f'{name}.mp3'
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(path),'-af',
                    'highpass=f=65,lowpass=f=12000,loudnorm=I=-18:TP=-2:LRA=10',
                    '-c:a','libmp3lame','-b:a','160k',str(mp3)],check=True)
    results.append({'name':name,'duration_seconds':round(duration,2),'settings':params, 'model':model_version,
                    'file':mp3.name})

(ROOT / 'README.txt').write_text(
    'TESTE DE VOZ — MENTE INABALÁVEL\n\n'
    'Texto: reflexão original de teste; não é um versículo bíblico.\n'
    'Motor: Chatterbox Multilingual V3 (PT).\n'
    'Licença do motor: MIT — https://github.com/resemble-ai/chatterbox\n'
    'Sem autorização de publicação. Escute e escolha a melhor expressividade antes de integrar.\n'
    + '\n'.join(f'{x["name"]}: {x["duration_seconds"]} s' for x in results),
    encoding='utf-8')
(ROOT / 'details.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print('Voice previews generated successfully')
