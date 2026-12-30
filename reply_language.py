"""Choose a reply script from the current message and short conversational follow-ups."""

import re

TELUGU = re.compile(r"[\u0c00-\u0c7f]")
ROMAN = re.compile(
    r"\b(?:naa?ku|naak[uoa]|neeku|meeku|nuvvu|meeru|nenu|manam|"
    r"ka+[vw]a+l[ie]+|kaavaalaa|kaadu|ledu|chepp[uao]|cheppandi|chepthava|cheppava|"
    r"ela+[gv]?a?|elanti|baagunnava|bagunnava|unnava|em chestunnavu|elaa|naku|cheppu|inka|meerela|chala|avuna|enduku|yenduku|enti|emiti|emaina|emundi|ekkada|eppudu|"
    r"unnav[au]?|unnaru|undi|undhi|untundi|vundhi|vundi|unnayi|chesavu|chestunnav|"
    r"tinali|thinali|tinalani|aakali|akali|baagundi|bagundi|baagunna|bagunna|"
    r"nijama|ardham|artham|avunu|sarey|telugulo|chesthava|cheyyandi|cheyyali|"
    r"chesi|cheyandi|cheyyi|cheyi|chei|chey|chesey|ivvu|ivvandi|kavali|telusa|ayindi)\b",
    re.I,
)
FOLLOWUP = re.compile(
    r"(?:inka|mari|sare|emo|enti|avuna|adi|idhi|adi ela|ok|hmm|(?:veg|non[- ]?veg|spicy|rice|dosa|idli|biryani|pizza|yes|no|more|example))",
    re.I,
)
ENGLISH = re.compile(
    r"\b(?:(?:reply|respond|answer|explain|translate|write)(?:\s+\w+){0,3}\s+(?:in|into|to) english|english (?:please|lo|only))\b",
    re.I,
)


def telugu_style(text, context=()):
    text = text.strip().rstrip(" .?!")
    if ENGLISH.search(text):
        return ""
    if TELUGU.search(text):
        return "te"
    if ROMAN.search(text) or re.search(
        r"\b(?:romanized telugu|telugu lo|telugu in english letters)\b", text, re.I
    ):
        return "te-Latn"
    if context and FOLLOWUP.fullmatch(text):
        for question, _ in reversed(context[-4:]):
            style = telugu_style(question)
            if style or not FOLLOWUP.fullmatch(question.strip(" .?!")):
                return style
    return ""


def instruction(style):
    if style == "te-Latn":
        return (
            "Reply in natural, conversational Telugu typed in English letters (Romanized Telugu). "
            "Use Telugu grammar and everyday words, with familiar English nouns where natural. "
            "Read informal spellings like naangu or naku as naaku, meaning I want when paired with kavali. "
            "Give a helpful answer or concrete suggestions before asking a follow-up. Never just repeat the user's words. "
            "Do not quote the reply. Keep code and names intact. Respect explicit translation requests.\n"
            "Sample conversation for style only:\n"
            "User: naaku snacks kavali\nSiri: Em tinalani undi? Intlo bread unte sandwich chesukovachu.\n"
            "User: spicy\nSiri: Aithe mirchi bajji leda masala toast try cheyyi.\n"
            "Ippudu user adigina daniki Telugulo, English letters tho samadhanam ivvu."
        )
    if style == "te":
        return "Reply in natural Telugu using Telugu script. Preserve code and names. Follow explicit translation requests."
    return ""
