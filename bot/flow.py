"""Free scripted conversation (no AI): asks product -> color -> size -> quantity -> name -> phone -> wilaya."""
import re

from .phone import extract_phones
from .wilayas import _norm, find_wilaya

PRICE_WORDS = ("شحال", "سعر", "السعر", "prix", "combien", "ch7al", "chhal", "chehal", "9adach", "قداش", "price")
NEW_ORDER_WORDS = ("جديد", "jdid", "nouveau", "new")


def _products(catalog):
    return [p for p in catalog.get("products", []) if p.get("name")]


def _menu(catalog) -> str:
    lines = []
    for i, p in enumerate(_products(catalog), start=1):
        price = f" – {p['price']} دج" if p.get("price") else ""
        lines.append(f"{i}. {p['name']}{price}")
    return "\n".join(lines)


def _numbered(options) -> str:
    return "\n".join(f"{i}. {o}" for i, o in enumerate(options, start=1))


def _pick(text: str, options: list[str]) -> str | None:
    t = _norm(text)
    m = re.fullmatch(r"\s*(\d{1,2})\s*", text)
    if m and 1 <= int(m.group(1)) <= len(options):
        return options[int(m.group(1)) - 1]
    for o in sorted(options, key=len, reverse=True):
        no = _norm(str(o))
        if no and (f" {no} " in f" {t} " or (len(no) > 3 and no in t)):
            return o
    return None


def _product(catalog, name):
    return next((p for p in _products(catalog) if p["name"] == name), {})


def _next_question(state, catalog) -> str | None:
    p = _product(catalog, state.get("product"))
    if not state.get("product"):
        return "واش حاب تطلب؟ ابعتلنا الرقم:\n" + _menu(catalog)
    if p.get("colors") and not state.get("color"):
        return "شمن لون حاب؟\n" + _numbered(p["colors"])
    if p.get("sizes") and not state.get("size"):
        return "شمن مقاس؟\n" + _numbered(p["sizes"])
    if not state.get("quantity"):
        return "شحال من وحدة حاب؟ (ابعت رقم، مثلا 1)"
    if not state.get("name"):
        return "عطينا الاسم واللقب من فضلك 🙏"
    if not state.get("phone"):
        return "ابعتلنا رقم الهاتف تاعك (05 / 06 / 07)"
    if not state.get("wilaya"):
        return "منين انت؟ ابعت اسم الولاية ولا الرقم تاعها (مثلا 16)"
    return None


def _recap(state, catalog) -> str:
    p = _product(catalog, state["product"])
    qty = state.get("quantity") or 1
    desc = " ".join(x for x in [state["product"], state.get("color") or "", state.get("size") or ""] if x)
    total = f" = {p['price'] * qty} دج + التوصيل" if p.get("price") else ""
    return (f"✅ طلبيتك تسجلت:\n{qty} × {desc}{total}\n"
            f"الاسم: {state['name']}\nالهاتف: {state['phone']}\nالولاية: {state['wilaya']}\n"
            "العون تاعنا يعيطلك قريب باش يأكد معاك. يعطيك الصحة 🌸")


def step(state: dict, text: str, catalog: dict) -> tuple[str, bool]:
    """Update state from the customer's latest message. Returns (reply, order_complete)."""
    text = (text or "").strip()
    low = _norm(text)

    if state.get("done"):
        if any(w in low.split() for w in NEW_ORDER_WORDS):
            for k in ("product", "color", "size", "quantity", "done"):
                state.pop(k, None)
            return "مرحبا 🌸 " + _next_question(state, catalog), False
        return "طلبيتك راهي مسجلة ✅ العون يعيطلك قريب. إذا حاب تطلب حاجة أخرى اكتب: جديد", False

    prefix = ""
    if not state.get("greeted"):
        state["greeted"] = True
        prefix = "السلام عليكم، مرحبا بيك 🌸\n"

    asked = state.get("asked")
    # phone & wilaya can come at any moment
    phones = extract_phones(text)
    if phones:
        state["phone"] = phones[-1]
    w = find_wilaya(text, allow_number=(asked == "wilaya"))
    if w:
        state["wilaya"] = w

    if any(k in low for k in PRICE_WORDS) and asked != "name":
        prefix += "الأسعار:\n" + _menu(catalog) + "\n\n"

    names = [p["name"] for p in _products(catalog)]
    if asked == "product" or not state.get("product"):
        got = _pick(text, names)
        if got:
            state["product"] = got
    p = _product(catalog, state.get("product"))
    if state.get("product"):
        if p.get("colors") and not state.get("color") and asked in ("color", "product"):
            state["color"] = _pick(text, p["colors"]) if asked == "color" else _pick_word(text, p["colors"])
        if p.get("sizes") and not state.get("size") and asked in ("size", "color", "product"):
            state["size"] = _pick(text, p["sizes"]) if asked == "size" else _pick_word(text, p["sizes"])
    if asked == "quantity":
        m = re.fullmatch(r"\s*(\d{1,2})\s*", text)
        if m and 1 <= int(m.group(1)) <= 50:
            state["quantity"] = int(m.group(1))
        elif re.search(r"(وحدة|wa7da|une|one)", low):
            state["quantity"] = 1
    if asked == "name" and not phones and 2 <= len(text) <= 60 and not re.search(r"\d", text):
        state["name"] = text
    if asked == "phone" and not phones and re.search(r"\d{3,}", text.replace(" ", "")):
        state["asked"] = "phone"
        return prefix + "الرقم ماشي صحيح 🙏 لازم 10 أرقام ويبدا بـ 05 ولا 06 ولا 07", False

    q = _next_question(state, catalog)
    if q:
        state["asked"] = _key_for(state, catalog)
        return prefix + q, False
    state["done"] = True
    state["asked"] = None
    return prefix + _recap(state, catalog), True


def _pick_word(text, options):
    """Only accept an option mentioned as a word (avoid guessing from a number)."""
    if re.fullmatch(r"\s*\d+\s*", text):
        return None
    return _pick(text, options)


def _key_for(state, catalog) -> str:
    p = _product(catalog, state.get("product"))
    if not state.get("product"):
        return "product"
    if p.get("colors") and not state.get("color"):
        return "color"
    if p.get("sizes") and not state.get("size"):
        return "size"
    for k in ("quantity", "name", "phone", "wilaya"):
        if not state.get(k):
            return k
    return ""
