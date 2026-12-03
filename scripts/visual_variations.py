"""Deterministic, rights-aware visual variety for biblical videos.

This module does not discover new footage or claim that arbitrary clips are
licensed. Only sources supplied by the curated, reviewed Pexels whitelist are used.
"""
import datetime as dt
import math
from pathlib import Path


BASE_DAY=dt.date(2026,12,1)
STYLES=("contemplativo","impacto","esperanca","reflexao")


def style_for(script_id, config):
    chosen=config["passages"].get(script_id)
    if chosen not in STYLES or chosen not in config["styles"]:
        raise ValueError(f"No editorial visual style for script {script_id}")
    grade=config["styles"][chosen]["grade"]
    if not all(name in grade for name in ("contrast","saturation","brightness")):
        raise ValueError("Incomplete visual grade")
    return chosen,dict(grade)


def split_to_at_least_three(phrases):
    """Split existing phrases on spaces only. Never alter a biblical word."""
    result=list(phrases)
    while len(result)<3:
        eligible=[i for i,s in enumerate(result) if len(s)>=28 and
                  any(12<=m<=len(s)-12 for m,c in enumerate(s) if c==" ")]
        if not eligible:
            raise ValueError("Cannot form at least three readable Bible shots")
        idx=max(eligible,key=lambda i:len(result[i]))
        source=result[idx]
        cuts=[j for j,c in enumerate(source) if c==" " and 12<=j<=len(source)-12]
        cut=min(cuts,key=lambda j:abs(j-len(source)*.5))
        left,right=source[:cut].strip(),source[cut:].strip()
        if not left or not right: raise ValueError("Bad phrase split")
        result[idx:idx+1]=[left,right]
    return result


def direction_plan(date, script_id, slot, voice_seconds, segments, source_ids, config):
    """Assign a shot to each spoken phrase, rotating openings by calendar day.

    Use a rotating subset of the reviewed Pexels photos. Camera positions,
    grades and ordering add variation but do not magically create more source
    photos; candidates for additional sources require manual rights review.
    """
    if not isinstance(date,dt.date) or len(source_ids)<3:
        raise ValueError("Invalid date or insufficient licensed nature sources")
    if len(set(source_ids))!=len(source_ids):
        raise ValueError("Duplicate footage ID")
    if len(segments)!=len(voice_seconds) or not segments:
        raise ValueError("Voice and captions must match")
    if any(d<=0 for d in voice_seconds):
        raise ValueError("Invalid duration")
    style,grade=style_for(script_id,config)
    day_number=(date-BASE_DAY).days
    # One original source per shot, with a different opening source every day.
    rotation=day_number%len(source_ids)
    ordered=list(source_ids[rotation:])+list(source_ids[:rotation])
    if slot=="monday":
        target=max(3,min(18,math.ceil(len(segments)/3)))
    else:
        total=sum(voice_seconds)
        target=max(3,min(6,round(total/4.5)))
        target=min(target,len(segments))
        if target<3:
            raise ValueError("Not enough distinct spoken clauses for 3 scenes")
    plan=[]
    for i in range(len(segments)):
        group=min(target-1,(i*target)//len(segments))
        source=ordered[group%len(ordered)]
        # Crop viewpoints rotate as well as the source; grading follows the
        # editorial subject. Deterministic for reproducibility.
        crop=(.16,.50,.84)[(day_number+group+STYLES.index(style))%3]
        offset_seed=(day_number*2+group*3+STYLES.index(style))%11
        plan.append({
            "group":group,
            "source_id":source,
            "crop_anchor":crop,
            "offset_seed":offset_seed,
            "style":style,
            "grade":grade,
            "layout":(day_number+STYLES.index(style))%3,
            "theme":config["styles"][style]["label"],
        })
    if slot!="monday" and len(set(x["source_id"] for x in plan))<3:
        raise ValueError("Short must contain three different vetted sources")
    return plan


def scene_offset(duration, offset_seed, duration_already_shown):
    """Legacy helper for video-based footage, not used with Pexels still images."""
    if duration<=0:
        raise ValueError("Invalid source video length")
    room=max(0.0,duration-1.0)
    initial=min(room*.60,(offset_seed%11)*1.2)
    # Advance the playhead rather than restarting the same frame at each phrase.
    return round((initial+duration_already_shown)%max(1.0,duration),3)
