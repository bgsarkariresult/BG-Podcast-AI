"""
Title Doctor
============
24 घंटे बाद जिस public वीडियो पर 50 से कम views हों, उसका title एक बार बदलता है,
और बदलने के 48 घंटे बाद views जाँचता है (200+ = सफल)।

TITLE_DOCTOR_MODE:
  dry  (default) -> सिर्फ़ Telegram पर सुझाव, YouTube पर कुछ नहीं बदलता
  auto           -> title सच में बदलता है

रिकॉर्ड title_state.json में रहता है।
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone
from functools import partial
from pathlib import Path

import requests

STATE_FILE = Path("title_state.json")
MANAGE_SCOPES = {
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.force-ssl",
}

LOW_VIEWS = 50
GOOD_VIEWS = 200
MIN_AGE = timedelta(hours=24)
MAX_AGE = timedelta(hours=72)  # इससे पुराने वीडियो को नहीं छेड़ते
FOLLOW_UP = timedelta(hours=48)
MAX_PER_RUN = 5


def send_telegram(text):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    print(text)
    if not token or not chat:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": text}, timeout=20)
    except Exception as e:  # noqa: BLE001
        print("Telegram नहीं गया:", type(e).__name__)


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def env_json(*names):
    """पहला भरा secret; JSON हो तो dict, वरना text।"""
    for name in names:
        raw = os.getenv(name, "").strip()
        if raw:
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    return data.get("installed") or data.get("web") or data, ""
            except json.JSONDecodeError:
                pass
            return {}, raw
    return {}, ""


def credential_info():
    """इस रिपो के upload वाले secrets से ही।"""
    token, raw = env_json("YT_TOKEN")
    client, _ = env_json("YT_CLIENT", "YT_CLIENT_SECRETS")
    return {
        "refresh_token": token.get("refresh_token") or os.getenv("YT_REFRESH_TOKEN", "").strip() or raw,
        "client_id": token.get("client_id") or client.get("client_id") or os.getenv("YT_CLIENT_ID", "").strip(),
        "client_secret": (token.get("client_secret") or client.get("client_secret")
                          or os.getenv("YT_CLIENT_SECRET", "").strip()),
        "token_uri": token.get("token_uri") or "https://oauth2.googleapis.com/token",
    }


def youtube_client():
    """YouTube client, या None अगर token में title बदलने की अनुमति न हो।"""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(None, **credential_info())
    creds.refresh(Request())
    info = requests.get("https://oauth2.googleapis.com/tokeninfo",
                        params={"access_token": creds.token}, timeout=15).json()
    if not MANAGE_SCOPES & set(info.get("scope", "").split()):
        return None
    return build("youtube", "v3", credentials=creds)


def recent_videos(youtube):
    """चैनल के आख़िरी 50 uploads (Shorts और long दोनों)।"""
    channel = youtube.channels().list(part="contentDetails", mine=True).execute()
    playlist = channel["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    page = youtube.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50).execute()
    ids = [i["contentDetails"]["videoId"] for i in page.get("items", [])]
    return fetch(youtube, ids)


def fetch(youtube, ids):
    videos = []
    for start in range(0, len(ids), 50):
        res = youtube.videos().list(part="snippet,status,statistics",
                                    id=",".join(ids[start:start + 50])).execute()
        videos += res.get("items", [])
    return videos


def views_of(video):
    """views छिपे या न मिले हों तो None (तब कोई फ़ैसला नहीं)।"""
    count = video.get("statistics", {}).get("viewCount")
    return None if count is None else int(count)


def needs_new_title(video, state, now, mode):
    record = state.get(video["id"])
    # dry में एक बार सुझाया हुआ दोबारा न भेजें; auto में उस पर अमल हो सकता है
    if record and not (mode == "auto" and record["status"] == "suggested"):
        return False
    if video["status"].get("privacyStatus") != "public":
        return False
    if video["snippet"].get("liveBroadcastContent", "none") != "none":
        return False
    views = views_of(video)
    age = now - parse_time(video["snippet"]["publishedAt"])
    return views is not None and views < LOW_VIEWS and MIN_AGE <= age < MAX_AGE


def clean_title(raw, old):
    lines = (raw or "").strip().splitlines()
    title = re.sub(r"[<>]", "", lines[0] if lines else "").strip().strip("\"'*` ").strip()
    if not title:
        return None
    if "#shorts" in old.lower() and "#shorts" not in title.lower():
        title = f"{title[:92].rstrip()} #Shorts"
    if len(title) > 100 or title.casefold() == old.casefold():
        return None
    return title


def numbers(text):
    """text में आए अंक; 1,000 और 1000 एक माने जाते हैं।"""
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    # 10k को 10000 मानें, वरना "10th pass" वाले 10 से गलत स्टाइपेंड पास हो जाता है
    text = re.sub(r"(\d+)[kK](?![a-zA-Z])", r"\g<1>000", text)
    return set(re.findall(r"\d+", text))


def hide_keys(text):
    for name, value in os.environ.items():
        if "API_KEY" in name and value.strip():
            text = text.replace(value.strip(), "***")
    return text


def gemini_models():
    return [m.strip() for m in (os.getenv("GEMINI_MODELS") or "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash").split(",") if m.strip()]


def ask_gemini(model, key, prompt):
    from google import genai

    # client को variable में रखना ज़रूरी: वरना request से पहले ही बंद हो जाता है
    client = genai.Client(api_key=key)
    return client.models.generate_content(model=model, contents=prompt).text


def ask_groq(key, model, prompt):
    res = requests.post("https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {key}"},
                        json={"model": model, "messages": [{"role": "user", "content": prompt}]},
                        timeout=60)
    res.raise_for_status()
    return res.json()["choices"][0]["message"]["content"]


def ai_sources():
    """पहले Gemini की तीनों keys, फिर Groq backup।"""
    for model in gemini_models():
        for name in ("GEMINI_API_KEY", "GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
            key = os.getenv(name, "").strip()
            if key:
                yield f"{name} {model}", partial(ask_gemini, model, key)
    key = os.getenv("GROQ_API_KEY", "").strip()
    if key:
        for model in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b"):
            yield f"Groq {model}", partial(ask_groq, key, model)


def parts(text):
    """"भाग 2" / "Part 2" जैसे क्रम नए title में भी रहने चाहिए।"""
    return set(re.findall(r"(?:भाग|part)\s*\d+", text.lower()))


def new_title(snippet):
    """AI से नया title; न बने तो None (तब कुछ नहीं बदलता)।"""
    old = snippet["title"]
    prompt = (
        "तुम पॉडकास्ट summary वाले हिंदी चैनल के YouTube title लेखक हो। नीचे वाले वीडियो पर views कम हैं। "
        "एक बेहतर, साफ़ और खोजने लायक title लिखो।\n"
        "नियम: सिर्फ़ वही तथ्य जो पुराने title या description में हैं; भ्रामक या बढ़ा-चढ़ाकर कुछ नहीं; description में न हो तो कोई list, cutoff, link, tips या PDF देने का वादा मत करो; "
        "कोई भी अंक अपनी तरफ़ से न जोड़ो; भाषा और लिपि पुराने title जैसी; 90 अक्षर से छोटा; जवाब में सिर्फ़ title।\n\n"
        f"पुराना title: {old}\n\nDescription:\n{snippet.get('description', '')[:1500]}"
    )
    for name, ask in ai_sources():
        try:
            title = clean_title(ask(prompt), old)
            if (title and numbers(title) <= numbers(old + " " + snippet.get("description", ""))
                    and parts(old) <= parts(title)):
                return title
        except Exception as e:  # noqa: BLE001
            print(f"{name} नाकाम:", type(e).__name__, hide_keys(str(e))[:200])
    return None


def change_title(youtube, video, title):
    # update में जो field न भेजें वह मिट सकती है, इसलिए पुरानी सब साथ भेजते हैं
    old = video["snippet"]
    snippet = {k: old[k] for k in ("description", "tags", "categoryId", "defaultLanguage",
                                   "defaultAudioLanguage") if k in old}
    snippet["title"] = title
    youtube.videos().update(part="snippet", body={"id": video["id"], "snippet": snippet}).execute()


def follow_up(youtube, state, now):
    due = [vid for vid, r in state.items()
           if r["status"] == "changed" and now - parse_time(r["changed_at"]) >= FOLLOW_UP]
    if not due:
        return
    found = {v["id"]: v for v in fetch(youtube, due)}
    for vid in due:
        record = state[vid]
        views = views_of(found[vid]) if vid in found else None
        record.update(status="checked", checked_at=now.isoformat(), views_after=views)
        save_state(state)
        if views is None:
            continue
        verdict = "✅ सफल" if views >= GOOD_VIEWS else "➖ 200 से कम"
        send_telegram(f"📊 48 घंटे बाद: {verdict}\n{record['new_title']}\n"
                      f"views: {record['views_before']} → {views}\nhttps://youtu.be/{vid}")


def run(youtube, now, mode, make_title=new_title):
    state = load_state()
    follow_up(youtube, state, now)
    low = [v for v in recent_videos(youtube) if needs_new_title(v, state, now, mode)]
    for video in low[:MAX_PER_RUN]:
        vid, old = video["id"], video["snippet"]["title"]
        record = state.get(vid)
        title = (record or {}).get("new_title") or make_title(video["snippet"])
        if not title:
            continue
        views = views_of(video)
        entry = {"old_title": old, "new_title": title, "views_before": views}
        if mode == "auto":
            change_title(youtube, video, title)
            entry.update(status="changed", changed_at=now.isoformat())
            head = "✏️ Title बदल दिया"
        else:
            entry.update(status="suggested", suggested_at=now.isoformat())
            head = "💡 सुझाव (dry run, कुछ बदला नहीं)"
        state[vid] = entry
        save_state(state)
        send_telegram(f"{head}\nviews: {views}\nपुराना: {old}\nनया: {title}\nhttps://youtu.be/{vid}")
    print(f"कम views वाले वीडियो: {len(low)}")


def main():
    mode = "auto" if os.getenv("TITLE_DOCTOR_MODE", "").strip().lower() == "auto" else "dry"
    youtube = youtube_client()
    if youtube is None:
        send_telegram("❌ Title Doctor: YT_TOKEN में title बदलने की अनुमति (youtube scope) नहीं है।\n"
                      "PC पर get_token.py चलाकर नया token बनाएँ और GitHub secret YT_TOKEN में डालें।")
        raise SystemExit(1)
    run(youtube, datetime.now(timezone.utc), mode)


if __name__ == "__main__":
    main()
