from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Set

from rapidfuzz import fuzz, process


# Local, deterministic aliases supported by the catalog, logs, and regional usage.
SYNONYM_MAP = {
    # Dairy & eggs
    "paalu": "milk", "paal": "milk", "palu": "milk", "doodh": "milk", "दूध": "milk", "పాలు": "milk",
    "gede paalu": "buffalo milk", "low fat milk": "double toned milk",
    "perugu": "curd", "పెరుగు": "curd", "dahi": "curd", "दही": "curd",
    "majjiga": "buttermilk", "మజ్జిగ": "buttermilk", "chaas": "buttermilk",
    "venna": "butter", "neyyi": "ghee", "nei": "ghee", "నెయ్యి": "ghee",
    "panner": "paneer", "paner": "paneer", "panneer": "paneer", "cottage cheese": "paneer",
    "mawa": "khoa", "kova": "khoa",
    "kodi guddu": "eggs", "kodi gudu": "eggs", "guddu": "eggs", "గుడ్లు": "eggs", "egg": "eggs", "anda": "eggs",
    "milkpowder": "milk powder", "low fat mik": "double toned milk",
    # Staples, grains, flours & pulses
    "biyyam": "rice", "బియ్యం": "rice", "sona masuri": "sona masoori",
    "biryani rice": "basmati rice", "basmathi": "basmati",
    "kandi pappu": "toor dal", "కంది పప్పు": "toor dal", "kandipappu": "toor dal", "toordal": "toor dal",
    "arhar dal": "toor dal", "tur dal": "toor dal", "pappu": "dal",
    "pesara pappu": "moong dal", "pesarapappu": "moong dal",
    "senaga pappu": "chana dal", "senagapappu": "chana dal",
    "minapa pappu": "urad dal", "minappappu": "urad dal",
    "red lentils": "masoor dal",
    "biyyam pindi": "rice flour", "riceflour": "rice flour",
    "aata": "atta", "ata": "atta",
    "chapati flour": "whole wheat atta", "wheat flour": "whole wheat atta",
    "godhuma pindi": "whole wheat atta", "gdhuma pindi": "whole wheat atta",
    "all purpose flour": "maida", "mida": "maida",
    "senaga pindi": "besan", "gram flour": "besan",
    "idly rava": "idli rava", "idli ava": "idli rava",
    "soji": "bombay rava", "sooji": "bombay rava", "semolina": "bombay rava",
    "upma rava": "bombay rava", "bombayrava": "bombay rava",
    "atukulu": "poha", "avalakki": "poha", "flattened rice": "poha",
    "bellam": "jaggery", "బెల్లం": "jaggery", "gud": "jaggery",
    "cheeni": "sugar", "panchadara": "sugar", "chakkera": "sugar", "chakkra": "sugar",
    "uppu": "iodised salt", "namak": "iodised salt",
    # Oils
    "sarson oil": "mustard oil",
    "verusenaga nune": "groundnut oil", "palli nune": "groundnut oil",
    "nuvvula nune": "gingelly oil", "nuvvula noone": "gingelly oil", "sesame oil": "gingelly oil",
    "kobbari nune": "coconut oil", "kobbari noone": "coconut oil",
    "refined oil": "sunflower oil",
    # Fruits & vegetables
    "ullipaya": "onion", "ఉల్లిపాయ": "onion", "pyaaz": "onion", "pyaz": "onion",
    "tamata": "tomato", "tamatar": "tomato", "టమాట": "tomato",
    "aloo": "potato", "alu": "potato", "bangala dumpa": "potato",
    "vankaya": "brinjal", "vankayalu": "brinjal", "baingan": "brinjal", "baigan": "brinjal", "eggplant": "brinjal",
    "bendakaya": "lady finger", "benda kaya": "lady finger", "bhindi": "lady finger", "ladies finger": "lady finger", "okra": "lady finger",
    "munagakaya": "drumstick", "moringa": "drumstick",
    "keera": "cucumber", "kheera": "cucumber",
    "anapakaya": "bottle gourd", "sorakaya": "bottle gourd", "lauki": "bottle gourd",
    "batani": "green peas", "battani": "green peas", "matar": "green peas",
    "allam": "ginger", "adrak": "ginger",
    "vellulli": "garlic", "vellulli payalu": "garlic", "lehsun": "garlic",
    "kothimeera": "coriander leaves", "kotimira": "coriander leaves", "cilantro": "coriander leaves", "dhaniya patta": "coriander leaves",
    "karivepaku": "curry leaves", "karepaku": "curry leaves", "karepau": "curry leaves", "kadi patta": "curry leaves",
    "palakura": "spinach", "palak": "spinach",
    "nimmakaya": "lemon", "నిమ్మకాయ": "lemon", "nimbu": "lemon",
    "pachi mirchi": "green chilli", "pachimirchi": "green chilli", "hari mirch": "green chilli", "mirchi": "green chilli", "chilies": "green chilli",
    "kobbari kaya": "coconut", "kobbari kaa": "coconut", "nariyal": "coconut", "tender coconut": "coconut",
    "arati pallu": "banana", "arati pandu": "banana", "kela": "banana",
    "mamidi pandu": "mango", "aam": "mango", "manges": "mango",
    "seb": "apple",
    # Spices & condiments
    "pasupu": "turmeric powder", "పసుపు": "turmeric powder", "haldi": "turmeric powder",
    "jeera": "cumin seeds", "jeelakarra": "cumin seeds", "jilakara": "cumin seeds",
    "avalu": "mustard seeds", "aavalu": "mustard seeds", "rai": "mustard seeds",
    "miriyalu": "black pepper", "kali mirch": "black pepper",
    "kaaram": "red chilli powder", "karam": "red chilli powder", "lal mirch": "red chilli powder",
    "dhaniya powder": "coriander powder", "dhaniyalu powder": "coriander powder",
    "chintapandu": "tamarind", "చింతపండు": "tamarind", "imli": "tamarind",
    "sambar masala": "sambar powder",
    "aavakaya": "mango pickle", "avakaya": "mango pickle", "ఆవకాయ": "mango pickle",
    "vellulli pachadi": "garlic pickle",
    "sauce": "tomato ketchup", "thene": "honey",
    # Beverages, snacks, household & personal care
    "chai": "tea", "chai patti": "tea powder", "nescafe": "instant coffee",
    "kobbari neellu": "coconut water", "mineral water": "packaged drinking water",
    "diet coke": "diet cola", "dietcola": "diet cola", "coke": "cola", "soft drink": "cola",
    "red bull": "energy drink",
    "maggi": "instant noodles", "maggie": "instant noodles",
    "lays": "potato chips", "chakli": "murukku", "janthikalu": "murukku", "chakna": "namkeen mixture",
    "milkchocolate": "milk chocolate", "iceecream": "ice cream", "icecreaam": "ice cream",
    "toast": "rusk", "parota": "malabar parotta", "paratha": "malabar parotta",
    "cerelac": "baby cereal", "baby food": "baby cereal",
    "surf": "detergent powder", "washing powder": "detergent powder",
    "dish wash": "dishwash", "vim liquid": "dishwash liquid",
    "phenyl": "floor cleaner", "lizol": "floor cleaner", "floorcleaner": "floor cleaner", "harpic": "toilet cleaner",
    "dustbin bags": "garbage bags", "trash bags": "garbage bags",
    "all out": "mosquito repellent", "agipetti": "matchbox", "match box": "matchbox",
    "agarbathi": "agarbatti", "agaratti": "agarbatti", "incense sticks": "agarbatti",
    "kapur": "camphor", "karpooram": "camphor", "karpuram": "camphor",
    "sabbu": "bath soap", "pampers": "baby diapers", "whisper": "sanitary pads",
    "moisturiser": "body lotion", "facewash": "face wash", "shaving foam": "shaving cream",
    "paste": "toothpaste", "brush": "toothbrush",
    # Common spelling variants
    "choclate": "chocolate", "chocolaate": "chocolate", "turmaric": "turmeric",
    "bscuits": "biscuits", "drumsticck": "drumstick",
}

