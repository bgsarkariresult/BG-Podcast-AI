"""PC par ek baar chalayein (client_secrets.json isi folder me rakhein).
Bani hui token.json ka poora text GitHub secret YOUTUBE_TOKEN me daalein.

    pip install google-auth-oauthlib
    python get_token.py
"""
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.force-ssl",  # comment करना
    "https://www.googleapis.com/auth/youtube.upload",  # upload
    "https://www.googleapis.com/auth/youtube",         # stock video ko public karna
]

flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
creds = flow.run_local_server(port=0)
with open("token.json", "w") as f:
    f.write(creds.to_json())
print("token.json ban gaya.")
