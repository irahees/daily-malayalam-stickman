from __future__ import annotations

import json
import math
import os
import hashlib
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from elevenlabs_tts import generate_speech

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
FRAMES = OUT / "frames"
WIDTH, HEIGHT = 720, 1280
FPS = 30

TITLE = ""
LINES: list[str] = []


def generate_story() -> tuple[str, list[str]]:
    """Load the locally selected Malayalam script; no text-generation API is called."""
    story_path = OUT / "story.json"
    if not story_path.is_file():
        raise RuntimeError("Local Malayalam story is missing. Run src/create_brief.py first.")
    try:
        story = json.loads(story_path.read_text(encoding="utf-8"))
        title = str(story["title"]).strip()
        scenes = [str(item).strip() for item in story["scenes"]]
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise RuntimeError("Local Malayalam story JSON is invalid.") from error
    if not title or len(scenes) != 6 or any(not line for line in scenes):
        raise RuntimeError("Story validation failed: expected a title and exactly 6 non-empty scenes.")
    if any(len(line) > 240 for line in scenes):
        raise RuntimeError("Story validation failed: each scene must be 240 characters max.")
    print(f"Loaded offline Malayalam story: {title}")
    return title, scenes

def find_font(bold: bool = False) -> str:
    """Resolve a real Malayalam-capable font; never silently fall back to Pillow's bitmap font."""
    candidates = []
    if bold:
        candidates.extend([
            "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.woff2",
        ])
    candidates.extend([
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam[wght].ttf",
        "/usr/share/fonts/truetype/NotoSansMalayalam-Regular.ttf",
    ])
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    # Fontconfig knows the installed font's actual filename on Ubuntu runners.
    try:
        result = subprocess.run(
            ["fc-match", "-f", "%{file}", ("Noto Sans Malayalam:style=Bold:lang=ml" if bold else "Noto Sans Malayalam:lang=ml")],
            check=True, capture_output=True, text=True, timeout=10
        )
        candidate = result.stdout.strip()
        if candidate and Path(candidate).is_file():
            return candidate
    except (OSError, subprocess.SubprocessError):
        pass
    raise RuntimeError(
        "Malayalam font not found. Install fonts-noto-core/fonts-noto-extra; "
        "refusing to render Malayalam as empty squares."
    )


@lru_cache(maxsize=32)
def get_font(size: int, bold: bool = False):
    path = find_font(bold)
    if not getattr(ImageFont, "Layout", None) or not hasattr(ImageFont.Layout, "RAQM"):
        raise RuntimeError(
            "Pillow was built without RAQM shaping support; Malayalam conjuncts "
            "would render incorrectly. Install libraqm support before rendering."
        )
    try:
        return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)
    except Exception as error:
        raise RuntimeError(f"Unable to shape Malayalam text with font {path}: {error}") from error


def draw_text(draw: ImageDraw.ImageDraw, *args, **kwargs):
    """Always ask RAQM/HarfBuzz to shape text with Malayalam language rules."""
    kwargs.setdefault("language", "ml")
    return draw.text(*args, **kwargs)


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int):
    words = text.split()
    rows, current = [], ""
    for word in words:
        test = f"{current} {word}".strip()
        if draw.textbbox((0, 0), test, font=font, language="ml")[2] <= max_width:
            current = test
        else:
            if current:
                rows.append(current)
            current = word
    if current:
        rows.append(current)
    return rows


