"""YouTube API clients. OAuth for your own channel, an API key for public research.

Login note: while your Google Cloud app is in "Testing" mode, Google expires the saved login after
7 days. When that happens this code deletes token.json and opens the browser login again. To stop
the weekly login, set the app to "In production" (see README).
"""
from __future__ import annotations

import os

from .common import ROOT, load_env

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
CLIENT_SECRET = ROOT / "client_secret.json"
TOKEN = ROOT / "token.json"


def oauth_credentials():
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            print("Saved YouTube login expired (Testing-mode apps expire after 7 days). Logging in again...")
            TOKEN.unlink(missing_ok=True)
            creds = None
    if not creds or not creds.valid:
        if not CLIENT_SECRET.exists():
            raise SystemExit("client_secret.json not found. See README step 'YouTube API'.")
        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
        creds = flow.run_local_server(port=0)
    TOKEN.write_text(creds.to_json())
    return creds


def channel_client():
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=oauth_credentials(), cache_discovery=False)


def analytics_client():
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", credentials=oauth_credentials(), cache_discovery=False)


def public_client():
    from googleapiclient.discovery import build
    load_env()
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        raise SystemExit("YOUTUBE_API_KEY missing in .env. See README step 'YouTube API'.")
    return build("youtube", "v3", developerKey=key, cache_discovery=False)
