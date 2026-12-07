import asyncio
import contextlib
import csv
import io
import json
import logging
import secrets
import time

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse

import os

from . import brain, config, flow, orders, store, tiktok
from .phone import extract_phones

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("bot")


@contextlib.asynccontextmanager
async def lifespan(_app):
    store.init()
    yield


app = FastAPI(title="TikTok DM order bot", lifespan=lifespan)
_locks: dict[str, asyncio.Lock] = {}
_recent_bot_texts: dict[str, list[tuple[float, str]]] = {}
_oauth_states: set[str] = set()


def _admin(request: Request):
    tok = request.query_params.get("token") or request.headers.get("x-admin-token")
    if not config.ADMIN_TOKEN or not secrets.compare_digest(tok or "", config.ADMIN_TOKEN):
        raise HTTPException(401, "bad token")


# ---------- health & legal pages (TikTok app review needs ToS + Privacy URLs) ----------
@app.get("/", response_class=PlainTextResponse)
def health():
    return "ok"


@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    shop = config.load_catalog().get("shop_name", "Our shop")
    return f"""<html><body style="font-family:sans-serif;max-width:700px;margin:auto">
<h1>Privacy Policy – {shop}</h1>
<p>This service answers customers who message our TikTok Business Account. We only process the messages
customers send us and the details they choose to share to place an order (name, phone number, wilaya, commune,
products). These details are used only to confirm and deliver the order (by phone call and our delivery partners).
We do not sell or share them with anyone else. Message text is processed by an AI provider (Anthropic) to write replies.
Order data is kept as long as needed for delivery, returns and accounting. To ask for deletion, send us a message
on TikTok with the word "delete".</p></body></html>"""


@app.get("/terms", response_class=HTMLResponse)
def terms():
    shop = config.load_catalog().get("shop_name", "Our shop")
    return f"""<html><body style="font-family:sans-serif;max-width:700px;margin:auto">
<h1>Terms of Service – {shop}</h1>
<p>Our TikTok messaging assistant helps you get product information and place cash-on-delivery orders.
Prices and availability are confirmed by our agent by phone before shipping. An order is final only after
this phone confirmation.</p></body></html>"""


# ---------- connect the TikTok account ----------
@app.get("/oauth/start")
def oauth_start(request: Request):
    _admin(request)
    state = secrets.token_urlsafe(16)
    _oauth_states.add(state)
    return RedirectResponse(tiktok.authorize_url(state))


@app.get("/tiktok/callback", response_class=PlainTextResponse)
async def oauth_callback(code: str = "", state: str = ""):
    if state not in _oauth_states:
        raise HTTPException(400, "bad state, restart from /oauth/start")
    _oauth_states.discard(state)
    business_id = await tiktok.exchange_code(code)
    await tiktok.register_webhook()
    return f"TikTok account connected ({business_id}). Webhook registered. You can close this page."


@app.post("/admin/register-webhook")
async def admin_register_webhook(request: Request):
    _admin(request)
    return await tiktok.register_webhook()


@app.get("/admin/orders.csv", response_class=PlainTextResponse)
def admin_orders(request: Request):
    _admin(request)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "date", "name", "phone", "wilaya", "commune", "products", "total", "sent_to_vaxaro", "error"])
    for o in store.list_orders():
        p = json.loads(o["payload"])
        w.writerow([o["id"], p.get("created_at"), p.get("customer_name"), p.get("phone"), p.get("wilaya"),
                    p.get("commune"), p.get("products_text"), p.get("total_products"), o["pushed"], o["push_error"] or ""])
    return buf.getvalue()


# ---------- TikTok webhook ----------
@app.post("/webhooks/tiktok")
async def tiktok_webhook(request: Request, bg: BackgroundTasks):
    body = await request.body()
    if not tiktok.verify_signature(request.headers.get("Tiktok-Signature"), body):
        raise HTTPException(401, "bad signature")
    event = json.loads(body)
    bg.add_task(handle_event, event)
    return {"ok": True}