def draw_story_background(draw, index: int, line: str, title: str, frame: int, phase: float, camera: int) -> str:
    """Draw a story-matched illustrated location and meaningful props for each scene."""
    text = (title + " " + line).lower()
    ink = (48, 39, 42)
    cream = (255, 239, 202)
    gold = any(k in text for k in ("സ്വർണ്ണ", "സ്വർണം", "പവൻ", "gold", "jewellery", "ആഭരണം"))
    battery = any(k in text for k in ("ബാറ്ററി", "ചാർജ്", "ഫോൺ", "മൊബൈൽ"))
    internet = any(k in text for k in ("ഇന്റർനെറ്റ്", "നെറ്റ്വർക്ക്", "ഓൺലൈൻ", "ഡിജിറ്റൽ"))
    rain = any(k in text for k in ("മഴ", "മഴത്തുള്ളി", "വെള്ളം", "മണ്ണ്", "കടൽ"))
    fuel = any(k in text for k in ("പെട്രോൾ", "ഇന്ധന", "വാഹന", "യാത്ര"))
    shop = any(k in text for k in ("കട", "വില", "വാങ്ങ", "സാധന", "വിതരണ"))
    night = index == 5

    # Warm illustrated environments with visible floors, wall depth and scene-specific architecture.
    if gold:
        labels = ["NEWS STUDIO", "GOLD SHOP", "PRICE BOARD", "GOLD LOAN BANK", "HOME", "THE BIG QUESTION"]
        if index == 0:
            draw.rectangle((0, 0, 720, 1280), fill=(31, 35, 58))
            draw.rectangle((0, 780, 720, 1280), fill=(72, 48, 47))
            draw.rounded_rectangle((45, 220, 675, 690), radius=22, fill=(12, 27, 58), outline=(241, 177, 67), width=8)
            draw.rectangle((65, 240, 655, 310), fill=(192, 40, 32))
            draw_text(draw, (92, 254), "BREAKING NEWS", font=get_font(34, True), fill=(255,255,255))
            draw_text(draw, (90, 355), "1 പവൻ = ₹1 ?", font=get_font(48, True), fill=(255,220,90), stroke_width=2, stroke_fill=(50,20,20))
            draw.line((100, 520, 620, 520), fill=(245,190,60), width=6)
            draw_text(draw, (130, 560), "GOLD PRICE SHOCK", font=get_font(28, True), fill=cream)
            # News desk and microphone.
            draw.rounded_rectangle((90, 820, 630, 1010), radius=18, fill=(117,65,43), outline=ink, width=7)
            draw.rectangle((115, 845, 605, 890), fill=(163,91,55))
            draw.ellipse((540, 745, 570, 775), fill=(220,220,220), outline=ink, width=4)
            draw.line((555, 770, 555, 825), fill=ink, width=8)
        elif index in (1, 2):
            draw.rectangle((0,0,720,1280), fill=(128,47,37))
            draw.rectangle((0,900,720,1280), fill=(91,47,39))
            draw.rectangle((48,230,672,870), fill=(153,55,43), outline=(68,35,32), width=8)
            draw.rectangle((72,260,648,835), fill=(88,31,33), outline=(238,177,79), width=6)
            for row in range(2):
                y=365+row*225
                draw.rectangle((95,y,625,y+12), fill=(232,173,68))
                for col in range(5):
                    cx=145+col*108
                    draw.arc((cx-28,y-92,cx+28,y+12), 0, 180, fill=(255,211,112), width=8)
                    draw.ellipse((cx-16,y-86,cx+16,y-54), fill=(255,209,104), outline=(80,42,25), width=3)
                    draw.line((cx,y-53,cx,y-5), fill=(255,211,112), width=6)
            draw.rounded_rectangle((80,875,640,1010), radius=18, fill=(121,69,43), outline=ink, width=7)
            if index == 2:
                draw.rounded_rectangle((185,105,535,210), radius=15, fill=(255,239,202), outline=(70,42,30), width=5)
                draw_text(draw, (225,130), "1 പവൻ = ₹1", font=get_font(38,True), fill=(174,35,28))
        elif index == 3:
            draw.rectangle((0,0,720,1280), fill=(191,211,219))
            draw.rectangle((0,880,720,1280), fill=(116,92,73))
            draw.rectangle((45,190,675,880), fill=(228,225,207), outline=ink, width=7)
            draw.rectangle((75,230,645,310), fill=(196,47,34))
            draw_text(draw, (180,246), "GOLD LOAN", font=get_font(42,True), fill=(255,229,156))
            draw.rectangle((90,430,630,490), fill=(125,77,48), outline=ink, width=5)
            draw.rectangle((125,490,160,865), fill=(96,59,42))
            draw.rectangle((560,490,595,865), fill=(96,59,42))
            draw.rounded_rectangle((220,560,500,720), radius=12, fill=(250,247,233), outline=ink, width=5)
            draw_text(draw, (255,590), "LOAN VALUE", font=get_font(26,True), fill=(65,65,65))
            draw_text(draw, (280,635), "₹1 ?", font=get_font(48,True), fill=(186,38,30))
            draw.ellipse((530,350,620,440), fill=(83,91,102), outline=ink, width=6)
            draw.line((575,395,575,350), fill=(45,49,58), width=8)
            draw.line((575,395,615,415), fill=(45,49,58), width=8)
        elif index == 4:
            draw.rectangle((0,0,720,1280), fill=(247,224,180))
            draw.rectangle((0,900,720,1280), fill=(145,85,55))
            draw.rectangle((70,260,650,900), fill=(255,241,211), outline=ink, width=7)
            draw.rectangle((120,340,310,560), fill=(111,166,194), outline=ink, width=7)
            draw.line((215,340,215,560), fill=ink, width=5)
            draw.line((120,450,310,450), fill=ink, width=5)
            draw.rounded_rectangle((390,590,600,790), radius=18, fill=(128,75,49), outline=ink, width=6)
            draw_text(draw, (420,635), "SAVINGS", font=get_font(26,True), fill=cream)
            draw.ellipse((455,690,535,770), fill=(255,205,76), outline=ink, width=5)
            draw_text(draw, (476,706), "₹", font=get_font(42,True), fill=(80,45,20))
        else:
            draw.rectangle((0,0,720,1280), fill=(255,192,65))
            for k in range(9):
                xx=360+k*100*math.cos(k*math.tau/9)
                yy=600+k*100*math.sin(k*math.tau/9)
                draw.line((360,610,xx,yy), fill=(255,226,139), width=8)
            draw.ellipse((245,365,475,595), fill=(255,220,120), outline=(108,75,36), width=9)
            draw_text(draw, (295,410), "1", font=get_font(130,True), fill=(122,74,25))
            draw.rounded_rectangle((120,760,600,920), radius=25, fill=(255,247,224), outline=ink, width=6)
            draw_text(draw, (170,795), "നിങ്ങൾ എന്ത് വാങ്ങും?", font=get_font(34,True), fill=(70,45,35))
        return labels[index]

    if battery:
        labels=["PHONE PROBLEM","SCREEN BRIGHTNESS","GAMING & VIDEO","LOW SIGNAL","BATTERY SETTINGS","QUICK TIP"]
        draw.rectangle((0,0,720,1280), fill=(235,220,191))
        draw.rectangle((0,900,720,1280), fill=(130,85,58))
        if index in (0,1,2,5):
            # Oversized smartphone with a readable battery illustration.
            draw.rounded_rectangle((220,250,500,850), radius=42, fill=(32,38,48), outline=(20,20,25), width=10)
            draw.rounded_rectangle((242,290,478,810), radius=20, fill=(177,211,224))
            draw.rounded_rectangle((305,325,415,380), radius=12, fill=(242,245,238), outline=ink, width=3)
            draw.rectangle((330,342,390,363), fill=(65,174,91))
            if index == 1:
                draw.ellipse((290,470,430,610), fill=(255,214,93), outline=ink, width=5)
                draw_text(draw, (330,510), "☀", font=get_font(62,True), fill=(110,75,35))
            elif index == 2:
                draw.rectangle((260,430,460,650), fill=(50,78,130))
                draw.polygon([(330,480),(330,600),(415,540)], fill=(255,255,255))
            elif index == 5:
                draw_text(draw, (280,500), "BATTERY", font=get_font(28,True), fill=(35,55,65))
                draw_text(draw, (320,560), "100%", font=get_font(48,True), fill=(35,125,70))
        elif index == 3:
            draw.line((560,300,560,890), fill=(65,65,68), width=14)
            for yy in (390,470,550):
                draw.arc((410,yy-70,710,yy+70),200,340,fill=(62,130,180),width=9)
            draw.ellipse((530,260,590,320), fill=(220,70,60), outline=ink, width=4)
        else:
            draw.rounded_rectangle((100,420,620,760), radius=24, fill=(47,65,79), outline=ink, width=6)
            draw_text(draw, (165,480), "BATTERY USAGE", font=get_font(36,True), fill=cream)
            for k,ww in enumerate((330,250,180)):
                yy=560+k*55
                draw.rounded_rectangle((165,yy,165+ww,yy+22), radius=10, fill=(77,190,125))
        return labels[index]

    if internet:
        labels=["NO INTERNET","MESSAGES","ONLINE PAYMENT","NETWORK TOWER","OFFLINE PLAN","STAY CONNECTED"]
        draw.rectangle((0,0,720,1280), fill=(193,218,231))
        draw.rectangle((0,900,720,1280), fill=(111,137,103))
        if index in (0,1,2,4,5):
            draw.rounded_rectangle((210,250,510,830), radius=40, fill=(32,38,48), outline=ink, width=8)
            draw.rounded_rectangle((232,290,488,790), radius=20, fill=(235,242,235))
            if index == 1:
                for k in range(3):
                    draw.rounded_rectangle((260,390+k*95,450,445+k*95), radius=15, fill=(130,190,220))
            elif index == 2:
                draw_text(draw, (285,420), "UPI", font=get_font(70,True), fill=(40,120,90))
                draw_text(draw, (280,540), "₹ 250", font=get_font(45,True), fill=(45,55,65))
            else:
                draw_text(draw, (275,430), "OFFLINE", font=get_font(35,True), fill=(45,65,80))
                draw.line((280,540,440,540), fill=(205,70,60), width=8)
        elif index == 3:
            draw.line((550,250,550,900), fill=(62,67,75), width=14)
            for yy in (390,500,610):
                draw.arc((390,yy-90,710,yy+90),200,340,fill=(55,135,190),width=10)
        else:
            draw.rectangle((80,420,640,800), fill=(220,235,235), outline=ink, width=6)
        return labels[index]

    if rain:
        labels=["RAIN CLOUD","ROOFTOP","SOIL","GROUNDWATER","RIVER","SAVE WATER"]
        draw.rectangle((0,0,720,1280), fill=(164,202,220))
        draw.rectangle((0,900,720,1280), fill=(107,139,91))
        if index == 0:
            for cx in (210,330,450):
                draw.ellipse((cx-100,330,cx+80,490), fill=(90,112,132))
            for k in range(9):
                xx=100+k*65
                draw.line((xx,510,xx-18,590), fill=(60,135,205), width=8)
        elif index == 1:
            draw.rectangle((90,450,630,850), fill=(225,188,137), outline=ink, width=6)
            draw.polygon([(50,470),(360,250),(670,470)], fill=(150,72,50), outline=ink)
            for k in range(5):
                xx=150+k*95
                draw.line((xx,470,xx-15,560), fill=(70,150,210), width=7)
        elif index in (2,3):
            draw.rectangle((0,500,720,910), fill=(116,78,50))
            for k in range(8):
                xx=40+k*90
                draw.ellipse((xx,620+(k%2)*65,xx+55,675+(k%2)*65), fill=(83,58,40))
            if index == 3:
                draw.rectangle((0,760,720,900), fill=(67,143,190))
                for k in range(7):
                    draw.arc((k*110,770,k*110+90,815),0,180,fill=(185,225,240),width=4)
        elif index == 4:
            draw.polygon([(0,600),(180,540),(360,620),(540,550),(720,600),(720,950),(0,950)], fill=(55,142,188))
            for k in range(8):
                xx=(k*97+frame*2)%720
                draw.arc((xx,700,xx+90,730),0,180,fill=(190,226,238),width=4)
        else:
            draw.ellipse((210,330,510,630), fill=(77,167,209), outline=ink, width=8)
            draw_text(draw, (290,420), "SAVE", font=get_font(58,True), fill=(255,255,255))
        return labels[index]

    if fuel:
        labels = ["PETROL STATION", "FUEL TANKER", "ROAD TRAFFIC", "ELECTRIC VEHICLE", "FUEL SUPPLY", "YOUR CHOICE"]
        # Keep the same location language across the sequence, with scene-specific foreground props.
        draw.rectangle((0, 0, 720, 1280), fill=(143, 202, 232))
        # Distant Kerala skyline, palms and roadside greenery.
        draw.rectangle((0, 690, 720, 940), fill=(106, 153, 100))
        for tx, ty in ((45, 470), (655, 455)):
            draw.rectangle((tx-7, ty+85, tx+7, 760), fill=(105, 73, 48))
            draw.ellipse((tx-68, ty-20, tx+4, ty+110), fill=(43, 119, 76))
            draw.ellipse((tx-5, ty-50, tx+70, ty+95), fill=(48, 133, 80))
        # Large branded canopy with visible roof depth and support columns.
        draw.polygon([(55, 405), (610, 405), (675, 485), (5, 485)], fill=(224, 229, 225), outline=ink)
        draw.polygon([(55, 405), (610, 405), (675, 485), (5, 485)], fill=(237, 239, 228), outline=ink)
        draw.rectangle((28, 470, 692, 515), fill=(191, 43, 39), outline=ink, width=4)
        for cx in (125, 355, 585):
            draw.rectangle((cx-13, 485, cx+13, 850), fill=(231, 226, 207), outline=ink, width=4)
        # Station shop and glass frontage.
        draw.rectangle((75, 515, 645, 850), fill=(242, 233, 207), outline=ink, width=6)
        draw.rectangle((95, 540, 625, 620), fill=(194, 43, 38), outline=ink, width=4)
        draw_text(draw, (205, 555), "PETROL STATION", font=get_font(30, True), fill=(255, 245, 215))
        draw.rectangle((110, 650, 610, 830), fill=(142, 192, 202), outline=ink, width=5)
        for wx in (275, 440):
            draw.line((wx, 650, wx, 830), fill=(245, 244, 224), width=7)
        # Three clearly recognizable fuel dispensers in the foreground.
        for px in (165, 360, 555):
            draw.rounded_rectangle((px-48, 680, px+48, 865), radius=13, fill=(231, 235, 230), outline=ink, width=6)
            draw.rounded_rectangle((px-31, 700, px+31, 750), radius=7, fill=(38, 54, 65), outline=ink, width=3)
            draw.rectangle((px-20, 712, px+20, 738), fill=(119, 206, 174))
            draw.rectangle((px-30, 770, px+30, 840), fill=(194, 43, 38), outline=ink, width=3)
            draw.line((px+46, 720, px+65, 775, px+61, 830), fill=(37, 43, 49), width=7)
            draw.line((px+61, 830, px+49, 842), fill=(37, 43, 49), width=8)
        # Road apron, lane markings and a moving car/tanker depending on the beat.
        draw.rectangle((0, 900, 720, 1280), fill=(63, 73, 77))
        draw.line((0, 1060, 720, 1060), fill=(242, 219, 153), width=8)
        for dash_x in (60, 210, 360, 510, 660):
            draw.line((dash_x, 1135, dash_x+70, 1135), fill=(242, 242, 224), width=7)
        if index == 1:
            draw.rounded_rectangle((85, 895, 485, 1085), radius=30, fill=(231, 226, 205), outline=ink, width=7)
            draw.rectangle((115, 925, 435, 1045), fill=(223, 231, 225), outline=ink, width=4)
            draw.rectangle((435, 950, 565, 1085), fill=(190, 48, 39), outline=ink, width=6)
            draw.ellipse((150, 1050, 230, 1130), fill=(35, 39, 43), outline=ink, width=5)
            draw.ellipse((455, 1050, 535, 1130), fill=(35, 39, 43), outline=ink, width=5)
        elif index in (2, 3, 4):
            car_x = 90 + int((frame * 3) % 430)
            draw.rounded_rectangle((car_x, 970, car_x+205, 1080), radius=28, fill=(53, 117, 165), outline=ink, width=6)
            draw.polygon([(car_x+38, 970), (car_x+78, 920), (car_x+160, 920), (car_x+185, 970)], fill=(135, 192, 207), outline=ink)
            for wheel_x in (car_x+45, car_x+160):
                draw.ellipse((wheel_x-25, 1050, wheel_x+25, 1100), fill=(34, 38, 42), outline=ink, width=4)
        if index == 5:
            draw.rounded_rectangle((190, 910, 530, 1085), radius=24, fill=(250, 238, 204), outline=ink, width=6)
            draw_text(draw, (245, 965), "FUEL OR EV?", font=get_font(30, True), fill=(47, 58, 62))
        return labels[index]

    if shop:
        # Six distinct story beats for a shop/supply-chain story. Keep the same
        # simple outlined 2D-cartoon language as the existing renderer.
        labels=["CLOSED STREET SHOP","DAILY ESSENTIALS","WAREHOUSE","DELIVERY TRUCK","SUPPLY CHAIN","AT HOME"]
        draw.rectangle((0,0,720,1280), fill=(244,216,173))
        draw.rectangle((0,900,720,1280), fill=(142,94,58))
        if index == 0:
            # Kerala street with a closed rolling shutter and signboard.
            draw.rectangle((0,610,720,930), fill=(178,197,183))
            draw.rectangle((65,280,655,840), fill=(236,205,157), outline=ink, width=8)
            draw.rectangle((65,280,655,390), fill=(180,48,38), outline=ink, width=5)
            draw_text(draw, (205,310), "LOCAL SHOP", font=get_font(38,True), fill=(255,239,196))
            draw.rectangle((125,420,595,790), fill=(132,139,145), outline=ink, width=7)
            for yy in range(455,780,38):
                draw.line((140,yy,580,yy), fill=(75,83,91), width=5)
            draw.rounded_rectangle((260,800,460,850), radius=12, fill=(86,55,39), outline=ink, width=5)
        elif index == 1:
            # Grocery interior: shelves and essential goods.
            draw.rectangle((45,230,675,890), fill=(250,235,205), outline=ink, width=7)
            for yy in (430,635,825):
                draw.rectangle((85,yy,635,yy+16), fill=(105,65,42), outline=ink, width=3)
            goods=[(226,102,63),(87,160,99),(234,186,72),(105,151,190)]
            for row,yy in enumerate((340,545,735)):
                for col in range(6):
                    xx=112+col*84
                    draw.rounded_rectangle((xx,yy,xx+54,yy+82), radius=9, fill=goods[(row+col)%4], outline=ink, width=4)
            draw.ellipse((475,260,575,360), fill=(255,242,205), outline=ink, width=4)
            draw_text(draw, (490,286), "MILK", font=get_font(20,True), fill=(60,70,75))
        elif index == 2:
            # Warehouse racks and stacked cartons.
            draw.rectangle((40,250,680,890), fill=(207,221,224), outline=ink, width=7)
            draw.rectangle((65,300,655,350), fill=(83,100,111))
            for xx in (100,320,540):
                draw.rectangle((xx,360,xx+18,860), fill=(77,83,88))
            for row,yy in enumerate((390,600,790)):
                for col in range(3):
                    xx=125+col*165
                    draw.rectangle((xx,yy,xx+125,yy+115), fill=[(207,151,91),(184,119,75),(222,178,112)][(row+col)%3], outline=ink, width=5)
                    draw.line((xx+62,yy,xx+62,yy+115), fill=(119,78,48), width=3)
        elif index == 3:
            # Delivery truck on a road.
            draw.rectangle((0,700,720,930), fill=(89,105,100))
            draw.line((0,815,720,815), fill=(245,222,151), width=8)
            draw.rounded_rectangle((90,490,475,760), radius=28, fill=(74,145,176), outline=ink, width=8)
            draw.rectangle((475,565,615,760), fill=(220,91,66), outline=ink, width=8)
            draw.polygon([(500,585),(575,585),(600,650),(500,650)], fill=(184,224,233), outline=ink)
            for cx in (205,525):
                draw.ellipse((cx-52,720,cx+52,824), fill=(38,43,48), outline=ink, width=5)
                draw.ellipse((cx-23,749,cx+23,795), fill=(220,220,210), outline=ink, width=4)
            draw_text(draw, (170,575), "DELIVERY", font=get_font(30,True), fill=(255,255,255))
        elif index == 4:
            # Connected supply chain: warehouse, vehicle and storefront.
            draw.rectangle((55,340,250,660), fill=(215,178,127), outline=ink, width=6)
            draw.polygon([(35,355),(150,260),(270,355)], fill=(153,83,57), outline=ink)
            for xx in (90,155):
                draw.rectangle((xx,435,xx+48,510), fill=(191,133,82), outline=ink, width=3)
            draw.rounded_rectangle((300,445,435,560), radius=18, fill=(72,139,169), outline=ink, width=6)
            draw.ellipse((320,535,365,580), fill=(45,48,52), outline=ink, width=4)
            draw.ellipse((405,535,450,580), fill=(45,48,52), outline=ink, width=4)
            draw.rectangle((500,360,665,665), fill=(235,205,157), outline=ink, width=6)
            draw.rectangle((500,360,665,425), fill=(180,48,38))
            draw_text(draw, (515,378), "SHOP", font=get_font(25,True), fill=(255,239,196))
            draw.line((260,495,300,495), fill=(58,119,89), width=9)
            draw.polygon([(292,480),(312,495),(292,510)], fill=(58,119,89))
            draw.line((450,495,500,495), fill=(58,119,89), width=9)
            draw.polygon([(492,480),(512,495),(492,510)], fill=(58,119,89))
        else:
            # Home kitchen counter with everyday essentials.
            draw.rectangle((55,260,665,900), fill=(255,241,211), outline=ink, width=7)
            draw.rectangle((95,690,625,790), fill=(139,83,53), outline=ink, width=5)
            draw.rectangle((135,510,230,680), fill=(238,230,205), outline=ink, width=4)
            draw_text(draw, (145,565), "RICE", font=get_font(22,True), fill=(65,65,60))
            draw.rounded_rectangle((285,545,380,680), radius=14, fill=(239,239,223), outline=ink, width=4)
            draw_text(draw, (302,590), "MILK", font=get_font(22,True), fill=(65,65,60))
            draw.ellipse((445,565,545,665), fill=(217,67,55), outline=ink, width=4)
            draw.ellipse((535,580,610,655), fill=(88,155,82), outline=ink, width=4)
        return labels[index]

    # General scene-specific fallback: indoor room, street, classroom, or outdoor landscape.
    labels=["INTRO","EXPLANATION","HOW IT WORKS","REAL-LIFE EFFECT","SOLUTION","FINAL QUESTION"]
    if index in (0,1,2):
        draw.rectangle((0,0,720,1280), fill=(239,219,181))
        draw.rectangle((0,900,720,1280), fill=(137,91,60))
        draw.rectangle((65,230,655,900), fill=(250,238,210), outline=ink, width=7)
        draw.rectangle((105,300,300,520), fill=(133,184,204), outline=ink, width=6)
        draw.line((200,300,200,520), fill=ink, width=4)
        draw.line((105,410,300,410), fill=ink, width=4)
        draw.rounded_rectangle((365,610,600,790), radius=15, fill=(139,83,53), outline=ink, width=5)
    else:
        draw.rectangle((0,0,720,1280), fill=(170,207,222))
        draw.rectangle((0,900,720,1280), fill=(89,135,92))
        draw.polygon([(0,780),(150,660),(310,760),(500,640),(720,760),(720,930),(0,930)], fill=(104,153,110))
    return labels[index]


