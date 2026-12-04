from __future__ import annotations
"""Persist generated topics and upload the six-video batch as PRIVATE YouTube videos."""
import csv, json, os, sys
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

ROOT=Path(__file__).resolve().parents[1]
BATCH=ROOT/"output"/"batch"
MANIFEST=ROOT/"tracking"/"youtube_uploads.json"
TRACKER=ROOT/"tracking"/"07_tracker.csv"
TOPICS=ROOT/"topics.csv"
SCOPES=["https://www.googleapis.com/auth/youtube.upload","https://www.googleapis.com/auth/youtube.readonly"]
TRACKER_FIELDS=["batch_date_ist","video","platform","title","scheduled_date_ist","scheduled_time_ist","status","buffer_post_id","views","watch_time_seconds","average_watch_time_seconds","reach","shares","sends","saves","follows","notes"]
TOPIC_FIELDS=["topic","title","batch_date_ist","video"]

def env(name):
    value=os.environ.get(name,"").strip()
    if not value: raise RuntimeError("Missing GitHub Actions secret: "+name)
    return value

def norm(value):
    return " ".join(str(value or "").split()).casefold()

def persist_generated_ledgers(videos):
    """Record generated topics before OAuth/upload, even if upload later fails."""
    TRACKER.parent.mkdir(parents=True,exist_ok=True)
    tracker_rows=[]
    if TRACKER.exists():
        with TRACKER.open(newline="",encoding="utf-8") as f:
            reader=csv.DictReader(f)
            if reader.fieldnames!=TRACKER_FIELDS: raise RuntimeError("Tracker schema mismatch; refusing to overwrite.")
            tracker_rows=list(reader)
    tracker_keys={(r.get("batch_date_ist"),r.get("video"),r.get("platform")) for r in tracker_rows}
    topic_rows=[]
    if TOPICS.exists():
        with TOPICS.open(newline="",encoding="utf-8") as f:
            reader=csv.DictReader(f)
            if reader.fieldnames!=TOPIC_FIELDS: raise RuntimeError("topics.csv schema mismatch; refusing to overwrite.")
            topic_rows=list(reader)
    topic_keys={(norm(r.get("topic")),norm(r.get("title"))) for r in topic_rows}
    for path in videos:
        meta=json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        day=str(meta.get("batch_date_ist","")).strip()
        title=str(meta.get("title","")).strip()
        topic=str(meta.get("topic","")).strip()
        if not day or not title or not topic: raise RuntimeError("Missing topic/title/date in "+path.name)
        if (norm(topic),norm(title)) not in topic_keys:
            topic_rows.append({"topic":topic,"title":title,"batch_date_ist":day,"video":path.name})
            topic_keys.add((norm(topic),norm(title)))
        key=(day,path.name,"youtube")
        if key not in tracker_keys:
            tracker_rows.append({"batch_date_ist":day,"video":path.name,"platform":"youtube","title":title,"scheduled_date_ist":"","scheduled_time_ist":"","status":"awaiting_approval","buffer_post_id":"","views":"","watch_time_seconds":"","average_watch_time_seconds":"","reach":"","shares":"","sends":"","saves":"","follows":"","notes":"Generated and validated; upload pending."})
            tracker_keys.add(key)
    for target,fields,rows in ((TRACKER,TRACKER_FIELDS,tracker_rows),(TOPICS,TOPIC_FIELDS,topic_rows)):
        tmp=target.with_suffix(target.suffix+".tmp")
        with tmp.open("w",newline="",encoding="utf-8") as f:
            writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader(); writer.writerows(rows)
        tmp.replace(target)

def update_tracker_status(day,filename,video_id):
    with TRACKER.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=TRACKER_FIELDS: raise RuntimeError("Tracker schema mismatch.")
        rows=list(reader)
    found=False
    for row in rows:
        if row.get("batch_date_ist")==day and row.get("video")==filename and row.get("platform")=="youtube":
            row["status"]="uploaded_private"; row["notes"]="youtube_video_id="+video_id; found=True; break
    if not found: raise RuntimeError("Generated tracker row missing for "+filename)
    tmp=TRACKER.with_suffix(".csv.tmp")
    with tmp.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=TRACKER_FIELDS); writer.writeheader(); writer.writerows(rows)
    tmp.replace(TRACKER)

def save_manifest(data):
    MANIFEST.parent.mkdir(parents=True,exist_ok=True)
    tmp=MANIFEST.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(MANIFEST)

def main():
    videos=sorted(BATCH.glob("*.mp4"))
    if len(videos)!=6: raise RuntimeError(f"Expected exactly six MP4 files; found {len(videos)}.")
    for path in videos:
        if not path.with_suffix(".json").is_file() or path.stat().st_size<100000:
            raise RuntimeError("Invalid video or missing metadata: "+path.name)
    # Save the never-repeat ledger before any network-dependent OAuth step.
    persist_generated_ledgers(videos)
    creds=Credentials(token=None,refresh_token=env("YOUTUBE_REFRESH_TOKEN"),token_uri="https://oauth2.googleapis.com/token",client_id=env("YOUTUBE_CLIENT_ID"),client_secret=env("YOUTUBE_CLIENT_SECRET"),scopes=SCOPES)
    expected=env("YOUTUBE_CHANNEL_ID")
    creds.refresh(Request())
    yt=build("youtube","v3",credentials=creds,cache_discovery=False)
    channels=yt.channels().list(part="id",mine=True,maxResults=1).execute().get("items",[])
    if len(channels)!=1 or channels[0].get("id")!=expected:
        raise RuntimeError("Authorized account does not own YOUTUBE_CHANNEL_ID. No videos uploaded.")
    manifest=json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"uploads":{}}
    if not isinstance(manifest.get("uploads"),dict): raise RuntimeError("Invalid upload manifest; refusing duplicate-risk upload.")
    uploaded=0
    for path in videos:
        meta=json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        day=str(meta["batch_date_ist"]).strip()
        title=str(meta["title"]).strip()
        desc=str(meta.get("youtube_description","")).strip()
        if not desc: raise RuntimeError("Missing YouTube description: "+path.name)
        key=day+"/"+path.name
        if key in manifest["uploads"]:
            update_tracker_status(day,path.name,manifest["uploads"][key]["video_id"])
            print("Already uploaded; skipping "+path.name)
            continue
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
        update_tracker_status(day,path.name,video_id)
        uploaded+=1
        print(f"UPLOADED PRIVATE {path.name}: https://www.youtube.com/watch?v={video_id}")
    print(f"Complete: {uploaded} new uploads; {6-uploaded} already recorded.")
    print("All videos remain PRIVATE; no publish time was assigned.")

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("UPLOAD ERROR: "+str(exc)[:600]); sys.exit(1)