BRAND_ALIASES = {
    "godavari": "godavari dairy",
    "amma kitchen": "ammas kitchen",
    "amma's kitchen": "ammas kitchen",
    "deccan gold": "deccan gold",
    "thela select": "thela select",
    "thela fresh": "thela fresh",
    "krishna valley": "krishna valley",
    "golconda": "golconda grains",
    "annapurna": "annapurna mills",
    "banjara": "banjara spice",
    "malabar": "malabar leaf",
}

CHEAP_TOKENS = {"cheap", "cheapest", "lowest", "budget", "affordable"}


@dataclass
class ParsedQuery:
    raw_query: str
    normalized_query: str
    expanded_query: str
    tokens: list[str] = field(default_factory=list)
    max_price: Optional[float] = None
    min_price: Optional[float] = None
    sort_by_price_asc: bool = False
    target_size_val: Optional[float] = None
    target_size_unit: Optional[str] = None
    explicit_brand: Optional[str] = None
    is_flavor_or_sweet_milk: bool = False


class QueryParser:
    def __init__(self, known_brands: Set[str], vocabulary: Set[str]) -> None:
        self.known_brands = {brand.lower().strip() for brand in known_brands if brand}
        self.raw_vocab = {word for word in vocabulary if len(word) >= 3}
        self.vocab = sorted(
            self.raw_vocab
            | {word for phrase in SYNONYM_MAP.values() for word in phrase.split() if len(word) >= 3}
            | {word for phrase in SYNONYM_MAP for word in phrase.split() if len(word) >= 3 and word.isascii()}
        )
        self.ascii_vocab_ge4 = [word for word in self.vocab if len(word) >= 4 and word.isascii()]
        self.non_ascii_phrases = [key for key in SYNONYM_MAP if not key.isascii()]
        self.non_ascii_tokens = [
            word for key in self.non_ascii_phrases for word in key.split() if len(word) >= 2
        ]

    def _normalize_morphology(self, token: str) -> Optional[str]:
        if token in self.raw_vocab or token in SYNONYM_MAP:
            return token
        candidates = [f"{token}s", f"{token}es"]
        if token.endswith("ies") and len(token) > 4:
            candidates.append(f"{token[:-3]}y")
        if token.endswith("es") and len(token) > 3:
            candidates.append(token[:-2])
        if token.endswith("s") and len(token) > 3:
            candidates.append(token[:-1])
        for cand in candidates:
            if cand in SYNONYM_MAP:
                return SYNONYM_MAP[cand]
            if cand in self.raw_vocab:
                return cand
        return None

    def _correct_token(self, token: str) -> str:
        if any(ch.isdigit() for ch in token):
            return token
        if token in SYNONYM_MAP:
            return SYNONYM_MAP[token]
        if token in self.raw_vocab:
            return token

        if not token.isascii():
            if len(token) >= 3 and self.non_ascii_tokens:
                match = process.extractOne(token, self.non_ascii_tokens, scorer=fuzz.ratio, score_cutoff=84)
                if match:
                    return SYNONYM_MAP.get(match[0], match[0])
            return token

        morph = self._normalize_morphology(token)
        if morph is not None:
            return morph

        if len(token) <= 3:
            return token

        # Collapse stretched characters (e.g., toomoto -> tomoto, basmmathi -> basmathi)
        collapsed_double = re.sub(r"(.)\1{2,}", r"\1\1", token)
        collapsed_single = re.sub(r"(.)\1+", r"\1", token)
        for cand in (collapsed_double, collapsed_single):
            if cand in SYNONYM_MAP:
                return SYNONYM_MAP[cand]
            if cand in self.raw_vocab:
                return cand

        # Use pure Levenshtein ratio (not partial WRatio) so substrings like "and"
        # never hijack unrelated tokens.
        for probe in dict.fromkeys((token, collapsed_double, collapsed_single)):
            if len(probe) < 4:
                continue
            cutoff = 88 if len(probe) <= 4 else 82
            match = process.extractOne(probe, self.ascii_vocab_ge4, scorer=fuzz.ratio, score_cutoff=cutoff)
            if match:
                return match[0]
        return token

    def _replace_phrases(self, query: str) -> str:
        for source, target in sorted(SYNONYM_MAP.items(), key=lambda item: len(item[0]), reverse=True):
            pattern = rf"(?<!\w){re.escape(source)}(?!\w)"
            query = re.sub(pattern, target, query)
        if not query.isascii() and self.non_ascii_phrases:
            match = process.extractOne(query, self.non_ascii_phrases, scorer=fuzz.ratio, score_cutoff=88)
            if match:
                return SYNONYM_MAP[match[0]]
        return query

    def parse(self, raw_query: str) -> ParsedQuery:
        q = " ".join(str(raw_query or "").strip().lower().split())
        normalized = q
        max_price = min_price = None
        sort_by_price = False

        # Explicit budget constraints, including ₹, Rs and comparison operators.
        price_patterns = [
            (r"(?:under|below|less\s+than|upto|up\s+to|within|max|<=)\s*(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)", "max"),
            (r"(?:above|over|more\s+than|>=)\s*(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)", "min"),
        ]
        for pattern, kind in price_patterns:
            match = re.search(pattern, q)
            if match:
                amount = float(match.group(1))
                if kind == "max":
                    max_price = amount
                else:
                    min_price = amount
                q = (q[:match.start()] + " " + q[match.end():]).strip()

        # Strip punctuation symbols without stripping Unicode Indic vowel marks/viramas.
        q = re.sub(r"[,?;:!\(\)\[\]\{\}\"/\\|`~@#$%^&*+=<>₹]+", " ", q)
        q = " ".join(q.split())

        words = []
        for word in q.split():
            if word in CHEAP_TOKENS:
                sort_by_price = True
            else:
                words.append(word)
        q = " ".join(words)

        size_value = None
        size_unit = None
        size_match = re.search(
            r"\b(\d+(?:\.\d+)?)\s*(kg|kgs|g|gm|gms|gram|grams|l|ltr|ltrs|litre|litres|liter|liters|ml|pcs|pieces|nos)\b",
            q,
        )
        if size_match:
            amount = float(size_match.group(1))
            unit = size_match.group(2)
            if unit in {"kg", "kgs"}:
                size_value, size_unit = amount * 1000, "g"
            elif unit in {"g", "gm", "gms", "gram", "grams"}:
                size_value, size_unit = amount, "g"
            elif unit in {"l", "ltr", "ltrs", "litre", "litres", "liter", "liters"}:
                size_value, size_unit = amount * 1000, "ml"
            elif unit == "ml":
                size_value, size_unit = amount, "ml"
            else:
                size_value, size_unit = amount, "pcs"
            q = (q[:size_match.start()] + " " + q[size_match.end():]).strip()
        else:
            # Bare numeric pack-size shorthand is ambiguous. Only interpret it for
            # common categories and only when it is the final token.
            bare = re.search(r"\b(\d+(?:\.\d+)?)\s*$", q)
            if bare:
                amount = float(bare.group(1))
                prefix = q[:bare.start()].strip()
                if re.search(r"\b(atta|rice|dal|flour|sugar|poha|rava)\b", prefix):
                    size_value, size_unit = amount * 1000, "g"
                    q = prefix
                elif re.search(r"\b(eggs?)\b", prefix):
                    size_value, size_unit = amount, "pcs"
                    q = prefix

        explicit_brand = None
        q_no_apos = q.replace("'", "")
        for brand in sorted(self.known_brands, key=len, reverse=True):
            if re.search(rf"(?<!\w){re.escape(brand)}(?!\w)", q_no_apos):
                explicit_brand = brand
                break
        if explicit_brand is None:
            for alias, canonical in sorted(BRAND_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
                if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", q):
                    explicit_brand = canonical
                    break

        q_clean = re.sub(r"['.-]+", " ", q)
        q_clean = " ".join(q_clean.split())
        expanded = self._replace_phrases(q_clean)
        corrected = [self._correct_token(token) for token in expanded.split()]
        expanded = self._replace_phrases(" ".join(corrected))
        tokens = expanded.split()
        flavor_terms = {"chocolate", "flavoured", "flavored", "badam", "strawberry", "powder"}
        is_flavored = any(token in flavor_terms for token in tokens)

        return ParsedQuery(
            raw_query=raw_query,
            normalized_query=normalized,
            expanded_query=expanded,
            tokens=tokens,
            max_price=max_price,
            min_price=min_price,
            sort_by_price_asc=sort_by_price,
            target_size_val=size_value,
            target_size_unit=size_unit,
            explicit_brand=explicit_brand,
            is_flavor_or_sweet_milk=is_flavored,
        )