async def handle_event(event: dict):
    name = event.get("event")
    business_id = event.get("user_openid")
    try:
        content = json.loads(event["content"]) if isinstance(event.get("content"), str) else event.get("content") or {}
    except (ValueError, KeyError):
        return
    conv_id = content.get("conversation_id")
    if not conv_id or name not in ("im_receive_msg", "im_send_msg"):
        return
    text = (content.get("text") or {}).get("body") or ""
    incoming = (content.get("to_user") or {}).get("id") == business_id
    msg_id = content.get("message_id") or f"{conv_id}:{time.time()}"
    ts = (content.get("timestamp") or time.time() * 1000) / 1000

    if incoming:
        if content.get("type") != "text":
            text = f"[{content.get('type', 'media')}]"  # image/sticker/shared post
        conv = store.get_conv(conv_id, business_id, content.get("from"))
        if not store.add_message(msg_id, conv_id, "user", text, ts):
            return  # duplicate delivery
        asyncio.create_task(reply_later(business_id, conv_id))
    else:
        # our own message echoed back, or the owner typed manually in the TikTok app
        if _is_bot_echo(conv_id, text):
            return
        store.get_conv(conv_id, business_id)
        if store.add_message(msg_id, conv_id, "assistant", text, ts):
            store.pause(conv_id, config.BOT_PAUSE_HOURS)
            log.info("human replied in %s, bot paused %sh", conv_id, config.BOT_PAUSE_HOURS)


def _is_bot_echo(conv_id: str, text: str) -> bool:
    recent = [(t, s) for t, s in _recent_bot_texts.get(conv_id, []) if time.time() - t < 120]
    _recent_bot_texts[conv_id] = recent
    return any(s == text for _, s in recent)


async def reply_later(business_id: str, conv_id: str):
    """Wait a few seconds so several short customer messages get one answer."""
    await asyncio.sleep(config.REPLY_DELAY_SECONDS)
    if time.time() - store.last_customer_ts(conv_id) < config.REPLY_DELAY_SECONDS - 0.5:
        return  # a newer message arrived; its own task will answer
    lock = _locks.setdefault(conv_id, asyncio.Lock())
    async with lock:
        if not store.has_unanswered(conv_id):
            return
        try:
            await answer(business_id, conv_id)
        except Exception:
            log.exception("failed to answer %s", conv_id)


async def answer(business_id: str, conv_id: str):
    conv = store.get_conv(conv_id)
    if conv["paused_until"] > time.time():
        return
    hist = [{"role": r["role"], "text": r["text"]} for r in store.history(conv_id)]
    catalog = config.load_catalog()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        await answer_scripted(business_id, conv, hist, catalog)
        return
    out = await brain.think(hist, catalog)

    # merge extracted fields; phone is validated in code, not trusted from the model
    state = conv["state"]
    for k in ("name", "wilaya", "commune", "delivery"):
        if out.get(k):
            state[k] = out[k]
    if out.get("items"):
        state["items"] = out["items"]
    customer_text = " ".join(h["text"] for h in hist if h["role"] == "user")
    phones = extract_phones(out.get("phone") or "") or extract_phones(customer_text)
    if phones:
        state["phone"] = phones[-1]
    store.save_state(conv_id, state)

    reply = (out.get("reply") or "").strip()
    if reply:
        _recent_bot_texts.setdefault(conv_id, []).append((time.time(), reply))
        mid = await tiktok.send_text(business_id, conv_id, reply)
        store.add_message(mid, conv_id, "assistant", reply)
    store.mark_answered(conv_id)

    if out.get("needs_human"):
        state["needs_human"] = True
        store.save_state(conv_id, state)
    if out.get("order_confirmed") and not conv["order_id"] and orders.ready(state):
        payload = orders.build_payload(conv, state, catalog)
        oid = store.create_order(conv_id, payload)
        log.info("order %s created for %s", oid, conv_id)
        await orders.push(oid, payload)


async def answer_scripted(business_id: str, conv: dict, hist: list[dict], catalog: dict):
    """Free mode (no AI key): fixed Darija questions, one step per customer message batch."""
    conv_id = conv["conversation_id"]
    state = conv["state"]
    # feed every unanswered customer message (they may have sent several)
    pending = []
    for h in reversed(hist):
        if h["role"] != "user":
            break
        pending.insert(0, h["text"])
    reply, complete = "", False
    for text in pending or [""]:
        reply, done = flow.step(state, text, catalog)
        complete = complete or done
    store.save_state(conv_id, state)
    if reply:
        _recent_bot_texts.setdefault(conv_id, []).append((time.time(), reply))
        mid = await tiktok.send_text(business_id, conv_id, reply)
        store.add_message(mid, conv_id, "assistant", reply)
    store.mark_answered(conv_id)
    if complete:
        state["items"] = [{"product": state["product"], "color": state.get("color") or "",
                           "size": state.get("size") or "", "quantity": state.get("quantity") or 1}]
    if complete and orders.ready(state):
        payload = orders.build_payload(conv, state, catalog)
        oid = store.create_order(conv_id, payload)
        log.info("order %s created for %s (scripted)", oid, conv_id)
        await orders.push(oid, payload)