def draw_scene_frame(index: int, line: str, title: str, frame: int, scene_frames: int, output_frame: int):
    """Render a cinematic scene with a location change, parallax, character acting and subtitles."""
    phase = (frame / max(scene_frames, 1)) * math.tau
    progress = frame / max(scene_frames - 1, 1)
    # Smoother cinematic camera drift and a more expressive, continuously moving actor.
    camera = int(16 * math.sin(phase * 0.45) + 7 * math.sin(phase * 0.9))
    bob = int(8 * math.sin(phase * 2) + 2 * math.sin(phase * 4))
    walk = 31 * math.sin(phase * 1.65)
    x = int(350 + 46 * math.sin(phase * 0.72) + walk)
    head_y = 680 + bob
    body_lean = int(8 * math.sin(phase * 1.1))
    action_pulse = (0.5 + 0.5 * math.sin(phase * 1.5))
    ink = (28, 35, 42)

    sky = Image.new("RGB", (WIDTH, HEIGHT), (238, 218, 185))
    draw = ImageDraw.Draw(sky)
    scene_label = draw_story_background(draw, index, line, title, frame, phase, camera)

    # Floating dust/firefly particles add depth and motion between scene cuts.
    for particle in range(9):
        px = int((particle * 67 + frame * (1.2 + (particle % 3) * 0.35)) % WIDTH)
        py = int(280 + (particle * 83 + frame * (0.45 + (particle % 2) * 0.2)) % 560)
        radius = 2 + (particle % 3)
        glow = int(125 + 90 * (0.5 + 0.5 * math.sin(phase + particle)))
        draw.ellipse((px-radius, py-radius, px+radius, py+radius), fill=(glow, min(245, glow+22), 170))

    # Render the presenter on a separate transparent layer so it can be positioned
    # above the platform subtitle safe area without clipping the character.
    actor_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    actor_draw = ImageDraw.Draw(actor_layer)
    # Polished 2D cartoon host: rounded silhouette, layered hair, expressive face,
    # outlined clothes, hands and shoes. Subtle motion keeps the character alive.
    shadow_width = int(76 + 12 * action_pulse)
    actor_draw.ellipse((x-shadow_width, 1110, x+shadow_width, 1152), fill=(30, 42, 48))
    # Six distinct 2D character designs. Each scene has a stable identity,
    # while the same character stays consistent across all frames in that scene.
    character_styles = [
        {"skin": (132, 83, 59), "light": (177, 121, 91), "shirt": (55, 119, 93), "accent": (105, 174, 139), "pants": (43, 48, 61), "hair": (25, 22, 23), "hair_style": 0, "face": 0},
        {"skin": (176, 119, 85), "light": (211, 157, 119), "shirt": (53, 101, 155), "accent": (107, 155, 204), "pants": (55, 58, 73), "hair": (38, 29, 24), "hair_style": 2, "face": 1},
        {"skin": (105, 66, 49), "light": (153, 103, 78), "shirt": (191, 133, 48), "accent": (230, 181, 83), "pants": (48, 55, 70), "hair": (28, 24, 22), "hair_style": 3, "face": 2},
        {"skin": (151, 96, 69), "light": (190, 132, 99), "shirt": (111, 75, 145), "accent": (163, 123, 194), "pants": (46, 52, 65), "hair": (35, 27, 25), "hair_style": 4, "face": 0},
        {"skin": (188, 137, 101), "light": (220, 169, 128), "shirt": (44, 128, 139), "accent": (94, 183, 185), "pants": (52, 58, 72), "hair": (43, 31, 26), "hair_style": 5, "face": 1},
        {"skin": (132, 83, 59), "light": (177, 121, 91), "shirt": (145, 68, 48), "accent": (191, 111, 83), "pants": (43, 48, 61), "hair": (25, 22, 23), "hair_style": 1, "face": 1},
    ]
    style = character_styles[index % len(character_styles)]
    skin, skin_light = style["skin"], style["light"]
    outline = (38, 35, 43)
    shirt, shirt_light, trousers = style["shirt"], style["accent"], style["pants"]
    hair_colour = style["hair"]

    # Legs and rounded shoes.
    leg_swing = int(24 * math.sin(phase * 1.65))
    actor_draw.line((x-20, 900, x-38+leg_swing, 1082), fill=outline, width=34)
    actor_draw.line((x+20, 900, x+40-leg_swing, 1082), fill=outline, width=34)
    actor_draw.line((x-20, 900, x-38+leg_swing, 1080), fill=trousers, width=25)
    actor_draw.line((x+20, 900, x+40-leg_swing, 1080), fill=trousers, width=25)
    actor_draw.rounded_rectangle((x-77+leg_swing, 1068, x-20+leg_swing, 1100), radius=14, fill=outline)
    actor_draw.rounded_rectangle((x+18-leg_swing, 1068, x+78-leg_swing, 1100), radius=14, fill=outline)
    actor_draw.rounded_rectangle((x-72+leg_swing, 1065, x-25+leg_swing, 1091), radius=11, fill=(239, 231, 215))
    actor_draw.rounded_rectangle((x+23-leg_swing, 1065, x+73-leg_swing, 1091), radius=11, fill=(239, 231, 215))

    # Neck and shirt torso.
    actor_draw.rounded_rectangle((x-24, 730+bob, x+24, 805+bob), radius=13, fill=outline)
    actor_draw.rounded_rectangle((x-18, 735+bob, x+18, 800+bob), radius=10, fill=skin)
    actor_draw.rounded_rectangle((x-83+body_lean, 780+bob, x+83+body_lean, 950+bob), radius=42, fill=outline)
    actor_draw.rounded_rectangle((x-73+body_lean, 790+bob, x+73+body_lean, 940+bob), radius=35, fill=shirt)
    actor_draw.arc((x-48+body_lean, 788+bob, x+48+body_lean, 852+bob), 5, 175, fill=shirt_light, width=7)
    actor_draw.line((x-48+body_lean, 850+bob, x-60+body_lean, 915+bob), fill=shirt_light, width=4)

    # Arms with rounded sleeves and hands; gestures vary by scene.
    arm_wave = int(28 * math.sin(phase * 1.8))
    if index in (1, 5):
        left_hand = (x-122, 880+arm_wave)
        right_hand = (x+112, 748-arm_wave)
    elif index == 3:
        left_hand = (x-116, 885-arm_wave)
        right_hand = (x+118, 870+arm_wave)
    else:
        left_hand = (x-120, 884-arm_wave)
        right_hand = (x+120, 884+arm_wave)
    for side, hand in ((-1, left_hand), (1, right_hand)):
        shoulder = (x+side*61+body_lean, 815+bob)
        elbow = (int((shoulder[0]+hand[0])/2), int((shoulder[1]+hand[1])/2))
        actor_draw.line((shoulder, elbow), fill=outline, width=35)
        actor_draw.line((shoulder, elbow), fill=shirt, width=25)
        actor_draw.line((elbow, hand), fill=outline, width=27)
        actor_draw.line((elbow, hand), fill=skin, width=18)
        hx, hy = hand
        actor_draw.ellipse((hx-15, hy-15, hx+15, hy+15), fill=outline)
        actor_draw.ellipse((hx-11, hy-11, hx+11, hy+11), fill=skin_light)

    # Ears, face and hair silhouette.
    face_y = 665 + bob
    face_variant = style["face"]
    face_left = x - (57 if face_variant == 1 else 53)
    face_right = x + (57 if face_variant == 1 else 53)
    actor_draw.ellipse((x-66, face_y-8, x-34, face_y+42), fill=outline)
    actor_draw.ellipse((x+34, face_y-8, x+66, face_y+42), fill=outline)
    if face_variant == 0:
        actor_draw.rounded_rectangle((face_left, face_y-12, face_right, face_y+105), radius=39, fill=outline)
        actor_draw.rounded_rectangle((face_left+7, face_y-6, face_right-7, face_y+98), radius=34, fill=skin_light)
    elif face_variant == 1:
        actor_draw.ellipse((face_left, face_y-12, face_right, face_y+112), fill=outline)
        actor_draw.ellipse((face_left+7, face_y-6, face_right-7, face_y+105), fill=skin_light)
    else:
        actor_draw.ellipse((face_left-3, face_y-12, face_right+3, face_y+108), fill=outline)
        actor_draw.ellipse((face_left+5, face_y-6, face_right-5, face_y+101), fill=skin_light)

    # Scene-specific hairstyles: short fringe, curls, side-part, long hair, bun and afro.
    hair_style = style["hair_style"]
    if hair_style == 0:
        actor_draw.pieslice((x-60, face_y-42, x+60, face_y+70), 180, 360, fill=hair_colour)
        actor_draw.polygon([(x-57,face_y+8),(x-44,face_y-16),(x-28,face_y+3),(x-10,face_y-19),
                      (x+8,face_y+1),(x+27,face_y-14),(x+48,face_y+8),(x+52,face_y+24),
                      (x-53,face_y+24)], fill=hair_colour)
    elif hair_style == 1:
        for hx,hy,rad in ((-43,-10,24),(-18,-25,25),(12,-23,25),(39,-8,25),(-52,12,18),(51,12,18)):
            actor_draw.ellipse((x+hx-rad,face_y+hy-rad,x+hx+rad,face_y+hy+rad),fill=hair_colour)
        actor_draw.rectangle((x-52,face_y+2,x+52,face_y+24),fill=hair_colour)
    elif hair_style == 2:
        actor_draw.pieslice((x-59,face_y-42,x+59,face_y+65),180,360,fill=hair_colour)
        actor_draw.polygon([(x-58,face_y+8),(x-38,face_y-22),(x-4,face_y-29),
                      (x+34,face_y-16),(x+55,face_y+8),(x+48,face_y+23),(x-52,face_y+23)],fill=hair_colour)
        actor_draw.arc((x-8,face_y-42,x+58,face_y+25),190,300,fill=(125,83,53),width=5)
    elif hair_style == 3:
        actor_draw.pieslice((x-63,face_y-45,x+63,face_y+72),180,360,fill=hair_colour)
        actor_draw.rounded_rectangle((x-62,face_y+4,x-38,face_y+125),radius=12,fill=hair_colour)
        actor_draw.rounded_rectangle((x+38,face_y+4,x+62,face_y+125),radius=12,fill=hair_colour)
        actor_draw.polygon([(x-60,face_y+10),(x-38,face_y-24),(x,face_y-34),(x+43,face_y-15),
                      (x+60,face_y+15),(x+48,face_y+28),(x-52,face_y+28)],fill=hair_colour)
    elif hair_style == 4:
        actor_draw.pieslice((x-58,face_y-39,x+58,face_y+68),180,360,fill=hair_colour)
        actor_draw.ellipse((x+22,face_y-52,x+68,face_y-6),fill=hair_colour)
        actor_draw.polygon([(x-56,face_y+12),(x-35,face_y-17),(x-10,face_y-23),
                      (x+19,face_y-13),(x+50,face_y+11),(x+49,face_y+25),(x-52,face_y+25)],fill=hair_colour)
    else:
        for hx,hy,rad in ((-42,-14,25),(-20,-34,26),(8,-37,28),(36,-24,25),(52,-1,22),(-53,8,21)):
            actor_draw.ellipse((x+hx-rad,face_y+hy-rad,x+hx+rad,face_y+hy+rad),fill=hair_colour)
        actor_draw.rectangle((x-48,face_y-4,x+48,face_y+24),fill=hair_colour)
    # Large animated eyes and eyebrows.
    eye_y = face_y+40
    blink = 0.18 if (int(phase*3) % 19 == 0) else 1.0
    for eye_x in (x-23, x+23):
        actor_draw.ellipse((eye_x-14, eye_y-15*blink, eye_x+14, eye_y+15*blink), fill=(255,255,255), outline=outline, width=4)
        if blink > 0.5:
            pupil_x = eye_x + int(3*math.sin(phase))
            actor_draw.ellipse((pupil_x-6, eye_y-8, pupil_x+6, eye_y+8), fill=(42, 48, 60))
            actor_draw.ellipse((pupil_x-2, eye_y-6, pupil_x+1, eye_y-2), fill=(255,255,255))
        actor_draw.arc((eye_x-17, eye_y-31, eye_x+17, eye_y-12), 195, 345, fill=outline, width=5)
    # Nose and talking mouth; mouth opens rhythmically for a lively narrator.
    actor_draw.ellipse((x-4, face_y+62, x+4, face_y+70), fill=(190, 116, 87))
    mouth_open = int(5 + 5 * (0.5 + 0.5 * math.sin(phase*5)))
    if index in (0, 5):
        actor_draw.ellipse((x-11, face_y+78, x+11, face_y+78+mouth_open*2), fill=(112, 48, 55), outline=outline, width=3)
    else:
        actor_draw.arc((x-14, face_y+72, x+14, face_y+94), 5, 175, fill=(112, 48, 55), width=4)
    actor_draw.ellipse((x-37, face_y+67, x-25, face_y+73), fill=(231, 139, 127))
    actor_draw.ellipse((x+25, face_y+67, x+37, face_y+73), fill=(231, 139, 127))

    # Brief action accents make important beats read clearly even on a phone screen.
    if index in (0, 3, 5) and action_pulse > 0.82:
        actor_draw.arc((x-78, head_y-84, x+78, head_y+72), 205, 330, fill=(255, 219, 132), width=4)
    # Small story cue prop to make actions more readable.
    if index in (1, 4):
        actor_draw.rounded_rectangle((x+65, head_y+115, x+112, head_y+178), radius=8, fill=(239, 187, 77), outline=ink, width=3)

    sky.paste(actor_layer, (0, -220), actor_layer)

    # Cinematic scene marker, title and high-contrast Malayalam subtitles.
    title_font = get_font(30, bold=True)
    body_font = get_font(31, bold=True)
    draw.rounded_rectangle((28, 30, 692, 124), radius=22, fill=(17, 27, 43), outline=(246, 190, 87), width=3)
    draw_text(draw, (48, 54), title, font=title_font, fill=(255, 255, 255), stroke_width=1, stroke_fill=(17, 27, 43))
    draw.rounded_rectangle((515, 142, 680, 190), radius=14, fill=(17, 27, 43))
    draw_text(draw, (535, 151), scene_label, font=get_font(18, True), fill=(255, 213, 125))
    accent_colors = [(255, 202, 82), (102, 220, 231), (255, 132, 119), (160, 232, 164), (255, 202, 82), (190, 166, 255)]
    accent = accent_colors[index % len(accent_colors)]
    draw.rounded_rectangle((24, 980, 696, 1180), radius=25, fill=(15, 24, 37), outline=accent, width=4)
    draw.rounded_rectangle((52, 1000, 112, 1009), radius=4, fill=accent)
    rows = wrap_text(draw, line, body_font, 575)
    y = 1028
    for row in rows[:3]:
        draw_text(draw, (58, y), row, font=body_font, fill=(255, 255, 255), stroke_width=2, stroke_fill=(10, 15, 23))
        y += 44

    FRAMES.mkdir(parents=True, exist_ok=True)
    sky.save(FRAMES / f"frame_{output_frame:06d}.jpg", quality=92, subsampling=0, optimize=True)

