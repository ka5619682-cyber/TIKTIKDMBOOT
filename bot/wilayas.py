import re
import unicodedata

WILAYAS = [
    "Adrar", "Chlef", "Laghouat", "Oum El Bouaghi", "Batna", "Béjaïa", "Biskra", "Béchar",
    "Blida", "Bouira", "Tamanrasset", "Tébessa", "Tlemcen", "Tiaret", "Tizi Ouzou", "Alger",
    "Djelfa", "Jijel", "Sétif", "Saïda", "Skikda", "Sidi Bel Abbès", "Annaba", "Guelma",
    "Constantine", "Médéa", "Mostaganem", "M'Sila", "Mascara", "Ouargla", "Oran", "El Bayadh",
    "Illizi", "Bordj Bou Arréridj", "Boumerdès", "El Tarf", "Tindouf", "Tissemsilt", "El Oued",
    "Khenchela", "Souk Ahras", "Tipaza", "Mila", "Aïn Defla", "Naâma", "Aïn Témouchent",
    "Ghardaïa", "Relizane", "Timimoun", "Bordj Badji Mokhtar", "Ouled Djellal", "Béni Abbès",
    "In Salah", "In Guezzam", "Touggourt", "Djanet", "El M'Ghair", "El Meniaa",
]
WILAYAS_AR = [
    "أدرار", "الشلف", "الأغواط", "أم البواقي", "باتنة", "بجاية", "بسكرة", "بشار", "البليدة", "البويرة",
    "تمنراست", "تبسة", "تلمسان", "تيارت", "تيزي وزو", "الجزائر", "الجلفة", "جيجل", "سطيف", "سعيدة",
    "سكيكدة", "سيدي بلعباس", "عنابة", "قالمة", "قسنطينة", "المدية", "مستغانم", "المسيلة", "معسكر", "ورقلة",
    "وهران", "البيض", "إليزي", "برج بوعريريج", "بومرداس", "الطارف", "تندوف", "تيسمسيلت", "الوادي", "خنشلة",
    "سوق أهراس", "تيبازة", "ميلة", "عين الدفلى", "النعامة", "عين تموشنت", "غرداية", "غليزان", "تيميمون",
    "برج باجي مختار", "أولاد جلال", "بني عباس", "عين صالح", "عين قزام", "تقرت", "جانت", "المغير", "المنيعة",
]
_EXTRA = {  # common spellings -> wilaya number
    "dzayer": 16, "alger": 16, "algiers": 16, "assima": 16, "العاصمة": 16, "دزاير": 16,
    "bejaia": 6, "bgayet": 6, "tizi": 15, "bba": 34, "bordj": 34, "sba": 22, "sidi bel abbes": 22,
    "msila": 28, "setif": 19, "stif": 19, "annaba": 23, "oran": 31, "wahran": 31, "constantine": 25,
    "qsentina": 25, "blida": 9, "boumerdes": 35, "tipaza": 42, "medea": 26, "ain defla": 44,
    "ain temouchent": 46, "ghardaia": 47, "el eulma": 19, "العلمة": 19,
}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _strip_al(s: str) -> str:
    return re.sub(r"^ال", "", s)


_INDEX: list[tuple[str, int]] = []
for i, (fr, ar) in enumerate(zip(WILAYAS, WILAYAS_AR), start=1):
    _INDEX += [(_norm(fr), i), (_strip_al(_norm(ar)), i)]
for k, v in _EXTRA.items():
    _INDEX.append((_strip_al(_norm(k)), v))
_INDEX.sort(key=lambda x: -len(x[0]))  # longest names first


def find_wilaya(text: str, allow_number: bool = False) -> str | None:
    """Return the official (French) wilaya name found in text, or None."""
    t = " " + " ".join(_strip_al(w) for w in _norm(text).split()) + " "
    for name, num in _INDEX:
        if f" {name} " in t:
            return WILAYAS[num - 1]
    if allow_number:
        m = re.fullmatch(r"\s*(\d{1,2})\s*", text)
        if m and 1 <= int(m.group(1)) <= 58:
            return WILAYAS[int(m.group(1)) - 1]
    return None


def wilaya_code(name: str | None) -> int | None:
    if not name:
        return None
    n = name.strip().lower()
    for i, w in enumerate(WILAYAS, start=1):
        if w.lower() == n:
            return i
    return None
WILAYAS = [
    "Adrar", "Chlef", "Laghouat", "Oum El Bouaghi", "Batna", "Béjaïa", "Biskra", "Béchar",
    "Blida", "Bouira", "Tamanrasset", "Tébessa", "Tlemcen", "Tiaret", "Tizi Ouzou", "Alger",
    "Djelfa", "Jijel", "Sétif", "Saïda", "Skikda", "Sidi Bel Abbès", "Annaba", "Guelma",
    "Constantine", "Médéa", "Mostaganem", "M'Sila", "Mascara", "Ouargla", "Oran", "El Bayadh",
    "Illizi", "Bordj Bou Arréridj", "Boumerdès", "El Tarf", "Tindouf", "Tissemsilt", "El Oued",
    "Khenchela", "Souk Ahras", "Tipaza", "Mila", "Aïn Defla", "Naâma", "Aïn Témouchent",
    "Ghardaïa", "Relizane", "Timimoun", "Bordj Badji Mokhtar", "Ouled Djellal", "Béni Abbès",
    "In Salah", "In Guezzam", "Touggourt", "Djanet", "El M'Ghair", "El Meniaa",
]

def wilaya_code(name: str | None) -> int | None:
    if not name:
        return None
    n = name.strip().lower()
    for i, w in enumerate(WILAYAS, start=1):
        if w.lower() == n:
            return i
    return None
