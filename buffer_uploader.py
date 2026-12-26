#!/usr/bin/env python3
"""
Buffer Reel Uploader (Joke 3D Bot)
--------------------------------
Bot jo Shorts/reel YouTube par daalta hai, wahi reel Buffer par bhi jati hai.

Do hisse:
1. queue_reel(video_path, caption)  -> bot (run_shorts_pipeline) isse reel ko local reels/ folder me rakhta hai.
2. python buffer_uploader.py        -> workflow ka step: reel ko GitHub Release me daalta hai aur Buffer par post karta hai.

Buffer file upload nahi leta, sirf public URL leta hai. Video git me commit NAHI hota:
https://github.com/<owner>/<repo>/releases/download/reels/reel_X.mp4

7 din se purani reels Release se apne aap delete ho jati hain.
"""
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

import requests

API_URL = "https://api.buffer.com"
REELS_DIR = Path("reels")
STATE_FILE = Path("uploaded.json")

KEEP_DAYS = 7
RELEASE_TAG = "reels"
GITHUB_API = "https://api.github.com"
MAX_FILE_MB = 95  # Reel ke liye safe limit
MAX_CAPTION = 2000  # Instagram caption limit 2200

MUTATION = """
mutation CreatePost($input: CreatePostInput!) {
  createPost(input: $input) {
    ... on PostActionSuccess {
      post { id }
    }
    ... on MutationError {
      message
    }
  }
}
"""


def _cfg():
    return {
        "api_key": os.environ.get("BUFFER_API_KEY", "").strip(),
        "ig": os.environ.get("BUFFER_INSTAGRAM_CHANNEL_ID", "").strip(),
        "others": [c.strip() for c in os.environ.get("BUFFER_OTHER_CHANNEL_IDS", "").split(",") if c.strip()],
        "mode": os.environ.get("BUFFER_MODE", "").strip() or "addToQueue",
        "repo": os.environ.get("GITHUB_REPOSITORY", ""),
        "gh_token": os.environ.get("GITHUB_TOKEN", "").strip(),
    }


def send_telegram(message):
    print(f"📨 {message}")
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": message[:4000]}, timeout=15)
    except Exception as e:
        print(f"⚠️ Telegram error: {e}")


# ------------------------------------------------------------------
# Part 1: bot se call hota hai
# ------------------------------------------------------------------
def queue_reel(video_path, caption, due_at=""):
    """Reel ko reels/ me rakhta hai (workflow ka agla step Release me daal kar Buffer par post karega).
    BUFFER_API_KEY set na ho to kuch nahi karta."""
    if not os.environ.get("BUFFER_API_KEY", "").strip():
        send_telegram("⚠️ BUFFER_API_KEY secret nahi mila (ya workflow ke 'Run Job Bot' step me pass nahi hua), isliye reel Buffer ke liye queue nahi hui.")
        return None
    size_mb = os.path.getsize(video_path) / (1024 * 1024)
    if size_mb > MAX_FILE_MB:
        send_telegram(f"⚠️ Reel {size_mb:.0f}MB ki hai (limit {MAX_FILE_MB}MB), Buffer par nahi bheji ja sakti.")
        return None
    REELS_DIR.mkdir(exist_ok=True)
    name = f"reel_{int(time.time())}.mp4"
    shutil.copyfile(video_path, REELS_DIR / name)
    (REELS_DIR / name).with_suffix(".txt").write_text(caption[:MAX_CAPTION].strip(), encoding="utf-8")
    state = load_state()
    if due_at:
        state.setdefault("_due", {})[name] = due_at  # Buffer par bhi isi time par
        save_state(state)
    print(f"📥 Reel Buffer ke liye queue me: reels/{name}")
    send_telegram("📥 Reel Buffer ke liye queue me rakh di, ab workflow ke agle steps Buffer par bhejenge.")
    return name


# ------------------------------------------------------------------
# Part 2: workflow step
# ------------------------------------------------------------------
def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def _gh(token, method, url, **kwargs):
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    headers.update(kwargs.pop("headers", {}))
    kwargs.setdefault("timeout", 60)
    return requests.request(method, url, headers=headers, **kwargs)


def get_release(repo, token):
    """"reels" release lautata hai, na ho to bana deta hai."""
    base = f"{GITHUB_API}/repos/{repo}/releases"
    r = _gh(token, "GET", f"{base}/tags/{RELEASE_TAG}")
    if r.status_code == 404:
        r = _gh(token, "POST", base, json={
            "tag_name": RELEASE_TAG,
            "name": "Reels (auto)",
            "body": "Buffer ke liye reels. 7 din baad apne aap delete hoti hain.",
            "prerelease": True,
        })
        if r.status_code == 422:  # doosre run ne abhi bana di
            r = _gh(token, "GET", f"{base}/tags/{RELEASE_TAG}")
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Release nahi mila/bana: HTTP {r.status_code}: {r.text[:300]}")
    return r.json()


