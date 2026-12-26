import os, sys, json, re, glob, shutil, random, subprocess, wave, urllib.request, urllib.parse
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance
import kokoro_voice as kv
import yt_schedule, buffer_uploader

FPS, SR = 12, 24000
SCENES = ("courtyard", "classroom", "room", "shop")
OTHERS = {"Chaiwala": ("hm_psi", 1.0), "Mummy": ("hf_alpha", 1.0), "Dadi": ("hf_alpha", 0.92), "Teacher": ("hm_omega", 1.0)}

def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default

def gemini_joke(used):
    names = ("GEMINI_API_KEY", "GEMINI_API_KEY_1", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")
    keys = list(dict.fromkeys(k for k in (os.environ.get(n, "").strip() for n in names) if k))
    if not keys: return None
    models = list(dict.fromkeys(m for m in (os.environ.get("GEMINI_MODEL"), "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite") if m))
    prompt = ("Write ONE original, clean, family-friendly Hinglish comedy sketch for a 25-35 second YouTube Short. "
      "Two characters: Pappu (a naughty kid) and ONE of Mummy, Dadi, Teacher, Chaiwala. Pick the scene that fits the story: courtyard, classroom, room or shop (tea stall). 6 to 9 short lines, strong punchline at the end. "
      "No religion, politics, caste, body shaming, violence or real people. Do not repeat these titles: " + ", ".join(used[-60:]) +
      '. Reply with JSON only: {"title":"short Hinglish title","other":"Mummy|Dadi|Teacher|Chaiwala","scene":"courtyard|classroom|room|shop",'
      '"lines":[{"who":"P or O","sub":"Hinglish in Roman script","hindi":"same line in Devanagari"}]}')
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 1.1}}
    # ek model sari keys par, phir agla model
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for n, key in enumerate(keys, 1):
            try:
                req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": key})
                data = json.load(urllib.request.urlopen(req, timeout=60))
                j = json.loads(data["candidates"][0]["content"]["parts"][0]["text"])
                ok = (j["other"] in OTHERS and j["scene"] in SCENES and j["title"] and j["title"] not in used and 4 <= len(j["lines"]) <= 10
                      and all(l["who"] in ("P", "O") and 0 < len(l["sub"]) <= 90 and l["hindi"] for l in j["lines"]))
                if ok: return j
                print(f"Gemini reply not usable ({model}, key {n})")
            except Exception as e:
                print(f"Gemini error ({model}, key {n}):", type(e).__name__, getattr(e, "code", ""))
    return None

def backup_joke(used):
    for j in load("jokes.json", []):
        if j["title"] not in used:
            other = {"Teacher": "Teacher", "Dadi": "Dadi", "Chaiwala": "Chaiwala"}.get(j["other"])
            if other:
                return {"title": j["title"], "other": other, "scene": {"Teacher": "classroom", "Dadi": "room", "Chaiwala": "shop"}[other], "lines": [{"who": w, "sub": s, "hindi": h} for w, s, h in j["lines"]]}
    return None