def create_voice(text: str, destination: Path) -> None:
    """Generate narration using the selected provider (Giggy by default)."""
    if not text.strip():
        raise RuntimeError("Narration text is empty.")

    provider = os.environ.get("TTS_PROVIDER", "giggy").strip().lower()
    if provider == "elevenlabs":
        api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
        voice_id = os.environ.get("ELEVENLABS_VOICE_ID", "").strip()
        if not api_key or not voice_id:
            raise RuntimeError("Set ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID in GitHub Actions secrets.")
        model_id = os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2").strip()
        mp3 = destination.with_suffix(".mp3")
        try:
            usage = generate_speech(
                text, voice_id, mp3, model_id=model_id, api_key=api_key
            )
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(mp3),
                "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(destination)
            ], check=True, timeout=120)
        except Exception as error:
            mp3.unlink(missing_ok=True)
            raise RuntimeError(f"ElevenLabs Malayalam TTS failed: {error}") from error
        finally:
            mp3.unlink(missing_ok=True)
        if not destination.is_file() or destination.stat().st_size < 1024:
            raise RuntimeError("ElevenLabs MP3 to WAV conversion failed.")
        print(
            "ElevenLabs TTS complete: "
            f"{usage.get('characters_sent')} chars; "
            f"account usage {usage.get('characters_used_after')}/"
            f"{usage.get('character_limit')}."
        )
        return
    if provider != "giggy":
        raise RuntimeError("Unsupported TTS_PROVIDER. Choose 'giggy' or 'elevenlabs'.")

    api_key = os.environ.get("GIGGY_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GIGGY_API_KEY is missing. Add it to GitHub Actions repository secrets.")

    # Default to the user-selected public Giggy Malayalam voice (Vijayan Kumar).
    # GIGGY_VOICE_ID remains an optional override for deliberate future voice changes.
    default_voice_id = "1766d8a7-69da-5346-8385-6339598f6a95"
    voice_id = os.environ.get("GIGGY_VOICE_ID", "").strip() or default_voice_id
    voice_name = "Vijayan Kumar" if voice_id == default_voice_id else "configured Malayalam voice"

    request_body = {
        "text": text,
        "voice_id": voice_id,
        "model_id": "giggyspeech",
        "mode": "batch",
        "output_format": "mp3_24000_160",
        "voice_settings": {"speed": 1},
    }
    request = urllib.request.Request(
        "https://api.giggy.ai/v1/text-to-speech",
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "xi-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
            "Idempotency-Key": "simuli-" + hashlib.sha256((voice_id + "\\0" + text).encode("utf-8")).hexdigest(),
        },
        method="POST",
    )
    mp3 = destination.with_suffix(".mp3")
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            audio_bytes = response.read()
        if len(audio_bytes) < 1024:
            raise RuntimeError("Giggy returned an empty or unexpectedly small MP3.")
        mp3.write_bytes(audio_bytes)
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(mp3),
            "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(destination)
        ], check=True, timeout=120)
    except Exception as error:
        mp3.unlink(missing_ok=True)
        if isinstance(error, urllib.error.HTTPError):
            detail = error.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"Giggy TTS request failed with HTTP {error.code}: {detail}") from error
        raise RuntimeError("Giggy Malayalam TTS failed: " + type(error).__name__) from error
    finally:
        mp3.unlink(missing_ok=True)

    if not destination.is_file() or destination.stat().st_size < 1024:
        raise RuntimeError("Giggy MP3 to WAV conversion failed.")
    print("Giggy Batch Malayalam voice selected: " + voice_name)