def list_assets(repo, token, release_id):
    """{file_name: asset} - saare pages."""
    assets = {}
    page = 1
    while True:
        r = _gh(token, "GET", f"{GITHUB_API}/repos/{repo}/releases/{release_id}/assets",
                params={"per_page": 100, "page": page})
        if r.status_code != 200:
            raise RuntimeError(f"Release assets list fail: HTTP {r.status_code}: {r.text[:300]}")
        batch = r.json()
        assets.update({a["name"]: a for a in batch})
        if len(batch) < 100:
            return assets
        page += 1


def delete_asset(repo, token, asset):
    r = _gh(token, "DELETE", f"{GITHUB_API}/repos/{repo}/releases/assets/{asset['id']}")
    return r.status_code in (204, 404)


def upload_asset(repo, token, release, path, content_type, tries=3):
    """File ko release me upload karta hai aur asset lautata hai."""
    upload_url = release["upload_url"].split("{")[0]
    error = ""
    for i in range(tries):
        try:
            # adhoora ya purana same naam wala asset ho to pehle hatao
            old = list_assets(repo, token, release["id"]).get(path.name)
            if old:
                if old.get("state") == "uploaded" and old.get("size") == path.stat().st_size:
                    return old
                delete_asset(repo, token, old)
            with path.open("rb") as fh:
                r = _gh(token, "POST", upload_url, params={"name": path.name}, data=fh,
                        headers={"Content-Type": content_type}, timeout=600)
            if r.status_code == 201:
                return r.json()
            error = f"HTTP {r.status_code}: {r.text[:300]}"
        except (requests.RequestException, RuntimeError) as e:
            error = str(e)
        print(f"  Upload retry {i + 1}/{tries}: {error}")
        time.sleep(10)
    raise RuntimeError(f"{path.name} upload fail: {error}")


def wait_until_public(url, tries=12, delay=10):
    for i in range(tries):
        try:
            r = requests.get(url, headers={"Range": "bytes=0-1"}, timeout=30, stream=True)
            r.close()
            if r.status_code in (200, 206):
                return True
            print(f"  URL abhi ready nahi (HTTP {r.status_code}), retry {i + 1}/{tries}")
        except requests.RequestException as e:
            print(f"  URL check error: {e}")
        time.sleep(delay)
    return False


def _gql(api_key, query):
    """Seedhi GraphQL query chalata hai; data dict lautata hai, warna exception."""
    resp = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"query": query},
        timeout=60,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    body = resp.json()
    if body.get("errors"):
        raise RuntimeError(json.dumps(body["errors"], ensure_ascii=False)[:400])
    return body.get("data") or {}


def discover_channels(api_key):
    """API key se hi sab channels nikalta hai: [(channel_id, service, naam), ...]"""
    data = _gql(api_key, "query { account { organizations { id name } } }")
    orgs = (data.get("account") or {}).get("organizations") or []
    found = []
    for org in orgs:
        q = ("query { channels(input: {organizationId: %s}) "
             "{ id name displayName service } }") % json.dumps(org["id"])
        for ch in (_gql(api_key, q).get("channels") or []):
            label = ch.get("displayName") or ch.get("name") or ch["id"]
            found.append((ch["id"], str(ch.get("service") or "").lower(), label))
    return found


def pick_channels(cfg):
    """Kaun-kaun se channels par post karni hai: [(id, service, naam)]. Sirf API key kaafi hai.
    service: "instagram" / "facebook" / "other". Instagram ke saath Facebook Page bhi apne aap judta hai."""
    chosen = []
    seen = set()
    if cfg["ig"]:  # purana secret ho to wahi use hoga
        chosen.append((cfg["ig"], "instagram", "Instagram"))
        seen.add(cfg["ig"])
    for cid, service, label in discover_channels(cfg["api_key"]):
        if cid in seen:
            continue
        if service == "instagram" and not cfg["ig"]:
            chosen.append((cid, "instagram", f"Instagram ({label})"))
            seen.add(cid)
        elif service == "facebook":
            chosen.append((cid, "facebook", f"Facebook ({label})"))
            seen.add(cid)
    for cid in cfg["others"]:
        if cid not in seen:
            chosen.append((cid, "other", "channel"))
            seen.add(cid)
    return chosen


def create_post(api_key, mode, channel_id, video_url, caption, service, due_at=""):
    video_asset = {"url": video_url}
    if service == "instagram":
        # Buffer Instagram API supports selecting the video's first frame as the Reel cover.
        video_asset["metadata"] = {"thumbnailOffset": 0}
    post_input = {
        "text": caption,
        "channelId": channel_id,
        "schedulingType": "automatic",
        "mode": mode,
        "assets": [{"video": video_asset}],
    }
    if due_at:
        # time beet gaya ho to turant post
        if due_at > time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 120)):
            post_input.update(mode="customScheduled", dueAt=due_at)
        else:
            post_input["mode"] = "shareNow"
    if service == "instagram":
        post_input["metadata"] = {"instagram": {"type": "reel", "shouldShareToFeed": True}}
    elif service == "facebook":
        post_input["metadata"] = {"facebook": {"type": "reel"}}
    try:
        resp = requests.post(
            API_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"query": MUTATION, "variables": {"input": post_input}},
            timeout=60,
        )
    except requests.RequestException as e:
        return False, f"network error: {e}"
    if resp.status_code != 200:
        return False, f"HTTP {resp.status_code}: {resp.text[:300]}"
    data = resp.json()
    if data.get("errors"):
        return False, json.dumps(data["errors"], ensure_ascii=False)[:400]
    result = (data.get("data") or {}).get("createPost") or {}
    if result.get("post"):
        return True, result["post"].get("id", "")
    return False, result.get("message", "unknown error")


