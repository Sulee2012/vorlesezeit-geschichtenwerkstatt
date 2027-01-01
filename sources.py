# -*- coding: utf-8 -*-
"""Quellen: Wikisource (deutsch) und Project Gutenberg (über Gutendex)."""
import re

import requests
import streamlit as st

WIKISOURCE_APIS = {
    "de": "https://de.wikisource.org/w/api.php",
    "en": "https://en.wikisource.org/w/api.php",
}
GUTENDEX = "https://gutendex.com/books"
HEADERS = {"User-Agent": "Vorlesezeit-Geschichtenwerkstatt/1.0 (privates Projekt)"}
MAX_SOURCE_CHARS = 9000  # hält Anfrage unter dem Token-Minutenlimit


def _cut(text: str, limit: int = MAX_SOURCE_CHARS) -> tuple[str, bool]:
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) <= limit:
        return text, False
    part = text[:limit]
    idx = part.rfind("\n\n")
    if idx > limit * 0.6:
        part = part[:idx]
    return part.strip(), True


@st.cache_data(ttl=86400, show_spinner=False)
def search_versions(query: str, lang: str = "de", limit: int = 8) -> list[dict]:
    """Gibt Wikisource-Treffer zurück: [{'title': ..., 'snippet': ...}]."""
    try:
        r = requests.get(
            WIKISOURCE_APIS[lang], headers=HEADERS, timeout=15,
            params={"action": "query", "list": "search", "format": "json",
                    "srsearch": query, "srlimit": limit,
                    "srnamespace": "0|114" if lang == "en" else "0"},
        )
        hits = r.json().get("query", {}).get("search", [])
    except (requests.RequestException, ValueError):
        return []
    out = []
    for h in hits:
        snippet = re.sub(r"<[^>]+>", "", h.get("snippet", ""))
        out.append({"title": h.get("title", ""), "snippet": snippet})
    return out


def filter_hits(hits: list[dict], query: str, strict: bool = False) -> list[dict]:
    """Treffer mit Wörtern der Suche im Titel zuerst, Übersetzungen vor anderen Seiten."""
    words = [w.lower() for w in re.findall(r"\w{4,}", query)]
    good = [h for h in hits if any(w in h["title"].lower() for w in words)]
    good.sort(key=lambda h: 0 if h["title"].startswith("Translation:") else 1)
    if strict:
        return good
    return good + [h for h in hits if h not in good]


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_wikisource(page_title: str, lang: str = "de") -> tuple[str, bool]:
    api = WIKISOURCE_APIS[lang]
    text = ""
    try:
        r = requests.get(api, headers=HEADERS, timeout=20,
                         params={"action": "query", "prop": "extracts", "explaintext": 1,
                                 "titles": page_title, "format": "json"})
        pages = r.json().get("query", {}).get("pages", {})
        text = next(iter(pages.values())).get("extract", "") or ""
        if not text.strip():
            r = requests.get(api, headers=HEADERS, timeout=20,
                             params={"action": "parse", "page": page_title, "prop": "text",
                                     "format": "json", "disableeditsection": 1})
            html = r.json().get("parse", {}).get("text", {}).get("*", "")
            html = re.sub(r"(?s)<(script|style|table).*?</\1>", "", html)
            html = re.sub(r"</(p|div|li|h\d)>", "\n\n", html)
            text = re.sub(r"<[^>]+>", "", html)
            text = re.sub(r"&#?\w+;", " ", text)
    except (requests.RequestException, ValueError, StopIteration):
        return "", False
    return _cut(text)


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_gutenberg(book_ref: str, heading: str) -> tuple[str, bool]:
    """book_ref: Gutenberg-Nummer (z. B. "4018") oder Suchbegriff."""
    try:
        if str(book_ref).isdigit():
            r = requests.get(f"{GUTENDEX}/{book_ref}", headers=HEADERS, timeout=20)
            book_meta = r.json()
        else:
            r = requests.get(GUTENDEX, headers=HEADERS, timeout=20,
                             params={"search": book_ref, "copyright": "false"})
            results = r.json().get("results", [])
            if not results:
                return "", False
            book_meta = results[0]
        formats = book_meta.get("formats", {})
        url = next((u for k, u in formats.items()
                    if k.startswith("text/plain") and not u.endswith(".zip")), "")
        if not url:
            return "", False
        book = requests.get(url, headers=HEADERS, timeout=30)
        book.encoding = "utf-8"
        text = book.text
    except (requests.RequestException, ValueError):
        return "", False

    lines = text.splitlines(keepends=True)
    needle = heading.lower()
    positions, pos = [], 0
    for line in lines:
        stripped = line.strip()
        if stripped and len(stripped) < 120 and needle in stripped.lower():
            positions.append(pos)
        pos += len(line)
    if not positions:
        return "", False
    start = positions[1] if len(positions) > 1 else positions[0]  # erstes Vorkommen = Inhaltsverzeichnis
    return _cut(text[start:])
