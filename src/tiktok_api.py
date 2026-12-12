"""TikTok Content Posting API (upload to inbox = draft). Secrets come only from environment variables."""
import os
import urllib.parse

import requests

API = "https://open.tiktokapis.com"
def _env(name):
    """Secrets pasted into GitHub often carry stray newlines/spaces; strip them."""
    return os.environ.get(name, "").strip()


REDIRECT = os.environ.get("TIKTOK_REDIRECT_URI", "https://fantastic-selkie-499ec0.netlify.app/")
SCOPES = "user.info.basic,video.upload"


def configured():
    return all(_env(k) for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))


def authorize_url(state="yaqaem"):
    q = {"client_key": _env("TIKTOK_CLIENT_KEY"), "scope": SCOPES, "response_type": "code",
         "redirect_uri": REDIRECT, "state": state}
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode(q)


def _token(data):
    data = dict(data, client_key=_env("TIKTOK_CLIENT_KEY"), client_secret=_env("TIKTOK_CLIENT_SECRET"))
    r = requests.post(f"{API}/v2/oauth/token/", data=data, timeout=60,
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    j = r.json()
    if "access_token" not in j:
        raise RuntimeError(f"TikTok token error: {j.get('error')} - {j.get('error_description')}")
    return j


def exchange_code(code):
    return _token({"code": urllib.parse.unquote(code), "grant_type": "authorization_code", "redirect_uri": REDIRECT})


def refresh(refresh_token):
    return _token({"grant_type": "refresh_token", "refresh_token": refresh_token})


def upload_draft(video_path, access_token):
    """Send the video to the user's TikTok inbox as a draft. Returns publish_id."""
    size = os.path.getsize(video_path)
    body = {"source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}}
    r = requests.post(f"{API}/v2/post/publish/inbox/video/init/", json=body, timeout=60,
                      headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"})
    j = r.json()
    if j.get("error", {}).get("code") != "ok":
        raise RuntimeError(f"TikTok init error: {j.get('error')}")
    url, pid = j["data"]["upload_url"], j["data"]["publish_id"]
    with open(video_path, "rb") as f:
        data = f.read()
    p = requests.put(url, data=data, timeout=300, headers={
        "Content-Type": "video/mp4", "Content-Length": str(size), "Content-Range": f"bytes 0-{size - 1}/{size}"})
    if p.status_code not in (200, 201, 206):
        raise RuntimeError(f"TikTok upload failed: HTTP {p.status_code} {p.text[:200]}")
    return pid
