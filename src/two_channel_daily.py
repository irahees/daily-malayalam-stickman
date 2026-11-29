from __future__ import annotations
import csv, json, os, shutil, subprocess, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont
from english_tts import create_english_voice
from publish_schedule import choose_publish_at
from youtube_publish import upload_short

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"output"
LEDGER=ROOT/"topics.csv"
BANK=ROOT/"data"/"bilingual_story_bank.json"
IST=ZoneInfo("Asia/Kolkata")
W,H,FPS=720,1280,30

def norm(value:str)->str:
    return " ".join(value.casefold().split())

def load_story():
    with BANK.open(encoding="utf-8") as f: bank=json.load(f)["stories"]
    with LEDGER.open(newline="",encoding="utf-8") as f: rows=list(csv.DictReader(f))
    used={norm(r.get("topic","")) for r in rows}
    for story in bank:
        if norm(story["topic"]) not in used:
            return story,rows
    raise RuntimeError("All bilingual story-bank topics have already been used; add fresh researched topics rather than repeating.")

def save_ledger(rows,story,status):
    fields=["topic_id","topic","malayalam_title","english_title","status","last_seen_ist","source"]
    rows.append({"topic_id":story["topic_id"],"topic":story["topic"],"malayalam_title":story["ml"]["title"],"english_title":story["en"]["title"],"status":status,"last_seen_ist":datetime.now(IST).date().isoformat(),"source":"data/bilingual_story_bank.json"})
    tmp=LEDGER.with_suffix(".csv.tmp")
    with tmp.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    tmp.replace(LEDGER)

def render_english(story):
    folder=OUT/"english_frames";shutil.rmtree(folder,ignore_errors=True);folder.mkdir(parents=True)
    font_path="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    title_font=ImageFont.truetype(font_path,30);body_font=ImageFont.truetype(font_path,28)
    frame_number=0
    for i,line in enumerate(story["en"]["scenes"]):
        # espeak-ng speaks about 2.6 words/second at the configured rate; allocate
        # enough screen time for each scene caption instead of clipping the narration.
        scene_frames=max(FPS*4, int((len(line.split())/2.5+0.7)*FPS))
        for frame in range(scene_frames):
            im=Image.new("RGB",(W,H),(173,211,230));d=ImageDraw.Draw(im)
            d.rectangle((0,900,W,H),fill=(102,150,105))
            # Simple animated 2D stick-figure explainer with a scene-specific prop.
            cx=360+int(18*__import__("math").sin(frame/12));cy=650
            d.ellipse((cx-55,cy-175,cx+55,cy-65),fill=(255,220,180),outline=(35,42,55),width=8)
            d.line((cx,cy-65,cx,cy+110),fill=(35,42,55),width=13)
            d.line((cx,cy-5,cx-90,cy+55+int(10*__import__("math").sin(frame/8))),fill=(35,42,55),width=12)
            d.line((cx,cy-5,cx+90,cy+55-int(10*__import__("math").sin(frame/8))),fill=(35,42,55),width=12)
            d.line((cx,cy+110,cx-70,cy+235),fill=(35,42,55),width=13)
            d.line((cx,cy+110,cx+70,cy+235),fill=(35,42,55),width=13)
            d.rounded_rectangle((28,28,692,120),radius=20,fill=(18,29,48),outline=(255,197,83),width=3)
            d.text((48,55),story["en"]["title"][:42],font=title_font,fill="white")
            d.rounded_rectangle((28,1000,692,1235),radius=22,fill=(15,24,37),outline=(255,197,83),width=4)
            words=line.split();lines=[];cur=""
            for word in words:
                test=(cur+" "+word).strip()
                if d.textbbox((0,0),test,font=body_font)[2] < 610:cur=test
                else:lines.append(cur);cur=word
            if cur:lines.append(cur)
            for j,row in enumerate(lines[:4]):d.text((55,1055+j*42),row,font=body_font,fill="white")
            im.save(folder/f"frame_{frame_number:06d}.jpg",quality=90)
            frame_number += 1
    narration=OUT/"english_narration.wav"
    create_english_voice("\n\n".join(story["en"]["scenes"]),narration)
    video=OUT/"simuli_english.mp4"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-framerate",str(FPS),"-i",str(folder/"frame_%06d.jpg"),"-i",str(narration),"-vf","scale=1080:1920:flags=lanczos,setsar=1","-c:v","libx264","-preset","medium","-crf","20","-r","30","-pix_fmt","yuv420p","-c:a","aac","-b:a","160k","-shortest","-movflags","+faststart",str(video)],check=True)
    return video

