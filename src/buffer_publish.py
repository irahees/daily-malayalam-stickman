"""Publish the two language-specific 2D Shorts through Buffer only."""
from __future__ import annotations
import json, os, urllib.error, urllib.request
from pathlib import Path
from urllib.parse import urlparse

API = "https://api.buffer.com"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
ACTIVE = {"draft", "needs_approval", "scheduled", "sending", "sent"}

def gql(token: str, query: str, variables: dict | None = None) -> dict:
    req = urllib.request.Request(API, data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Content-Type":"application/json","Authorization":f"Bearer {token}"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            payload=json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Buffer HTTP {exc.code}: {exc.read().decode(errors='replace')[:900]}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"Buffer connection failed: {exc}") from exc
    if payload.get("errors"):
        raise RuntimeError("Buffer GraphQL error: "+"; ".join(str(e.get("message","unknown")) for e in payload["errors"]))
    if "data" not in payload: raise RuntimeError("Buffer returned no GraphQL data.")
    return payload["data"]

def verify_url(url: str) -> None:
    p=urlparse(url)
    if p.scheme!="https" or not p.netloc or not p.path.lower().endswith(".mp4"):
        raise RuntimeError("Video must be a direct public HTTPS MP4 URL.")
    req=urllib.request.Request(url,method="HEAD",headers={"User-Agent":"SimuliPublisher/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=45) as response:
            if response.status!=200: raise RuntimeError(f"Media host returned HTTP {response.status}.")
            length=response.headers.get("Content-Length")
            if length and int(length)<100000: raise RuntimeError("Hosted MP4 is unexpectedly small.")
    except (urllib.error.URLError,TimeoutError) as exc: raise RuntimeError(f"Hosted MP4 is unreachable: {exc}") from exc

def channel(token: str, org: str, channel_id: str, expected: str) -> dict:
    data=gql(token,"""query Channels($input: ChannelsInput!){channels(input:$input){id name displayName service isDisconnected isLocked isQueuePaused}}""",
        {"input":{"organizationId":org}})
    found=[c for c in data.get("channels",[]) if c.get("id")==channel_id]
    if len(found)!=1: raise RuntimeError(f"Buffer channel {channel_id} was not found exactly once.")
    c=found[0]; name=c.get("displayName") or c.get("name")
    if name!=expected or str(c.get("service","")).lower()!="youtube": raise RuntimeError(f"Wrong Buffer channel: expected {expected}, got {name}.")
    if c.get("isDisconnected") or c.get("isLocked") or c.get("isQueuePaused"): raise RuntimeError(f"Buffer channel {expected} is not publish-ready.")
    return c

def existing_urls(token: str, org: str, channel_id: str) -> set[str]:
    data=gql(token,"""query Posts($first:Int!,$input:PostsInput!){posts(first:$first,input:$input){edges{node{id status assets{source}}}}}""",
        {"first":100,"input":{"organizationId":org,"filter":{"channelIds":[channel_id]}}})
    urls=set()
    for edge in (data.get("posts") or {}).get("edges") or []:
        post=edge.get("node") or {}
        if str(post.get("status","")).lower() in ACTIVE:
            urls.update(str(a.get("source")) for a in post.get("assets") or [] if str(a.get("source","")).startswith("https://"))
    return urls

def schedule(token: str, c: dict, url: str, meta: dict, due_at: str) -> dict:
    verify_url(url)
    title=str(meta.get("title","")).strip(); description=str(meta.get("description","")).strip()
    if not title or len(title)>100 or not description: raise RuntimeError("Missing/invalid YouTube title or description.")
    data=gql(token,"""mutation Create($input:CreatePostInput!){createPost(input:$input){... on PostActionSuccess{post{id status dueAt channelId}} ... on MutationError{message}}}""",
        {"input":{"channelId":c["id"],"text":description,"schedulingType":"automatic","mode":"customScheduled","dueAt":due_at,
          "assets":[{"video":{"url":url,"metadata":{"title":title,"thumbnailOffset":1200}}}],
          "metadata":{"youtube":{"type":"short","title":title,"categoryId":"27","privacy":"public","notifySubscribers":True,"madeForKids":False}}}})
    result=data.get("createPost") or {}
    if result.get("message"): raise RuntimeError(f"Buffer rejected {title}: {result['message']}")
    post=result.get("post") or {}
    if not post.get("id"): raise RuntimeError(f"Buffer did not confirm scheduling for {title}.")
    return post

def main() -> None:
    token=os.getenv("BUFFER_API_KEY","").strip(); org=os.getenv("BUFFER_ORGANIZATION_ID","").strip()
    base=os.getenv("BUFFER_VIDEO_BASE_URL","").rstrip("/")
    if not token or not org or not base.startswith("https://"): raise RuntimeError("Missing Buffer API/org secret or public release URL.")
    manifest=json.loads((OUT/"publish_manifest.json").read_text(encoding="utf-8"))
    channels={"ml":channel(token,org,os.environ["BUFFER_ML_CHANNEL_ID"],"Simuli Malayalam"),
              "en":channel(token,org,os.environ["BUFFER_EN_CHANNEL_ID"],"simuli_english")}
    results=[]
    for lang in ("ml","en"):
        item=manifest["channels"][lang]; meta=json.loads((OUT/item["metadata"]).read_text(encoding="utf-8"))
        url=f"{base}/{item['video']}"
        if url in existing_urls(token,org,channels[lang]["id"]):
            results.append({"language":lang,"status":"already_in_buffer","video_url":url}); continue
        post=schedule(token,channels[lang],url,meta,item["publish_at"])
        results.append({"language":lang,"channel":channels[lang].get("displayName") or channels[lang]["name"],
            "post_id":post["id"],"status":post.get("status"),"due_at":post.get("dueAt"),"video_url":url})
    result={"topic_id":manifest["topic_id"],"topic":manifest["topic"],"results":results}
    (OUT/"buffer_publish_results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__": main()
