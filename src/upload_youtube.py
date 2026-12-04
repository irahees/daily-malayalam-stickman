from __future__ import annotations
"""Upload the six-video batch to the verified YouTube channel as PRIVATE.

The manifest makes successful uploads idempotent across workflow retries.
"""
import csv
import json
import os
import sys
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT=Path(__file__).resolve().parents[1]
BATCH=ROOT/"output"/"batch"
MANIFEST=ROOT/"tracking"/"youtube_uploads.json"
TRACKER=ROOT/"tracking"/"07_tracker.csv"
SCOPE="https://www.googleapis.com/auth/youtube.upload"
FIELDS=["batch_date_ist","video","platform","title","scheduled_date_ist","scheduled_time_ist","status","buffer_post_id","views","watch_time_seconds","average_watch_time_seconds","reach","shares","sends","saves","follows","notes"]

def env(name):
    value=os.environ.get(name,"").strip()
    if not value: raise RuntimeError("Missing GitHub Actions secret: "+name)
    return value

def save_manifest(data):
    MANIFEST.parent.mkdir(parents=True,exist_ok=True)
    tmp=MANIFEST.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(MANIFEST)

def record_tracker(day,filename,title,video_id):
    rows=[]
    if TRACKER.exists():
        with TRACKER.open(newline="",encoding="utf-8") as f:
            reader=csv.DictReader(f)
            if reader.fieldnames!=FIELDS: raise RuntimeError("Tracker schema mismatch; refusing to overwrite.")
            rows=list(reader)
    found=False
    for row in rows:
        if row["batch_date_ist"]==day and row["video"]==filename and row["platform"]=="youtube":
            row["status"]="uploaded_private"; row["notes"]="youtube_video_id="+video_id; found=True; break
    if not found:
        rows.append(dict(batch_date_ist=day,video=filename,platform="youtube",title=title,scheduled_date_ist="",scheduled_time_ist="",status="uploaded_private",buffer_post_id="",views="",watch_time_seconds="",average_watch_time_seconds="",reach="",shares="",sends="",saves="",follows="",notes="youtube_video_id="+video_id))
    tmp=TRACKER.with_suffix(".csv.tmp")
    with tmp.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS); writer.writeheader(); writer.writerows(rows)
    tmp.replace(TRACKER)

def main():
    creds=Credentials(token=None,refresh_token=env("YOUTUBE_REFRESH_TOKEN"),token_uri="https://oauth2.googleapis.com/token",client_id=env("YOUTUBE_CLIENT_ID"),client_secret=env("YOUTUBE_CLIENT_SECRET"),scopes=[SCOPE])
    expected=env("YOUTUBE_CHANNEL_ID")
    creds.refresh(Request())
    yt=build("youtube","v3",credentials=creds,cache_discovery=False)
    channels=yt.channels().list(part="id",mine=True,maxResults=1).execute().get("items",[])
    if len(channels)!=1 or channels[0].get("id")!=expected:
        raise RuntimeError("Authorized Google account does not own YOUTUBE_CHANNEL_ID. No upload attempted.")
    videos=sorted(BATCH.glob("*.mp4"))
    if len(videos)!=6: raise RuntimeError(f"Expected exactly six MP4 files; found {len(videos)}.")
    manifest=json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"uploads":{}}
    if not isinstance(manifest.get("uploads"),dict): raise RuntimeError("Invalid upload manifest; refusing duplicate-risk upload.")
    uploaded=0
    for path in videos:
        meta_path=path.with_suffix(".json")
        if not meta_path.is_file() or path.stat().st_size<100000: raise RuntimeError("Invalid video or missing metadata: "+path.name)
        meta=json.loads(meta_path.read_text(encoding="utf-8"))
        day=str(meta.get("batch_date_ist","")).strip()
        title=str(meta.get("title","")).strip()
        desc=str(meta.get("youtube_description","")).strip()
        if not day or not title or not desc: raise RuntimeError("Incomplete metadata: "+path.name)
        key=day+"/"+path.name
        if key in manifest["uploads"]:
            print("Already uploaded; skipping "+path.name); continue
        body={"snippet":{"title":title[:100],"description":desc[:5000],"tags":[str(t).lstrip("#")[:30] for t in meta.get("hashtags",[])],"categoryId":"27"},"status":{"privacyStatus":"private","selfDeclaredMadeForKids":False}}
        media=MediaFileUpload(str(path),mimetype="video/mp4",chunksize=8*1024*1024,resumable=True)
        request=yt.videos().insert(part="snippet,status",body=body,media_body=media)
        response=None
        while response is None:
            status,response=request.next_chunk()
            if status: print(f"{path.name}: {int(status.progress()*100)}%")
        video_id=response.get("id")
        if not video_id: raise RuntimeError("YouTube returned no video ID for "+path.name)
        manifest["uploads"][key]={"video_id":video_id,"title":title,"privacy":"private"}
        save_manifest(manifest)
        record_tracker(day,path.name,title,video_id)
        uploaded+=1
        print(f"UPLOADED PRIVATE {path.name}: https://www.youtube.com/watch?v={video_id}")
    print(f"Complete: {uploaded} new uploads; {6-uploaded} already recorded.")
    print("All videos remain PRIVATE; no publish time was assigned.")

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("UPLOAD ERROR: "+str(exc)[:600]); sys.exit(1)