def render_malayalam(story):
    OUT.mkdir(exist_ok=True)
    (OUT/"story.json").write_text(json.dumps({"title":story["ml"]["title"],"scenes":story["ml"]["scenes"]},ensure_ascii=False,indent=2),encoding="utf-8")
    subprocess.run([sys.executable,str(ROOT/"src"/"create_video.py")],cwd=ROOT,check=True)
    target=OUT/"simuli_malayalam.mp4"
    shutil.copy2(OUT/"daily_malayalam_stickman.mp4",target)
    return target

def metadata(story,language):
    en=language=="en";title=story["en"]["title"] if en else story["ml"]["title"]
    description=(title+"\n\n"+" ".join(story[language]["scenes"])+"\n\n"+("#WhatIf #Science #Shorts" if en else "#WhatIf #Malayalam #Shorts"))
    path=OUT/(f"metadata_{language}.json")
    path.write_text(json.dumps({"title":title[:100],"description":description,"tags":["What If","Science","Shorts"] if en else ["What If","Malayalam","Kerala","Shorts"],"language":"en" if en else "ml"},ensure_ascii=False,indent=2),encoding="utf-8")
    return path

def main():
    OUT.mkdir(exist_ok=True)
    # Preflight both channels before consuming Giggy credits or rendering.
    prepared=[]
    for lang,prefix,activity in [
        ("ml","YOUTUBE_ML",ROOT/"audience_activity_malayalam.csv"),
        ("en","YOUTUBE_EN",ROOT/"audience_activity_english.csv"),
    ]:
        keys=[prefix+"_CLIENT_ID",prefix+"_CLIENT_SECRET",prefix+"_REFRESH_TOKEN"]
        missing=[key for key in keys if not os.getenv(key)]
        if missing:
            raise RuntimeError(f"{prefix} OAuth configuration is incomplete; missing: {', '.join(missing)}")
        slot=choose_publish_at(activity)
        prepared.append((lang,prefix,slot))
    story,rows=load_story()
    print("Selected new shared topic:",story["topic"])
    ml_video=render_malayalam(story)
    en_video=render_english(story)
    ml_meta=metadata(story,"ml");en_meta=metadata(story,"en")
    # Reserve only after both videos have rendered successfully.
    save_ledger(rows,story,"rendered_pending_upload")
    assets={"ml":(ml_video,ml_meta),"en":(en_video,en_meta)}
    publish_results=[]
    for lang,prefix,slot in prepared:
        video,meta=assets[lang]
        os.environ["YOUTUBE_CLIENT_ID"]=os.environ[prefix+"_CLIENT_ID"]
        os.environ["YOUTUBE_CLIENT_SECRET"]=os.environ[prefix+"_CLIENT_SECRET"]
        os.environ["YOUTUBE_REFRESH_TOKEN"]=os.environ[prefix+"_REFRESH_TOKEN"]
        result=upload_short(video,meta,slot.isoformat())
        publish_results.append({"language":lang,**result})
    (OUT/"publish_results.json").write_text(json.dumps(publish_results,indent=2),encoding="utf-8")
    print(json.dumps(publish_results,indent=2))

if __name__=="__main__":main()
