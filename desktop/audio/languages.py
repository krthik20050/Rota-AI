"""Shared speech choices. Whisper accepts language codes, not regional locales."""

LANGUAGES = {
    "en": "English",
    "en-IN": "English (India)",
    "auto": "Detect automatically",
    "hi": "Hindi · हिन्दी",
    "ml": "Malayalam · മലയാളം",
    "ta": "Tamil · தமிழ்",
    "te": "Telugu · తెలుగు",
    "kn": "Kannada · ಕನ್ನಡ",
    "mr": "Marathi · मराठी",
    "bn": "Bengali · বাংলা",
    "gu": "Gujarati · ગુજરાતી",
    "pa": "Punjabi · ਪੰਜਾਬੀ",
    "ur": "Urdu · اردو",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
}


def compatible_model(model, language):
    if language in LANGUAGES and language != "en":
        return model.removesuffix(".en")
    return model


def whisper_language(language):
    if language == "auto":
        return None
    return language if language in LANGUAGES and language != "en-IN" else "en"


# Short language examples only. Never pass formatting instructions to ASR.
SCRIPT_HINTS = {
    "hi": "हिन्दी में बातचीत।",
    "ml": "ഇത് ഒരു സാധാരണ സംഭാഷണമാണ്. മലയാളം ഭാഷയിൽ സംസാരിക്കുന്നു.",
    "ta": "தமிழ் மொழியில் ஒரு உரையாடல்.",
}
INDIAN_ENGLISH = "Indian English. India, Mumbai, Delhi, Bengaluru, Chennai, Kochi, Hyderabad, Pune, rupees, lakh, crore."


def valid_script(text, language):
    """Reject a wrong Indic script without rejecting English phrases in mixed speech."""
    blocks = {
        "hi": 0x0900,
        "mr": 0x0900,
        "ml": 0x0D00,
        "ta": 0x0B80,
        "kn": 0x0C80,
        "te": 0x0C00,
        "bn": 0x0980,
        "pa": 0x0A00,
        "gu": 0x0A80,
    }
    if language not in blocks:
        return True
    start = blocks[language]
    letters = [ord(c) for c in text if c.isalpha() and 0x0600 <= ord(c) < 0x0D80]
    return len(letters) < 3 or any(start <= code < start + 128 for code in letters)
