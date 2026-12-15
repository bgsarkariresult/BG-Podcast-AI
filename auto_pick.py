#!/usr/bin/env python3
"""
Auto Pick: pichle 7 din ka sabse zyada dekha gaya podcast chunta hai.

- YT_API_KEY secret ho to YouTube Data API, warna (ya API fail ho to) yt-dlp search.
- 7 din ka stock (14 parts) bharne tak roz ek podcast (5 parts) banata hai (FORCE_PICK=true se anadekha).
- Chuna hua link GITHUB_ENV me VIDEO_URL ke roop me jata hai, aur auto_state.json me likha jata hai,
  taaki fail hone par bhi wahi video baar-baar na bane.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

import yt_schedule
from podcast_bot import load_done, ytdlp

STATE_FILE = Path("auto_state.json")
QUERIES = ["hindi podcast", "podcast hindi full episode", "indian podcast"]
MIN_SEC, MAX_SEC = 40 * 60, 4 * 3600  # 5 part ke liye kam se kam 40 minute
MIN_VIEWS = 50_000
# YouTube search filter: is hafte, video, 20 minute se lamba, views ke hisaab se
SEARCH_FILTER = "CAMSBggDEAEYAg%3D%3D"
API = "https://www.googleapis.com/youtube/v3/"
STOCK_PARTS = 14      # roz 2 part public hote hain, to 7 din
MAX_TRIES_PER_DAY = 2  # fail hone par din me ek aur koshish
IST = yt_schedule.IST


def queued_parts(now=None):
    """Kitne schedule kiye parts abhi public hone baaki hain."""
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime(yt_schedule.STAMP)
    return sum(1 for f in yt_schedule.SLOT_DIR.glob("podcast_*") if f.name.split("_", 1)[1] > stamp)


def day_of(iso):
    return datetime.fromisoformat(iso).astimezone(IST).date()


def skip_reason(waiting, done, tried, now=None):
    """Aaj naya podcast na banane ki wajah, ya khali string."""
    today = (now or datetime.now(IST)).astimezone(IST).date()
    if waiting >= STOCK_PARTS:
        return f"Stock poora hai ({waiting} parts baaki)."
    if any(v.get("date") and day_of(v["date"]) == today for v in done.values()):
        return "Aaj ka podcast ban chuka hai."
    if sum(day_of(t) == today for t in tried.values()) >= MAX_TRIES_PER_DAY:
        return "Aaj ki dono koshish ho chuki hain."
    return ""


def seconds(iso):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return sum(int(v or 0) * s for v, s in zip(m.groups(), (3600, 60, 1))) if m else 0


def search_api(key):
    after = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = []
    for q in QUERIES:
        r = requests.get(API + "search", timeout=30, params={
            "key": key, "part": "id", "q": q, "type": "video", "order": "viewCount",
            "publishedAfter": after, "regionCode": "IN", "videoDuration": "long", "maxResults": 50})
        r.raise_for_status()
        ids += [i["id"]["videoId"] for i in r.json().get("items", [])]
    found = []
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 50):
        r = requests.get(API + "videos", timeout=30, params={
            "key": key, "part": "snippet,contentDetails,statistics", "id": ",".join(ids[i:i + 50])})
        r.raise_for_status()
        for v in r.json().get("items", []):
            found.append({"id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                          "duration": seconds(v["contentDetails"].get("duration")),
                          "views": int(v.get("statistics", {}).get("viewCount", 0)),
                          "live": v["snippet"].get("liveBroadcastContent", "none") != "none"})
    return found


def search_ytdlp():
    found = []
    for q in QUERIES:
        url = f"https://www.youtube.com/results?search_query={q.replace(' ', '+')}&sp={SEARCH_FILTER}"
        try:
            out = ytdlp(["--flat-playlist", "--yes-playlist", "--dump-single-json", "--playlist-end", "40", url])
            for e in json.loads(out).get("entries") or []:
                found.append({"id": e.get("id"), "title": e.get("title") or "",
                              "channel": e.get("channel") or e.get("uploader") or "",
                              "duration": int(e.get("duration") or 0), "views": int(e.get("view_count") or 0),
                              "live": e.get("live_status") in ("is_live", "is_upcoming")})
        except Exception as e:
            print(f"⚠️ search '{q}' fail: {str(e)[:300]}")
    return found


def rank(found, skip_ids):
    """Sirf podcast, sahi lambai, pehle na bane hue; zyada views pehle."""
    best = {}
    for v in found:
        text = f"{v['title']} {v['channel']}".lower()
        if (v["id"] and v["id"] not in skip_ids and not v["live"]
                and ("podcast" in text or "पॉडकास्ट" in text)
                and MIN_SEC <= v["duration"] <= MAX_SEC and v["views"] >= MIN_VIEWS):
            best[v["id"]] = v
    return sorted(best.values(), key=lambda v: v["views"], reverse=True)


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"tried": {}}


def main():
    dry = os.getenv("DRY_RUN", "false").lower() == "true"
    reason = skip_reason(queued_parts(), load_done(), load_state()["tried"])
    if reason and not dry and os.getenv("FORCE_PICK", "false").lower() != "true":
        print(reason)
        return 0

    found, key = [], os.getenv("YT_API_KEY", "").strip()
    if key:
        try:
            found = search_api(key)
        except Exception as e:  # key error me link/key log me na aaye
            print(f"⚠️ YouTube API search fail: {type(e).__name__}")
    found = found or search_ytdlp()

    state = load_state()
    ranked = rank(found, set(load_done()) | set(state["tried"]))
    print(f"{len(found)} video mile, {len(ranked)} chunne layak")
    for v in ranked[:5]:
        print(f"  {v['views']:>10,} views | {v['duration'] // 60} min | {v['channel']} | {v['title']}")
    if not ranked:
        print("❌ Koi naya podcast nahi mila")
        return 1
    if dry:
        return 0

    pick = ranked[0]
    state["tried"][pick["id"]] = datetime.now(timezone.utc).isoformat()
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as fh:
        fh.write(f"VIDEO_URL=https://www.youtube.com/watch?v={pick['id']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
