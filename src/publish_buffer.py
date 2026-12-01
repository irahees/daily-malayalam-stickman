from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ENDPOINT = "https://api.buffer.com"
ACTIVE_STATUSES = {"draft", "needs_approval", "scheduled", "sending", "sent"}


def graphql(api_key: str, query: str, variables: dict | None = None) -> dict:
    payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    request = urllib.request.Request(
        ENDPOINT,
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Buffer API HTTP {error.code}: {details[:1000]}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise RuntimeError(f"Buffer connection failed: {error}") from error
    if result.get("errors"):
        raise RuntimeError("Buffer GraphQL error: " + "; ".join(
            str(item.get("message", "unknown")) for item in result["errors"]
        ))
    if "data" not in result:
        raise RuntimeError("Buffer returned no GraphQL data.")
    return result["data"]


def main() -> None:
    api_key = os.getenv("BUFFER_API_KEY", "").strip()
    video_url = os.getenv("BUFFER_VIDEO_URL", "").strip()
    expected_channel = os.getenv("BUFFER_YOUTUBE_CHANNEL_NAME", "Simuli Malayalam").strip()
    if not api_key:
        raise RuntimeError("BUFFER_API_KEY is missing in GitHub Actions secrets.")
    if not video_url.startswith("https://"):
        raise RuntimeError("BUFFER_VIDEO_URL must be a stable public HTTPS video URL.")

    artifact_dir = Path(os.getenv("VIDEO_ARTIFACT_DIR", "video-artifact"))
    video_files = list(artifact_dir.rglob("*.mp4"))
    story_files = list(artifact_dir.rglob("story.json"))
    if len(video_files) != 1:
        raise RuntimeError(f"Expected exactly one MP4 in the downloaded artifact; found {len(video_files)}.")
    if len(story_files) != 1:
        raise RuntimeError(f"Expected exactly one story.json; found {len(story_files)}.")
    story = json.loads(story_files[0].read_text(encoding="utf-8"))
    title = str(story.get("title") or "Simuli Malayalam Short").strip()[:100]
    scenes = [str(line).strip() for line in story.get("scenes") or [] if str(line).strip()]
    if not scenes:
        raise RuntimeError("Story has no narration scenes.")
    description = title + "\n\n" + "\n".join(scenes)
    description += "\n\n#Malayalam #Kerala #Knowledge #YouTubeShorts"

    organizations = graphql(api_key, """
      query GetOrganizations { account { organizations { id name } } }
    """).get("account", {}).get("organizations") or []
    if not organizations:
        raise RuntimeError("No Buffer organization is connected.")

    matches = []
    for organization in organizations:
        data = graphql(api_key, """
          query GetChannels($organizationId: OrganizationId!) {
            channels(input: { organizationId: $organizationId }) {
              id name displayName service isDisconnected isLocked isQueuePaused
            }
          }
        """, {"organizationId": organization["id"]})
        for channel in data.get("channels") or []:
            name = str(channel.get("displayName") or channel.get("name") or "").strip()
            if name.casefold() == expected_channel.casefold() and str(channel.get("service", "")).lower() == "youtube":
                matches.append(channel)

    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one YouTube Buffer channel named {expected_channel!r}; found {len(matches)}."
        )
    channel = matches[0]
    if channel.get("isDisconnected") or channel.get("isLocked") or channel.get("isQueuePaused"):
        raise RuntimeError(f"YouTube Buffer channel {expected_channel!r} is not publish-ready.")

    existing = graphql(api_key, """
      query ExistingPosts($first: Int!, $input: PostsInput!) {
        posts(first: $first, input: $input) {
          edges { node { id status assets { source } } }
        }
      }
    """, {"first": 100, "input": {
        "organizationId": next(o["id"] for o in organizations if any(
            c.get("id") == channel["id"] for c in graphql(api_key, """
              query GetChannels($organizationId: OrganizationId!) {
                channels(input: { organizationId: $organizationId }) { id }
              }
            """, {"organizationId": o["id"]}).get("channels", [])
        )),
        "filter": {"channelIds": [channel["id"]]},
    }})
    for edge in (existing.get("posts") or {}).get("edges") or []:
        post = edge.get("node") or {}
        if str(post.get("status", "")).lower() in ACTIVE_STATUSES:
            if any(asset.get("source") == video_url for asset in post.get("assets") or []):
                print(f"Already present in Buffer; skipping duplicate. post_id={post.get('id')}")
                return

    mutation = """
      mutation CreateVideoPost($input: CreatePostInput!) {
        createPost(input: $input) {
          ... on PostActionSuccess { post { id status dueAt channelId } }
          ... on MutationError { message }
        }
      }
    """
    data = graphql(api_key, mutation, {"input": {
        "text": description,
        "channelId": channel["id"],
        "schedulingType": "automatic",
        "mode": "shareNow",
        "assets": [{"video": {"url": video_url, "metadata": {"title": title, "thumbnailOffset": 1200}}}],
        "metadata": {"youtube": {
            "title": title,
            "categoryId": "27",
            "privacy": "public",
            "notifySubscribers": True,
            "madeForKids": False,
            "isAiGenerated": True,
        }},
        "aiAssisted": True,
    }})
    action = data.get("createPost") or {}
    if action.get("message"):
        raise RuntimeError(f"Buffer rejected the YouTube post: {action['message']}")
    post = action.get("post") or {}
    if not post.get("id"):
        raise RuntimeError("Buffer did not confirm a YouTube post ID.")
    print(json.dumps({
        "channel": expected_channel,
        "post_id": post["id"],
        "status": post.get("status"),
        "due_at": post.get("dueAt"),
        "service": "youtube",
    }, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"::error::{error}")
        sys.exit(1)