def probe_duration(audio: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(audio)],
        check=True, capture_output=True, text=True
    )
    return max(float(result.stdout.strip()), 1.0)


def main():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("FFmpeg and ffprobe are required.")
    if FRAMES.exists():
        shutil.rmtree(FRAMES)
    OUT.mkdir(exist_ok=True)

    global TITLE, LINES
    TITLE, LINES = generate_story()
    # One Giggy Batch TTS call for the complete six-scene narration. Paragraph breaks
    # encourage a natural pause between scenes while keeping the daily request count low.
    narration_text = "\n\n".join(LINES)
    audio = OUT / "narration.wav"
    create_voice(narration_text, audio)
    total_duration = probe_duration(audio)

    # Estimate each scene's visual duration from its spoken word count. The single
    # narration track remains continuous; this avoids six separate TTS API requests.
    scene_weights = [max(len(line.split()), 1) for line in LINES]
    total_weight = sum(scene_weights)
    scene_durations = [total_duration * weight / total_weight for weight in scene_weights]

    frame_number = 0
    for scene_index, (line, scene_duration) in enumerate(zip(LINES, scene_durations)):
        scene_frames = max(int(math.ceil(scene_duration * FPS)), FPS * 2)
        for local_frame in range(scene_frames):
            draw_scene_frame(scene_index, line, TITLE, local_frame, scene_frames, frame_number)
            frame_number += 1
        print(f"Rendered scene {scene_index + 1}/{len(LINES)}: estimated {scene_duration:.1f}s")

    final_video = OUT / "daily_malayalam_stickman.mp4"
    # Encode the image sequence with narration in one pass (avoid a second full video encode).
    subprocess.run([
        "ffmpeg", "-y", "-framerate", str(FPS), "-i",
        str(FRAMES / "frame_%06d.jpg"), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", "scale=1080:1920:flags=lanczos,setsar=1",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", "30", "-fps_mode", "cfr",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
        "-shortest", "-movflags", "+faststart", str(final_video)
    ], check=True)
    print(f"Created 1080x1920 animated video: {final_video} ({frame_number} frames at {FPS} fps)")


if __name__ == "__main__":
    main()