def cleanup_old(repo, token, assets, state):
    """7 din se purani reels (naam me unix time hai) Release + state se hatao."""
    cutoff = time.time() - KEEP_DAYS * 86400
    for name, asset in list(assets.items()):
        m = re.match(r"reel_(\d+)\.(mp4|txt)$", name)
        if m and int(m.group(1)) < cutoff:
            if delete_asset(repo, token, asset):
                assets.pop(name)
                print(f"🧹 Purani file hata di: {name}")
    for name in list(state):
        m = re.match(r"reel_(\d+)\.mp4$", name)
        if m and int(m.group(1)) < cutoff and name not in assets:
            state.pop(name)


def main():
    cfg = _cfg()
    REELS_DIR.mkdir(exist_ok=True)
    state = load_state()
    original_state = json.dumps(state, sort_keys=True)

    repo, token = cfg["repo"], cfg["gh_token"]
    if not repo or not token:
        send_telegram("⚠️ GITHUB_TOKEN / GITHUB_REPOSITORY nahi mila, reel Buffer par nahi gayi.")
        return 0
    release = get_release(repo, token)
    assets = list_assets(repo, token, release["id"])

    # Is run ki nayi reels Release me daalo (jo state me pehle se hain unhe chhod do)
    for f in sorted(REELS_DIR.glob("reel_*.mp4")):
        if f.name in state and f.name in assets:
            continue
        try:
            caption_file = f.with_suffix(".txt")
            if caption_file.exists():
                assets[caption_file.name] = upload_asset(repo, token, release, caption_file, "text/plain")
            assets[f.name] = upload_asset(repo, token, release, f, "video/mp4")
            state.setdefault(f.name, [])
            save_state(state)
        except Exception as e:
            send_telegram(f"❌ Reel GitHub Release me upload nahi hui:\n{e}")

    # "ALL" = us reel ke saare channels par post ho chuki
    pending = [assets[n] for n in sorted(assets)
               if re.match(r"reel_\d+\.mp4$", n) and assets[n].get("state") == "uploaded"
               and "ALL" not in state.get(n, [])]

    channels = []
    if not pending:
        print("Buffer ke liye koi nayi reel nahi.")
    elif not cfg["api_key"]:
        send_telegram("⚠️ BUFFER_API_KEY secret set nahi hai, reel Buffer par nahi gayi.")
        pending = []
    else:
        try:
            channels = pick_channels(cfg)
        except Exception as e:
            send_telegram(f"❌ Buffer se channels nahi mil paye (API key sahi hai?):\n{e}")
            pending = []
        else:
            if not channels:
                send_telegram("⚠️ Buffer account me koi Instagram/Facebook channel nahi mila. Buffer me connect hai?")
                pending = []
            else:
                print("Channels: " + ", ".join(name for _i, _g, name in channels))

    for asset in pending:
        name_mp4 = asset["name"]
        caption = "New reel"
        caption_asset = assets.get(name_mp4[:-4] + ".txt")
        if caption_asset:
            r = requests.get(caption_asset["browser_download_url"], timeout=60)
            if r.status_code != 200:
                send_telegram(f"❌ Buffer: caption download nahi hua ({name_mp4}), agle run me dobara.")
                continue
            r.encoding = "utf-8"
            caption = r.text.strip()
        url = asset["browser_download_url"]
        print(f"Buffer upload: {name_mp4}")
        if not wait_until_public(url):
            send_telegram(f"❌ Buffer: reel ka public URL ready nahi hua:\n{url}")
            continue
        done = [c for c in state.get(name_mp4, []) if c != "ALL"]
        for channel_id, service, name in channels:
            if channel_id in done:
                continue
            ok, info = create_post(cfg["api_key"], cfg["mode"], channel_id, url, caption, service, state.get("_due", {}).get(name_mp4, ""))
            if ok:
                done.append(channel_id)
                send_telegram(f"✅ Reel Buffer par bhej di: {name}")
            else:
                send_telegram(f"❌ Buffer post fail ({name}):\n{info}")
        if all(cid in done for cid, _g, _n in channels):
            done.append("ALL")
        state[name_mp4] = done
        save_state(state)

    cleanup_old(repo, token, assets, state)
    if json.dumps(state, sort_keys=True) != original_state:
        save_state(state)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        send_telegram(f"❌ Buffer uploader crash: {e}")
        sys.exit(0)  # Buffer ki galti se poora job fail na ho
