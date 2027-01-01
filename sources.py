# -*- coding: utf-8 -*-
"""Quellen: Wikisource (de, en, it, cs, zh), Project Gutenberg (über Gutendex) und Bilder von Webseiten."""
import io
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse


import requests
import streamlit as st


WIKISOURCE_APIS = {
    "de": "https://de.wikisource.org/w/api.php",
    "en": "https://en.wikisource.org/w/api.php",
    "it": "https://it.wikisource.org/w/api.php",
    "cs": "https://cs.wikisource.org/w/api.php",
    "zh": "https://zh.wikisource.org/w/api.php",
}
GUTENDEX = "https://gutendex.com/books"
HEADERS = {"User-Agent": "Vorlesezeit-Geschichtenwerkstatt/1.0 (privates Projekt)"}
MAX_SOURCE_CHARS = 9000  # hält Anfrage unter dem Token-Minutenlimit
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_SLICE_HEIGHT = 1600   # Höhe eines Ausschnitts in Pixeln
MAX_SLICE_WIDTH = 1000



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



def _public_url(url: str) -> bool:
    """Nur http(s) und keine Adressen im eigenen Netz."""
    parts = urlparse(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        for info in socket.getaddrinfo(parts.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
    except (socket.gaierror, ValueError):
        return False
    return True



def fetch_page_images(url: str, limit: int = 30) -> tuple[list[tuple[str, bytes]], str]:
    """Lädt ein Bild oder die Bilder einer Seite. Nichts wird gespeichert. Gibt (Bilder, Hinweis) zurück."""
    url = url.strip()
    if not _public_url(url):
        return [], "Diese Adresse ist nicht zulässig."
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
    except requests.RequestException:
        return [], "Die Seite konnte nicht geladen werden."
    ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype.startswith("image/"):
        if len(r.content) > MAX_IMAGE_BYTES:
            return [], "Das Bild ist größer als 4 MB."
        return [(ctype, r.content)], ""
    found = re.findall(r'<img[^>]+?(?:data-src|data-original|src)=["\']([^"\']+)["\']', r.text, flags=re.I)
    seen, images, skipped = set(), [], 0
    for raw in found:
        img_url = urljoin(url, raw)
        if img_url in seen or not re.search(r"\.(jpe?g|png|webp)(\?|$)", img_url, flags=re.I):
            continue
        seen.add(img_url)
        if not _public_url(img_url):
            continue
        try:
            resp = requests.get(img_url, headers=HEADERS, timeout=20)
        except requests.RequestException:
            continue
        mime = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        if not mime.startswith("image/"):
            continue
        if len(resp.content) > MAX_IMAGE_BYTES:
            skipped += 1
            continue
        if len(resp.content) < 20000:  # Symbole und Logos
            continue
        images.append((mime, resp.content))
        if len(images) >= limit:
            break
    if not images:
        return [], ("Auf dieser Seite wurden keine Bilder gefunden. Viele Seiten laden ihre Bilder erst per Skript "
                    "nach. Speichere die Seiten dann als Bilder und lade sie hoch.")
    return images, (f"{skipped} Bild(er) waren größer als 4 MB und wurden übersprungen." if skipped else "")



def slice_long_image(mime: str, data: bytes, max_h: int = MAX_SLICE_HEIGHT,
                     max_w: int = MAX_SLICE_WIDTH) -> list[tuple[str, bytes]]:
    """Zerschneidet lange Streifen (Webtoons) an leeren Zeilen zwischen den Bildern in Ausschnitte."""
    try:
        from PIL import Image
        import numpy as np
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        return [(mime, data)]
    img = img.convert("RGB")
    w, h = img.size
    resized = False
    if w > max_w:
        img = img.resize((max_w, max(1, int(h * max_w / w))))
        w, h = img.size
        resized = True
    if h <= int(max_h * 1.25) and not resized and len(data) <= MAX_IMAGE_BYTES:
        return [(mime, data)]

    row_std = np.asarray(img.convert("L"), dtype=np.float32).std(axis=1)

    def encode(part) -> tuple[str, bytes]:
        buf = io.BytesIO()
        part.save(buf, format="JPEG", quality=85)
        return "image/jpeg", buf.getvalue()

    pieces, top = [], 0
    while h - top > int(max_h * 1.25):
        target = top + max_h
        lo = max(top + max_h // 2, target - 400)
        hi = min(h - 1, target + 200)
        cut = lo + int(np.argmin(row_std[lo:hi + 1]))  # ruhigste Zeile = Lücke zwischen zwei Bildern
        pieces.append(encode(img.crop((0, top, w, cut))))
        top = cut
    pieces.append(encode(img.crop((0, top, w, h))))
    return pieces