def voices(joke):
    audio, frames, step = [], [], SR // FPS
    for line in joke["lines"]:
        kv.VOICE, pitch = ("hf_beta", 1.22) if line["who"] == "P" else OTHERS[joke["other"]]
        kv.synthesize(line["hindi"], "t.wav", 1.1)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "t.wav", "-af",
            f"asetrate=24000*{pitch},atempo={1/pitch:.4f},aresample={SR}", "-ac", "1", "u.wav"], check=True)
        w = wave.open("u.wav"); a = np.frombuffer(w.readframes(w.getnframes()), np.int16)
        a = np.pad(a, (0, (-len(a)) % step + step)); audio.append(a)
        r = [np.sqrt(np.mean(a[k:k+step].astype(float) ** 2)) for k in range(0, len(a), step)]
        top = max(r) or 1
        frames += [[line["who"], line["sub"], float(v / top)] for v in r]
    w = wave.open("voice.wav", "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(np.concatenate(audio).tobytes()); w.close()
    json.dump({"other": joke["other"], "scene": joke["scene"], "frames": frames}, open("meta.json", "w"))
    return frames

def render(joke):
    frames = voices(joke)
    shutil.rmtree("fr", ignore_errors=True)
    env = {k: v for k, v in os.environ.items() if k not in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH")}
    subprocess.run(["blender", "-b", "--factory-startup", "-noaudio", "--python-exit-code", "1", "--python", "scene.py"],
                   check=True, env=env, stdout=subprocess.DEVNULL)
    F = lambda s: ImageFont.truetype("Poppins-Bold.ttf", s)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "720x1280", "-r", str(FPS),
        "-i", "-", "-i", "voice.wav", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", "video.mp4"],
        stdin=subprocess.PIPE)
    for i in range(len(glob.glob("fr/*.png"))):
        sub = frames[i][1]
        im = Image.open(f"fr/{i:04d}.png").convert("RGB").resize((720, 1280), Image.LANCZOS)
        im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.35)).enhance(1.12); d = ImageDraw.Draw(im)
        title = joke["title"][:30]; half = d.textlength(title, font=F(40)) / 2 + 24
        d.rounded_rectangle([360 - half, 150, 360 + half, 226], 12, fill="#c2105a")
        d.text((360, 188), title, font=F(40), fill="white", anchor="mm")
        lines = [""]
        for word in sub.split():
            c = (lines[-1] + " " + word).strip()
            if d.textlength(c, font=F(42)) > 640 and lines[-1]: lines.append(word)
            else: lines[-1] = c
        for n, text in enumerate(lines):
            d.text((360, 1020 + 58 * n), text, font=F(42), fill="#ffe14d", anchor="mm", stroke_width=5, stroke_fill="black")
        p.stdin.write(im.tobytes())
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")

def upload(path,title,slot=None):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    info=json.loads(os.environ["YOUTUBE_TOKEN"])
    cs=json.loads(os.environ.get("YT_CLIENT_SECRETS") or "{}")
    for k,v in (cs.get("installed") or cs.get("web") or cs).items():
        if k in ("client_id","client_secret") and not info.get(k): info[k]=v
    creds=Credentials.from_authorized_user_info(info)
    yt=build("youtube","v3",credentials=creds)
    body={"snippet":{"title":f"{title} 😂 #Shorts","description":"Pappu ke mazedaar cartoon jokes. #funny #jokes #cartoon","categoryId":"23"},
          "status":{"privacyStatus":os.environ.get("YOUTUBE_PRIVACY") or "private","selfDeclaredMadeForKids":False}}
    if slot:  # schedule: tay time par apne aap public
        body["status"].update(privacyStatus="private", publishAt=yt_schedule.rfc3339(slot))
    r=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(path)).execute()
    return "https://youtu.be/"+r["id"]

def notify(text):
    t,c=os.environ.get("TELEGRAM_BOT_TOKEN"),os.environ.get("TELEGRAM_CHAT_ID")
    if t and c:
        try: urllib.request.urlopen(f"https://api.telegram.org/bot{t}/sendMessage",urllib.parse.urlencode({"chat_id":c,"text":text}).encode(),timeout=20)
        except Exception as e: print("Telegram error:",type(e).__name__)

if __name__ == "__main__":
    used = load("used.json", [])
    joke = gemini_joke(used) or backup_joke(used)
    if not joke:
        notify("Joke nahi mila: Gemini key check karein."); raise SystemExit("No joke")
    print("Joke:", joke["title"])
    render(joke)
    if "--dry-run" in sys.argv: raise SystemExit(0)
    slot = yt_schedule.next_slot("joke")
    url = upload("video.mp4", joke["title"], slot)
    if slot: yt_schedule.mark_used("joke", slot)
    used.append(joke["title"]); json.dump(used, open("used.json", "w"), ensure_ascii=False)
    when = yt_schedule.label(slot) if slot else "turant"
    buffer_uploader.queue_reel("video.mp4", f"{joke['title']} 😂 #funny #jokes #cartoon", yt_schedule.rfc3339(slot) if slot else "")
    notify(f"Nayi video upload hui ({when}): {url}"); print(url, when)
