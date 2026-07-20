import json

LANGUAGE_MATRIX = {
    "en": {
        "script": "Latin / English",
        "style": "Natural, professional banking English.",
    },
    "ne_romanized": {
        "script": "Latin / Romanized",
        "style": (
            "Natural spoken Nepali written in Latin letters. Keep common English "
            "banking loanwords and proper nouns as-is, but the sentence grammar "
            "must stay Nepali. Do not output Hindi possessives like ka/ki/ke."
        ),
    },
    "ne_devanagari": {
        "script": "Devanagari",
        "style": (
            "Natural Nepali written entirely in Devanagari script, including digits, "
            "connectors, and proper nouns."
        ),
    },
}

FALLBACK_STRINGS = {
    "en": (
        "I don't have that information on hand — your nearest branch or our "
        "customer service line will be able to help you with that."
    ),
    "ne_romanized": (
        "Malai tyo jankari ahile chaina — tapaiko najikko shakha wa customer "
        "service lai sampark garnu hos, uniharule sahayog garnu huncha."
    ),
    "ne_devanagari": (
        "मसँग त्यो जानकारी अहिले छैन — कृपया तपाईंको नजिकको शाखा वा ग्राहक "
        "सेवामा सम्पर्क गर्नुहोस्, उहाँहरूले तपाईंलाई सहयोग गर्नुहुनेछ।"
    ),
}

DATE_DISPLAY_FORMAT = {
    "rule": (
        "When stating today's date inline, put it in parentheses right after "
        "the word for 'today'."
    ),
    "example_en": (
        "The bank is open today (Monday, July 20, 2026) from 9:00 AM to 4:00 PM."
    ),
    "example_ne_romanized": (
        "Aaja (Sombar, July 20, 2026) bank khulla cha, bihana 09:00 dekhi "
        "beluka 04:00 samma."
    ),
    "example_ne_devanagari": (
        "आज (सोमबार, जुलाई २०, २०२६) बैंक खुल्ला छ, बिहान ०९:०० देखि बेलुका "
        "०४:०० सम्म।"
    ),
}

NEPALI_LEXICON_FILTER = {
    "avoid": [
        "ka",
        "ki",
        "ke",
        "k",
        "ghanta haru",
        "khuli haina",
        "khulla hoina",
    ],
    "prefer": [
        "ko",
        "samaya",
        "khulne samaya",
        "khulla hudaina",
    ],
    "note": (
        "Use natural Nepali wording. Do not translate 'hours' literally as "
        "'ghanta haru'. Use 'samaya' or 'khulne samaya'."
    ),
}

BRANCH_NAME_DEVANAGARI = {
    "Hattisar": "हात्तिसार",
    "Sallaghari": "सल्लाघारी",
    "Attarkhel": "अत्तरखेल",
    "New Road (Kathmandu)": "न्यू रोड (काठमाडौं)",
    "Pulchowk": "पुल्चोक",
    "Pharping": "फर्पिङ",
    "Birtamod": "बिर्तामोड",
    "Biratnagar - Hanuman Das Road": "विराटनगर - हनुमानदास रोड",
    "Janakpur - Bhanu Chowk": "जनकपुर - भानु चोक",
    "Birgunj - Adarshnagar": "वीरगन्ज - आदर्शनगर",
    "Hetauda": "हेटौँडा",
    "Narayanghat - Lions Chowk": "नारायणगढ - लायन्स चोक",
    "Butwal - Amarpath": "बुटवल - अमरपथ",
    "Pokhara - New Road": "पोखरा - न्यू रोड",
    "Tulsipur": "तुलसीपुर",
    "Nepalgunj - Karkando Chowk": "नेपालगन्ज - कर्कडो चोक",
    "Surkhet - Birendra Chowk": "सुर्खेत - वीरेन्द्र चोक",
    "Dhangadi - Laxmi Narayan Chowk": "धनगढी - लक्ष्मी नारायण चोक",
}


def filtered_branch_name_devanagari(context_block: str) -> dict:
    return {
        name: devanagari
        for name, devanagari in BRANCH_NAME_DEVANAGARI.items()
        if name in context_block
    }


def build_reference_schemas(language_flag: str, context_block: str = "") -> dict:
    schemas = {
        "language_matrix": {
            language_flag: LANGUAGE_MATRIX.get(language_flag, LANGUAGE_MATRIX["en"])
        },
        "fallback_strings": {
            language_flag: FALLBACK_STRINGS.get(language_flag, FALLBACK_STRINGS["en"])
        },
        "date_display_format": {
            "rule": DATE_DISPLAY_FORMAT["rule"],
            f"example_{language_flag}": DATE_DISPLAY_FORMAT.get(
                f"example_{language_flag}",
                DATE_DISPLAY_FORMAT["example_en"],
            ),
        },
    }

    if language_flag in ("ne_romanized", "ne_devanagari"):
        schemas["nepali_lexicon_filter"] = NEPALI_LEXICON_FILTER

    if language_flag == "ne_devanagari":
        branch_map = filtered_branch_name_devanagari(context_block)
        if branch_map:
            schemas["branch_name_devanagari"] = branch_map

    return schemas


def dump_schemas(schemas: dict) -> str:
    return json.dumps(schemas, ensure_ascii=False, separators=(",", ": "))