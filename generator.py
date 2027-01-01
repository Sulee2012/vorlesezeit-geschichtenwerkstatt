# -*- coding: utf-8 -*-
"""Prompt, Modellanfrage und TXT-Ausgabe."""
import os
import re
import unicodedata
from datetime import date

import requests
import streamlit as st

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
]
MAX_OUTPUT_TOKENS = 4500   # Obergrenze, kein Ziel
TIMEOUT = 90

LENGTH_HINTS = {
    "So lang, wie die Geschichte es braucht": (
        "Wähle die Länge so, wie ein Autor es für dieses Märchen tun würde. "
        "Erzähle jede wichtige Szene der Vorlage aus, ohne zu kürzen oder zu strecken."
    ),
    "Eher knapp": "Erzähle kompakt, aber vollständig. Keine Szene der Vorlage darf fehlen.",
    "Eher ausführlich": "Erzähle ausführlich und lasse die Szenen atmen, ohne neue Handlung zu erfinden.",
}


class ProviderError(Exception):
    def __init__(self, message: str, fatal: bool = False):
        super().__init__(message)
        self.fatal = fatal


def read_secret(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name, "")
        if value:
            return str(value).strip()
    except Exception:
        pass
    return os.getenv(name, default).strip()


def base_url() -> str:
    return read_secret("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def build_prompt(title: str, region: str, source_text: str, source_is_english: bool,
                 length_label: str, wishes: str) -> str:
    src = ""
    if source_text.strip():
        lang = "englischer" if source_is_english else "deutscher"
        src = f"""
VORLAGE ({lang} gemeinfreier Text, Grundlage der Handlung)
{source_text.strip()}
"""
    wish = f"\nZUSÄTZLICHER WUNSCH\n{wishes.strip()}\n" if wishes.strip() else ""
    source_rules = (
        "- Bleibe bei Figuren, Reihenfolge der Ereignisse und Ausgang der Vorlage. "
        "Erfinde keine neuen Figuren, Helfer oder Nebenhandlungen.\n"
        "- Schreibe den Text vollständig in eigenen Worten auf Deutsch neu."
        if src else
        "- Es gibt keine Vorlage. Erzähle nur die allgemein bekannte Grundhandlung "
        "und erfinde nichts dazu, was du nicht sicher kennst."
    )
    return f"""
Du bist eine Autorin und schreibst ein Märchen zum Vorlesen auf Deutsch.

MÄRCHEN
{title.strip()} ({region})

LÄNGE
{LENGTH_HINTS[length_label]}
{src}{wish}
REGELN
{source_rules}
- Behalte Namen, Schauplatz und kulturelle Besonderheiten bei. Übertrage sie nicht auf europäische Motive.
- Übernimm keine Figuren, Namen oder Szenen aus Filmen, Anime, Manga oder modernen Büchern.
- Schreibe wie eine Autorin: lebendig, stimmungsvoll, mit eigener Erzählstimme.
- Die Anpassung an das Alter der Kinder erfolgt später in einer anderen App. Glätte, kürze oder entschärfe deshalb nichts.
- Ist die Vorlage kein Märchen, keine Sage und keine Volkserzählung (zum Beispiel ein Brief, eine Nachricht, ein politischer oder wissenschaftlicher Text), schreibe ausschließlich das Wort KEINE_MÄRCHENVORLAGE.
- Gib nur den Märchentext aus, mit einer Titelzeile, ohne Vorwort und ohne Hinweise.
""".strip()


def build_outline_prompt(title: str, region: str) -> str:
    return f"""
Fasse die überlieferte Handlung des Märchens "{title.strip()}" ({region}) in 8 bis 12 nummerierten Punkten zusammen.
Schreibe nur auf, was du sicher über die traditionelle Überlieferung weißt.
Nimm keine Figuren, Namen oder Szenen aus Filmen, Anime oder modernen Büchern auf.
Erfinde nichts dazu. Wenn du die Geschichte nicht sicher kennst, schreibe nur das Wort UNBEKANNT.
Gib nur die nummerierte Liste aus.
""".strip()


def call_model(api_key: str, model: str, prompt: str) -> tuple[str, bool]:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Du bist eine sorgfältige deutschsprachige Märchenerzählerin."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
        "max_tokens": MAX_OUTPUT_TOKENS,
    }
    if model.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"
    try:
        resp = requests.post(
            f"{base_url()}/chat/completions", json=payload, timeout=TIMEOUT,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        )
    except requests.exceptions.Timeout as exc:
        raise ProviderError("Zeitüberschreitung beim KI-Dienst.") from exc
    except requests.exceptions.RequestException as exc:
        raise ProviderError("KI-Dienst nicht erreichbar.") from exc

    if resp.status_code == 401:
        raise ProviderError("Der API-Key wurde abgelehnt.", fatal=True)
    if resp.status_code in (413, 429):
        raise ProviderError("Limit des KI-Anbieters erreicht (Anfragen oder Tokens).")
    if resp.status_code != 200:
        raise ProviderError(f"HTTP {resp.status_code}: {resp.text[:200]}".replace("\n", " "))

    try:
        choice = resp.json()["choices"][0]
        text = (choice["message"].get("content") or "").strip()
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ProviderError("Unerwartetes Antwortformat.") from exc

    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not text:
        raise ProviderError("Das Modell hat keinen Text geliefert.")
    return text, choice.get("finish_reason") == "length"


def generate(api_key: str, preferred: str, prompt: str) -> tuple[str, str, bool]:
    order = [preferred] + [m for m in MODELS if m != preferred]
    errors = []
    for model in order:
        try:
            text, truncated = call_model(api_key, model, prompt)
            return text, model, truncated
        except ProviderError as exc:
            errors.append(f"{model}: {exc}")
            if exc.fatal:
                break
    raise ProviderError("Kein Modell konnte die Geschichte erstellen.\n\n" + "\n".join(errors))


def safe_filename(title: str) -> str:
    table = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}
    for k, v in table.items():
        title = title.replace(k, v)
    title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    title = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_")
    return title or "maerchen"


def make_txt(title: str, region: str, origin: str, source_label: str,
             model: str, body: str, has_source: bool) -> str:
    head = [
        f"TITEL: {title}",
        f"REGION: {region}",
        f"HERKUNFT: {origin}",
        f"QUELLE: {source_label if has_source else 'ohne Vorlage (aus dem Gedächtnis der KI)'}",
        f"MODELL: {model}",
        f"DATUM: {date.today().isoformat()}",
        "STATUS: KI-Entwurf, noch nicht geprüft",
    ]
    return "\n".join(head) + "\n-----\n" + body.strip() + "\n"
