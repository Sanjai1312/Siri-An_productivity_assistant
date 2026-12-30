"""Website names and registrable-domain matching shared by tab actions."""

import re

from publicsuffixlist import PublicSuffixList

OPEN_ONLY = {
    "wikipedia": "wikipedia.org",
    "wiki pedia": "wikipedia.org",
    "stack overflow": "stackoverflow.com",
    "stackoverflow": "stackoverflow.com",
    "google maps": "maps.google.com",
    "google drive": "drive.google.com",
    "google docs": "docs.google.com",
}
SITES = {
    "youtube": "youtube.com",
    "you tube": "youtube.com",
    "github": "github.com",
    "git hub": "github.com",
    "gmail": "mail.google.com",
    "g mail": "mail.google.com",
    "instagram": "instagram.com",
    "facebook": "facebook.com",
    "google": "google.com",
    "google calendar": "calendar.google.com",
    "google calender": "calendar.google.com",
    "reddit": "reddit.com",
    "netflix": "netflix.com",
    "amazon": "amazon.com",
    "linkedin": "linkedin.com",
    "twitter": "x.com",
    "whatsapp web": "web.whatsapp.com",
    "youtube music": "music.youtube.com",
}
TAB_ONLY = {
    "chatgpt": "chatgpt.com",
    "chat gpt": "chatgpt.com",
    "whatsapp": "web.whatsapp.com",
    "spotify": "open.spotify.com",
    "claude": "claude.ai",
}


SUFFIXES = PublicSuffixList()
HOST = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}")


def belongs(address, query):
    if not HOST.fullmatch(address):
        return False
    root = SUFFIXES.privatesuffix(address)
    if not root:
        return False
    if "." in query:
        return address == query or (
            root == SUFFIXES.privatesuffix(query) and address.endswith("." + query)
        )
    return root.split(".")[0] == query


def label(name):
    if re.search(
        r"\b(?:then|and|window|windows|app|application|browser|tab|tabs|website|site)\b",
        name,
    ):
        return None
    if re.fullmatch(r"[a-z0-9][a-z0-9 -]{0,79}", name):
        return name.replace(" ", "")
    return None


def destination(name):
    target = re.sub(r" (?:in|on) (?:the )?opera(?: ?g ?x)?(?: browser)?$", "", name)
    plain = re.sub(r"^(?:website|site) | (?:website|site|tab)$", "", target)
    explicit = plain != name
    if plain in OPEN_ONLY:
        return "https://" + OPEN_ONLY[plain]
    if plain in SITES:
        return "https://" + SITES[plain]
    if explicit and plain in TAB_ONLY:
        return "https://" + TAB_ONLY[plain]
    host = plain.replace(" dot ", ".")
    if (
        HOST.fullmatch(host)
        and not host.endswith(".exe")
        and SUFFIXES.privatesuffix(host)
    ):
        return "https://" + host
    if explicit:
        return label(plain)
