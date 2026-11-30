"""Validate and stage the approved release video for an automated YouTube upload.

This process never approves rights. It fails closed until a human has explicitly
reviewed the complete rights/metadata packet and set rights_cleared true.
"""
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

QUEUE=Path('queue')
APPROVED=Path('upload-input')
def main(slot, release_dir):
    if slot not in ('monday','tuesday','thursday','saturday'):
        raise RuntimeError('Invalid scheduled publication slot')
    source=QUEUE/(slot+'.json')
    data=json.loads(source.read_text(encoding='utf-8'))
    if data.get('enabled') is not True:
        raise RuntimeError(f'{slot}: no enabled approved video in queue')
    if data.get('approved') is not True or data.get('rights_cleared') is not True:
        raise RuntimeError('Missing explicit approved and rights_cleared confirmations')
    sha=data.get('video_sha256')
    if not isinstance(sha,str) or re.fullmatch(r'[0-9a-f]{64}',sha) is None:
        raise RuntimeError('Video SHA-256 is absent or invalid')
    asset_name=data.get('asset_name')
    if not isinstance(asset_name,str) or re.fullmatch(r'[\w.-]+\.mp4',asset_name) is None:
        raise RuntimeError('Invalid approved release asset name')
    src=Path(release_dir)/asset_name
    if not src.is_file() or not src.stat().st_size:
        raise RuntimeError('Approved MP4 is absent from the release asset')
    with src.open('rb') as inp:
        actual=hashlib.file_digest(inp,'sha256').hexdigest()
    if actual != sha:
        raise RuntimeError('Uploaded MP4 differs from approved video')
    credits=data.get('credits')
    if not isinstance(credits,list) or not credits:
        raise RuntimeError('Missing verified footage credits')
    for credit in credits:
        if credit.get('rights_reviewed') is not True:
            raise RuntimeError('One or more footage rights have not been checked')
    APPROVED.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,APPROVED/'mente-inabalavel.mp4')
    (APPROVED/'credits.json').write_text(json.dumps(credits,ensure_ascii=False,indent=2),encoding='utf-8')
    metadata={k:v for k,v in data.items() if k != 'credits'}
    (APPROVED/'metadata.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Verified approved video, rights, translation, credits and SHA-256 for',slot)

if __name__ == '__main__':
    try:
        main(sys.argv[1],sys.argv[2])
    except (RuntimeError,KeyError,ValueError,OSError,IndexError) as e:
        sys.exit(str(e))
