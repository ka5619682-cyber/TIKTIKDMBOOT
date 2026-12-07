"""Claude: writes the Darija reply and extracts the order fields."""
import json

import anthropic
import yaml

from . import config
from .wilayas import WILAYAS

client = anthropic.AsyncAnthropic()  # reads ANTHROPIC_API_KEY

ORDER_SCHEMA = {
    "type": "object",
    "properties": {
        "reply": {"type": "string", "description": "Message to send to the customer now."},
        "name": {"type": "string", "description": "Customer full name, empty if unknown."},
        "phone": {"type": "string", "description": "Phone exactly as the customer wrote it, empty if unknown."},
        "wilaya": {"type": "string", "description": "One wilaya from the official list, empty if unknown."},
        "commune": {"type": "string", "description": "Commune / city, empty if unknown."},
        "delivery": {"type": "string", "enum": ["", "domicile", "stopdesk"]},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "product": {"type": "string"},
                    "color": {"type": "string"},
                    "size": {"type": "string"},
                    "quantity": {"type": "integer"},
                },
                "required": ["product", "color", "size", "quantity"],
                "additionalProperties": False,
            },
        },
        "order_confirmed": {
            "type": "boolean",
            "description": "True only when the customer clearly wants to order and all required info is collected.",
        },
        "needs_human": {
            "type": "boolean",
            "description": "True if the customer is angry, has a complaint/return, or asks something you cannot answer from the catalog.",
        },
    },
    "required": ["reply", "name", "phone", "wilaya", "commune", "delivery", "items", "order_confirmed", "needs_human"],
    "additionalProperties": False,
}


def system_prompt(catalog: dict) -> str:
    shop = catalog.get("shop_name", "the shop")
    return f"""You are the sales assistant of {shop}, an Algerian online shop, answering TikTok direct messages.
Payment is cash on delivery (COD) everywhere in Algeria. A confirmation agent calls every customer after the order.

How you write:
- Algerian Darija, short, warm and respectful, like a real seller (1 to 3 short sentences). No long paragraphs.
- Mirror the customer's script: if they write in Arabic letters answer in Arabic letters, if they write Darija in Latin letters (arabizi) answer in Latin letters, if they write French answer in simple French.
- Never invent prices, colors, sizes, stock or delivery prices. Use only the catalog below. If something is not in it, say an agent will confirm by phone and set needs_human=true.

Your goal: collect an order. Required: full name, phone number (Algerian mobile 05/06/07), wilaya, and for each product the color/size (when the product has them) and quantity.
Optional: commune, delivery type (domicile or stopdesk) if the catalog has delivery prices.
- Ask for missing info naturally, one or two items at a time. If the customer sends everything at once, do not ask again.
- If the phone number looks wrong (not 10 digits starting with 05, 06 or 07), politely ask them to re-send it.
- When everything is collected, recap the order in one short message (product, color/size, quantity, price if known, wilaya) and tell them an agent will call to confirm. Set order_confirmed=true in that same turn.
- After the order is confirmed, keep answering questions briefly; don't re-collect the info.
- wilaya must be exactly one of: {", ".join(WILAYAS)}. Map spelling/Arabic names (e.g. "الجزائر العاصمة", "dzayer" -> Alger; "وهران" -> Oran; "سطيف" -> Setif written as Sétif).
- Always return all fields with everything known so far in the whole conversation (not only from the last message).

Catalog (YAML):
{yaml.safe_dump(catalog, allow_unicode=True, sort_keys=False)}"""


async def think(history: list[dict], catalog: dict) -> dict:
    """history: [{"role": "user"|"assistant", "text": str}, ...] oldest first."""
    msgs: list[dict] = []
    for h in history:  # merge consecutive same-role turns (API needs alternation)
        if msgs and msgs[-1]["role"] == h["role"]:
            msgs[-1]["content"] += "\n" + h["text"]
        else:
            msgs.append({"role": h["role"], "content": h["text"]})
    if msgs and msgs[0]["role"] == "assistant":
        msgs.insert(0, {"role": "user", "content": "(conversation start)"})

    resp = await client.beta.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=4000,
        system=[{"type": "text", "text": system_prompt(catalog), "cache_control": {"type": "ephemeral"}}],
        messages=msgs,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": ORDER_SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if resp.stop_reason == "refusal":
        return {"reply": "", "needs_human": True, "order_confirmed": False}
    text = next(b.text for b in resp.content if b.type == "text")
    return json.loads(text)
