# 3D Joke Shorts Bot (Gemini)

1. GitHub par nayi repo banayein aur is folder ki saari files upload karein (`.github` folder bhi).
2. Google Cloud mein YouTube Data API v3 on karein. OAuth consent screen "In production" rakhein (Testing mein login 7 din mein expire hota hai). Desktop OAuth client ki file `client_secrets.json` naam se save karein.
3. PC par: `pip install google-auth-oauthlib`, phir `python get_token.py`. Joke wale channel se login karein.
4. Repo > Settings > Secrets and variables > Actions: secret `YOUTUBE_TOKEN` = token.json ka poora text. `GEMINI_API_KEY` (Google AI Studio se) bhi secret mein daalein. Telegram ke secrets optional hain.
5. Actions tab > joke-bot > Run workflow. Pehli video private upload hogi. Theek lage to Variables mein `YOUTUBE_PRIVACY` = `public` karein.

token.json aur client_secrets.json ko repo mein kabhi upload na karein.

## इस repo के बारे में

- 2026-12-26: Podcast bot हटाकर Joke 3D Bot जोड़ा (पुराना code git history में है)।
- Secrets: `GEMINI_API_KEY` न हो तो `GEMINI_API_KEY_1`, `YOUTUBE_TOKEN` न हो तो `YT_TOKEN` + `YT_CLIENT_SECRETS`।
- हाथ से चलाना: Actions → joke-3d-bot → Run workflow (या `.github/run-joke` बदलकर push करें)।

## Schedule और Buffer

- रोज़ दोपहर 2 और रात 9 बजे (IST) वीडियो public होती है (YouTube पर तब तक private दिखती है)।
- Buffer: secret `BUFFER_API_KEY` डालने पर वही वीडियो उसी समय Instagram/Facebook पर भी जाती है।
