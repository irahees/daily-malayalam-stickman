from __future__ import annotations
import csv, json, os, shutil, subprocess, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont
from english_tts import create_english_voice
from publish_schedule import choose_publish_at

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

def draw_english_scene_props(draw, topic, frame):
    """Add a topic-specific illustrated 2D prop so scenes are not just a blank backdrop."""
    key=topic.casefold()
    pulse=int(5*__import__("math").sin(frame/14))
    # Soft sun and clouds give the scene a consistent illustrated world.
    draw.ellipse((570,170,650,250),fill=(255,211,103),outline=(112,88,55),width=4)
    for x,y in ((115,285),(245,220)):
        draw.ellipse((x,y,x+90,y+42),fill=(242,248,250),outline=(110,145,165),width=3)
        draw.ellipse((x+25,y-22,x+70,y+38),fill=(242,248,250),outline=(110,145,165),width=3)
    if "moon" in key:
        draw.ellipse((500,300,660,460),fill=(238,231,202),outline=(74,83,104),width=5)
        draw.ellipse((550,270,680,430),fill=(173,211,230))
        for x,y in ((545,355),(605,390),(580,325)):
            draw.ellipse((x,y,x+15,y+15),fill=(195,185,157))
    elif "bee" in key:
        draw.line((145,820,165,565),fill=(51,125,66),width=12)
        for x,y in ((165,590),(125,620),(205,620),(165,650)):
            draw.ellipse((x-28,y-28,x+28,y+28),fill=(255,190,83),outline=(88,75,48),width=4)
        draw.ellipse((145,600,185,640),fill=(164,77,138),outline=(65,52,66),width=3)
        bx=510+pulse;by=520
        draw.ellipse((bx-35,by-18,bx+35,by+18),fill=(247,197,48),outline=(48,43,35),width=4)
        draw.ellipse((bx+20,by-10,bx+52,by+20),fill=(247,197,48),outline=(48,43,35),width=4)
        draw.ellipse((bx-15,by-42,bx+10,by-8),fill=(235,247,250),outline=(65,80,95),width=3)
        draw.ellipse((bx+5,by-42,bx+30,by-8),fill=(235,247,250),outline=(65,80,95),width=3)
        for x in (bx-15,bx+5):draw.line((x,by-15,x,by+15),fill=(45,40,30),width=5)
    elif "tree" in key:
        for x in (130,570):
            draw.rectangle((x-18,510,x+18,900),fill=(112,72,44),outline=(55,45,37),width=4)
            for ox,oy,r in ((0,470,80),(-48,525,62),(48,525,62)):
                draw.ellipse((x+ox-r,oy-r,x+ox+r,oy+r),fill=(66,137,78),outline=(47,91,56),width=4)
    elif "electricity" in key:
        draw.line((560,360,560,880),fill=(74,65,56),width=15)
        draw.line((460,420,660,420),fill=(74,65,56),width=12)
        draw.line((500,420,480,500,540,500,510,585,590,470,530,470,555,420),fill=(255,215,74),width=10)
        for y in (450,500,550):draw.arc((420,y-55,700,y+55),190,350,fill=(55,102,150),width=5)
    elif "ocean" in key:
        for y in (500,590,680):
            draw.arc((70,y-40,650,y+70),0,180,fill=(44,128,185),width=12)
            draw.arc((180,y-15,700,y+95),0,180,fill=(75,168,211),width=9)
    elif "satellite" in key:
        draw.ellipse((510,350,620,460),fill=(92,112,143),outline=(43,51,66),width=5)
        draw.rectangle((435,385,510,430),fill=(55,103,164),outline=(35,48,69),width=4)
        draw.rectangle((620,385,695,430),fill=(55,103,164),outline=(35,48,69),width=4)
        draw.line((560,350,610,285),fill=(43,51,66),width=6)
        draw.arc((390,250,720,600),200,340,fill=(65,121,177),width=4)
    elif "plastic" in key:
        draw.rounded_rectangle((520,420,630,780),radius=28,fill=(125,196,220),outline=(43,89,113),width=7)
        draw.rectangle((550,380,600,430),fill=(125,196,220),outline=(43,89,113),width=5)
        draw.rectangle((555,355,595,390),fill=(238,190,75),outline=(43,89,113),width=4)
        draw.arc((540,500,610,700),270,90,fill=(232,248,250),width=6)
    elif "gravity" in key:
        draw.line((575,350,575,510),fill=(83,111,66),width=10)
        draw.ellipse((530,455,620,550),fill=(202,54,47),outline=(86,44,38),width=5)
        draw.ellipse((550,438,580,465),fill=(70,125,66),outline=(42,80,48),width=3)
    else:
        # Earth globe and orbit: useful for planetary/science What If scenarios.
        draw.ellipse((500,330,670,500),fill=(62,139,197),outline=(45,66,91),width=6)
        draw.ellipse((535,350,585,415),fill=(72,153,91),outline=(45,112,68),width=3)
        draw.ellipse((590,415,645,470),fill=(72,153,91),outline=(45,112,68),width=3)
        draw.arc((470,285,700,545),195,345,fill=(255,230,145),width=5)

