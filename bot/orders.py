"""Build the order and push it to Vaxaro (or any webhook, e.g. a Google Sheet)."""
import logging
import time

import httpx

from . import config, store
from .phone import normalize_phone
from .wilayas import wilaya_code

log = logging.getLogger("orders")


def ready(state: dict) -> bool:
    return bool(
        state.get("name")
        and normalize_phone(state.get("phone") or "")
        and wilaya_code(state.get("wilaya"))
        and state.get("items")
    )


def build_payload(conv: dict, state: dict, catalog: dict) -> dict:
    prices = {p["name"].lower(): p.get("price") for p in catalog.get("products", []) if p.get("name")}
    items = []
    for it in state.get("items", []):
        price = prices.get((it.get("product") or "").lower())
        items.append({**it, "unit_price": price})
    total = sum((i["unit_price"] or 0) * (i.get("quantity") or 1) for i in items) or None
    return {
        "source": "tiktok_dm",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "customer_name": state.get("name"),
        "phone": normalize_phone(state.get("phone") or ""),
        "wilaya": state.get("wilaya"),
        "wilaya_code": wilaya_code(state.get("wilaya")),
        "commune": state.get("commune") or "",
        "delivery_type": state.get("delivery") or "",
        "items": items,
        "products_text": " + ".join(
            f"{i.get('quantity') or 1}x {i.get('product')} {i.get('color') or ''} {i.get('size') or ''}".strip()
            for i in items
        ),
        "total_products": total,
        "tiktok_customer": conv.get("customer") or "",
        "tiktok_conversation_id": conv["conversation_id"],
    }


async def push(order_id: int, payload: dict) -> None:
    if not config.ORDER_WEBHOOK_URL:
        store.mark_pushed(order_id, False, "ORDER_WEBHOOK_URL not set (saved locally only)")
        return
    headers = {"Authorization": f"Bearer {config.ORDER_WEBHOOK_TOKEN}"} if config.ORDER_WEBHOOK_TOKEN else {}
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
            r = await c.post(config.ORDER_WEBHOOK_URL, json={"order_id": order_id, **payload}, headers=headers)
        r.raise_for_status()
        store.mark_pushed(order_id, True)
    except Exception as e:  # keep the order locally; visible in /admin/orders
        log.exception("push failed for order %s", order_id)
        store.mark_pushed(order_id, False, str(e)[:500])
