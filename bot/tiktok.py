"""TikTok Business Messaging API client (DMs on a TikTok Business Account)."""
import hashlib
import hmac
import time
from urllib.parse import urlencode

import httpx

from . import config, store

SCOPES = "user.info.basic,user.info.username,user.account.type,message.list.read,message.list.send,message.list.manage"


class TikTokError(Exception):
    pass


def _check(resp: httpx.Response) -> dict:
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 0:
        raise TikTokError(f"{data.get('code')}: {data.get('message')}")
    return data["data"]


def redirect_uri() -> str:
    return f"{config.PUBLIC_URL}/tiktok/callback"


def authorize_url(state: str) -> str:
    q = {
        "client_key": config.TIKTOK_APP_ID,
        "response_type": "code",
        "scope": SCOPES,
        "redirect_uri": redirect_uri(),
        "state": state,
    }
    return "https://www.tiktok.com/v2/auth/authorize?" + urlencode(q)


async def exchange_code(code: str) -> str:
    async with httpx.AsyncClient(timeout=20) as c:
        d = _check(await c.post(f"{config.TIKTOK_API}/tt_user/oauth2/token/", json={
            "client_id": config.TIKTOK_APP_ID, "client_secret": config.TIKTOK_APP_SECRET,
            "grant_type": "authorization_code", "auth_code": code, "redirect_uri": redirect_uri(),
        }))
    store.save_token(d["open_id"], d["access_token"], d["refresh_token"], d["expires_in"], d["refresh_token_expires_in"])
    return d["open_id"]


async def access_token(business_id: str) -> str:
    t = store.get_token(business_id)
    if not t:
        raise TikTokError("No TikTok account connected. Open /oauth/start first.")
    if t["expires_at"] - 300 > time.time():
        return t["access_token"]
    if t["refresh_expires_at"] < time.time():
        raise TikTokError("TikTok authorization expired. Reconnect via /oauth/start.")
    async with httpx.AsyncClient(timeout=20) as c:
        d = _check(await c.post(f"{config.TIKTOK_API}/tt_user/oauth2/refresh_token/", json={
            "client_id": config.TIKTOK_APP_ID, "client_secret": config.TIKTOK_APP_SECRET,
            "grant_type": "refresh_token", "refresh_token": t["refresh_token"],
        }))
    store.save_token(business_id, d["access_token"], d["refresh_token"], d["expires_in"], d["refresh_token_expires_in"])
    return d["access_token"]


async def send_text(business_id: str, conversation_id: str, text: str) -> str:
    token = await access_token(business_id)
    async with httpx.AsyncClient(timeout=20) as c:
        d = _check(await c.post(
            f"{config.TIKTOK_API}/business/message/send/",
            headers={"Access-Token": token},
            json={"business_id": business_id, "recipient_type": "CONVERSATION", "recipient": conversation_id,
                  "message_type": "TEXT", "text": {"body": text}},
        ))
    return d["message"]["message_id"]


async def register_webhook() -> dict:
    async with httpx.AsyncClient(timeout=20) as c:
        return _check(await c.post(f"{config.TIKTOK_API}/business/webhook/update/", json={
            "app_id": config.TIKTOK_APP_ID, "secret": config.TIKTOK_APP_SECRET,
            "event_type": "DIRECT_MESSAGE", "callback_url": f"{config.PUBLIC_URL}/webhooks/tiktok",
        }))


def verify_signature(header: str | None, body: bytes, max_age: int = 300) -> bool:
    """Header 'Tiktok-Signature: t=<ts>,s=<hex hmac_sha256(secret, f"{t}.{body}")>'."""
    if not header or not config.TIKTOK_APP_SECRET:
        return False
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    ts, sig = parts.get("t"), parts.get("s")
    if not ts or not sig or not ts.isdigit():
        return False
    expected = hmac.new(config.TIKTOK_APP_SECRET.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig) and abs(time.time() - int(ts)) <= max_age