def render_english(story):
    folder=OUT/"english_frames";shutil.rmtree(folder,ignore_errors=True);folder.mkdir(parents=True)
    font_path="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    title_font=ImageFont.truetype(font_path,26);body_font=ImageFont.truetype(font_path,28)
    frame_number=0
    for i,line in enumerate(story["en"]["scenes"]):
        # espeak-ng speaks about 2.6 words/second at the configured rate; allocate
        # enough screen time for each scene caption instead of clipping the narration.
        scene_frames=max(FPS*4, int((len(line.split())/2.5+0.7)*FPS))
        for frame in range(scene_frames):
            im=Image.new("RGB",(W,H),(173,211,230));d=ImageDraw.Draw(im)
            d.rectangle((0,900,W,H),fill=(102,150,105))
            draw_english_scene_props(d,story["topic"],frame)
            # Animated 2D stick-figure explainer with topic-matched illustrated props.
            cx=360+int(18*__import__("math").sin(frame/12));cy=650
            d.ellipse((cx-55,cy-175,cx+55,cy-65),fill=(255,220,180),outline=(35,42,55),width=8)
            d.line((cx,cy-65,cx,cy+110),fill=(35,42,55),width=13)
            d.line((cx,cy-5,cx-90,cy+55+int(10*__import__("math").sin(frame/8))),fill=(35,42,55),width=12)
            d.line((cx,cy-5,cx+90,cy+55-int(10*__import__("math").sin(frame/8))),fill=(35,42,55),width=12)
            d.line((cx,cy+110,cx-70,cy+235),fill=(35,42,55),width=13)
            d.line((cx,cy+110,cx+70,cy+235),fill=(35,42,55),width=13)
            d.rounded_rectangle((28,28,692,120),radius=20,fill=(18,29,48),outline=(255,197,83),width=3)
            title_words=story["en"]["title"].split();title_lines=[];title_cur=""
            for word in title_words:
                test=(title_cur+" "+word).strip()
                if d.textbbox((0,0),test,font=title_font)[2] < 610:title_cur=test
                else:title_lines.append(title_cur);title_cur=word
            if title_cur:title_lines.append(title_cur)
            for j,row in enumerate(title_lines[:2]):d.text((48,40+j*35),row,font=title_font,fill="white")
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
    required = ("GIGGY_API_KEY",)
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Missing required GitHub Actions secrets: " + ", ".join(missing))

    # Real audience data is mandatory. The scheduler deliberately refuses
    # empty templates and never substitutes fixed or invented posting times.
    ml_slot = choose_publish_at(ROOT / "audience_activity_malayalam.csv")
    en_slot = choose_publish_at(ROOT / "audience_activity_english.csv")
    if abs((ml_slot - en_slot).total_seconds()) < 4 * 3600:
        en_slot = choose_publish_at(ROOT / "audience_activity_english.csv", now=ml_slot)
    if abs((ml_slot - en_slot).total_seconds()) < 4 * 3600:
        raise RuntimeError("Could not find two audience-derived publish slots at least four hours apart.")

    story, rows = load_story()
    print("Selected new shared topic:", story["topic"])
    ml_video = render_malayalam(story)
    en_video = render_english(story)
    ml_meta = metadata(story, "ml")
    en_meta = metadata(story, "en")

    # Reserve the topic only after both channel-specific 2D videos render.
    save_ledger(rows, story, "rendered_pending_buffer")
    manifest = {
        "topic_id": story["topic_id"],
        "topic": story["topic"],
        "created_at_ist": datetime.now(IST).isoformat(timespec="seconds"),
        "channels": {
            "ml": {"video": ml_video.name, "metadata": ml_meta.name, "publish_at": ml_slot.isoformat(timespec="seconds")},
            "en": {"video": en_video.name, "metadata": en_meta.name, "publish_at": en_slot.isoformat(timespec="seconds")},
        },
    }
    (OUT / "publish_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Both 2D videos rendered. Buffer scheduling manifest created; no YouTube Data API is used.")


if __name__=="__main__":
    main()
