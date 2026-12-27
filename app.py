# -*- coding: utf-8 -*-
"""
Vorlesezeit Geschichtenwerkstatt

Eigenständige Streamlit-App für Eltern.
Erstellt Märchenentwürfe zu bekannten traditionellen Märchenstoffen.
Eltern prüfen und bearbeiten den Entwurf, bevor sie ihn übernehmen.

KI-Zugang
- Betreiber-Key aus Streamlit Secrets oder Umgebungsvariable.
- Optionaler persönlicher Groq-Key, nur in der aktuellen Sitzung.
- Demo-Limit aktuell 3 erfolgreiche Erstellungen pro Sitzung.
- Das ist kein dauerhaftes Tageslimit.

Datenschutz
- Die Generierungsanfrage geht an den Streamlit-Server und Groq.
- Der persönliche API-Key wird vom App-Code nicht auf Datei gespeichert.
- Vor einer öffentlichen Nutzung müssen Hosting-Logs und Anbieterbedingungen
  separat geprüft werden.
"""

import os
import re
import time

import requests
import streamlit as st


# ---------------------------------------------------------------------------
# Grundkonfiguration
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Vorlesezeit Geschichtenwerkstatt",
    page_icon="📖",
    layout="centered",
)

APP_TITLE = "Vorlesezeit Geschichtenwerkstatt"
DEMO_LIMIT = 3

# Diese Modellnamen stammen aus deiner bereitgestellten Swiss-CV-Match-Datei.
# Die Geschichtenwerkstatt bleibt ein eigenständiges Projekt.
MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "allam-2-7b",
]

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"


# ---------------------------------------------------------------------------
# Secrets und API-Konfiguration
# ---------------------------------------------------------------------------

def read_secret(name: str, default: str = "") -> str:
    """Liest zuerst Streamlit Secrets, danach Umgebungsvariablen."""
    try:
        value = st.secrets.get(name, "")
        if value:
            return str(value).strip()
    except Exception:
        # Lokal kann st.secrets fehlen. Dann Umgebungsvariable verwenden.
        pass

    return os.getenv(name, default).strip()


OPERATOR_API_KEY = read_secret("GROQ_API_KEY")
BASE_URL = read_secret("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def get_user_key() -> str:
    """Der optionale Nutzer-Key bleibt in der Streamlit-Sitzung."""
    return (st.session_state.get("user_api_key") or "").strip()


def get_active_key() -> str:
    """Ein eingegebener persönlicher Key hat Vorrang vor dem Demo-Key."""
    return get_user_key() or OPERATOR_API_KEY


def using_demo_key() -> bool:
    return bool(OPERATOR_API_KEY) and not bool(get_user_key())


# ---------------------------------------------------------------------------
# Story-Prompt
# ---------------------------------------------------------------------------

def build_story_prompt(
    title: str,
    age_range: str,
    length_label: str,
    tone: str,
    preserve: str,
    new_ideas: str,
    avoid: str,
) -> str:
    """Baut eine Anweisung für einen eigenständigen Märchenentwurf."""

    optional_details = []

    if preserve.strip():
        optional_details.append(
            f"Traditionelle Motive, die erkennbar bleiben sollen: "
            f"{preserve.strip()}"
        )

    if new_ideas.strip():
        optional_details.append(
            f"Neue Wünsche für diese Variante: {new_ideas.strip()}"
        )

    if avoid.strip():
        optional_details.append(
            f"Bitte vermeiden: {avoid.strip()}"
        )

    details = (
        "\n".join(f"- {item}" for item in optional_details)
        if optional_details
        else "- Keine zusätzlichen Vorgaben."
    )

    return f"""
Du schreibst einen eigenständigen, warmherzigen Märchentext für Kinder.
Der Text ist ein Entwurf für Erwachsene zur Prüfung, nicht automatisch
eine freigegebene Geschichte.

MÄRCHENSTOFF ODER TITEL
{title.strip()}

ZIELALTER
{age_range}

GEWÜNSCHTE LÄNGE
{length_label}

ERZÄHLTON
{tone}

VORGABEN
{details}

REGELN
- Schreibe den Märchentext vollständig neu und in eigenen Formulierungen.
- Bei einem traditionellen Volksmärchen darf die allgemein bekannte
  Grundhandlung erkennbar bleiben.
- Kopiere keine Formulierungen aus modernen Büchern, Filmen oder anderen
  geschützten Fassungen.
- Verwende keine eigens für moderne Verfilmungen erfundenen Figuren,
  Szenen, Dialoge oder Gestaltungselemente.
- Erzähle altersgerecht, verständlich und gut zum Vorlesen.
- Vermeide unnötig grausame, beschämende oder stark beängstigende Inhalte.
- Gib der Hauptfigur eine nachvollziehbare Entwicklung und ein stimmiges Ende.
- Erfinde keine Behauptung, der Text stamme aus einer historischen Quelle.
- Gib nur den Märchentext aus, ohne Vorwort, Analyse oder Hinweise an Erwachsene.
""".strip()


# ---------------------------------------------------------------------------
# Groq-kompatible Chat-Anfrage
# ---------------------------------------------------------------------------

class ProviderError(Exception):
    """Verständlicher Fehler bei der Modellanfrage."""


def call_model(
    api_key: str,
    model: str,
    prompt: str,
    max_tokens: int,
) -> str:
    """Sendet eine Anfrage an den konfigurierten OpenAI-kompatiblen Endpunkt."""

    endpoint = f"{BASE_URL}/chat/completions"

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Du bist eine sorgfältige deutschsprachige "
                    "Märchenerzählerin. Folge den Vorgaben der Anfrage."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        "temperature": 0.75,
        "max_tokens": max_tokens,
    }

    try:
        response = requests.post(
            endpoint,
            json=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=180,
        )
    except requests.exceptions.Timeout as exc:
        raise ProviderError(
            "Der KI-Dienst hat zu lange gebraucht. "
            "Versuche es später oder wähle eine kürzere Geschichte."
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise ProviderError(
            "Der KI-Dienst konnte nicht erreicht werden. "
            "Prüfe die Verbindung und den konfigurierten Endpunkt."
        ) from exc

    if response.status_code == 401:
        raise ProviderError(
            "Der API-Key wurde abgelehnt. Prüfe deinen persönlichen Key "
            "oder den Betreiber-Key in Streamlit Secrets."
        )

    if response.status_code == 429:
        raise ProviderError(
            "Das Nutzungslimit des KI-Anbieters ist gerade erreicht. "
            "Warte etwas oder verwende einen eigenen API-Key."
        )

    if response.status_code != 200:
        # Antworttext bewusst begrenzen. Keine Request-Header oder Keys ausgeben.
        detail = response.text[:250].replace("\n", " ")
        raise ProviderError(
            f"Der KI-Dienst meldet HTTP {response.status_code}. {detail}"
        )

    try:
        data = response.json()
        text = data["choices"][0]["message"]["content"].strip()
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ProviderError(
            "Die Antwort des KI-Dienstes hatte ein unerwartetes Format."
        ) from exc

    if not text:
        raise ProviderError("Das Modell hat keinen Märchentext zurückgegeben.")

    return text


def generate_story(prompt: str, max_tokens: int) -> tuple[str, str]:
    """
    Versucht das bevorzugte Modell und danach die übrigen Fallback-Modelle.
    Das Demo-Limit zählt erfolgreiche Erstellungen pro Sitzung.
    """

    api_key = get_active_key()

    if not api_key:
        raise ProviderError(
            "Es ist kein Betreiber-Key eingerichtet. "
            "Hinterlege GROQ_API_KEY in Streamlit Secrets oder gib unten "
            "einen eigenen API-Key ein."
        )

    preferred = st.session_state.get("selected_model", MODELS[0])
    model_order = [preferred] + [model for model in MODELS if model != preferred]
    errors = []

    for model in model_order:
        try:
            text = call_model(api_key, model, prompt, max_tokens)
            return text, model
        except ProviderError as exc:
            message = str(exc)
            errors.append(f"{model}: {message}")

            # Bei ungültigem Key oder Provider-Limit ist Modellwechsel
            # normalerweise keine Lösung.
            if "API-Key wurde abgelehnt" in message:
                break
            if "Nutzungslimit" in message:
                break

    raise ProviderError(
        "Es konnte kein Modell den Entwurf erstellen.\n\n"
        + "\n".join(errors)
    )


# ---------------------------------------------------------------------------
# Seitenelemente und Transparenz
# ---------------------------------------------------------------------------

st.title("📖 Vorlesezeit Geschichtenwerkstatt")
st.write(
    "Hier entsteht ein Märchenentwurf für Erwachsene. "
    "Du prüfst und bearbeitest ihn, bevor du entscheidest, ob er "
    "in die Vorlesezeit-App übernommen wird."
)

with st.expander("Datenschutz und KI-Verarbeitung", expanded=True):
    st.markdown(
        """
Wenn du einen Entwurf erstellen lässt, werden Märchentitel, Altersangabe,
Erzählwünsche und eventuelle zusätzliche Vorgaben über den App-Server an den
eingestellten KI-Dienst gesendet. Bitte gib keine Namen, Adressen oder anderen
persönlichen Angaben über Kinder ein.

Ein persönlicher API-Key wird vom App-Code nicht in eine Datei geschrieben.
Er wird für die Dauer der Sitzung im Arbeitsspeicher der Streamlit-App gehalten
und für die Anfrage an den KI-Dienst verwendet. Der Hosting-Anbieter kann
technische Zugriffsdaten erfassen. Die Bedingungen des KI-Anbieters gelten
zusätzlich.

Das spätere Vorlesen einer bereits gespeicherten Geschichte in der separaten
Vorlesezeit-App ist davon getrennt.
"""
    )


# ---------------------------------------------------------------------------
# Sidebar. Modell und persönlicher API-Key
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Einstellungen")

    st.selectbox(
        "Bevorzugtes Modell",
        MODELS,
        key="selected_model",
        help="Bei technischen Fehlern versucht die App weitere Modelle aus der Liste.",
    )

    if OPERATOR_API_KEY:
        st.success("Demo-Zugang ist eingerichtet.")
    else:
        st.warning(
            "Kein Demo-Zugang eingerichtet. "
            "Ein eigener API-Key kann verwendet werden."
        )

    st.divider()
    st.subheader("Eigener API-Key")

    st.caption(
        "Optional. Der eigene Key wird nur in dieser App-Sitzung verwendet. "
        "Schliesst du die Sitzung, musst du ihn beim nächsten Besuch erneut eingeben."
    )

    st.text_input(
        "API-Key",
        type="password",
        key="user_api_key",
        placeholder="Key hier einfügen",
        help="Der Key wird nicht im Quellcode oder in einer Datei gespeichert.",
    )

    if get_user_key():
        st.success("Eigener Key ist für diese Sitzung eingetragen.")
    elif OPERATOR_API_KEY:
        used = st.session_state.get("successful_demo_calls", 0)
        remaining = max(0, DEMO_LIMIT - used)
        st.caption(
            f"Demo-Kontingent: {remaining} von {DEMO_LIMIT} "
            "erfolgreichen Entwürfen in dieser Sitzung übrig."
        )
        st.caption(
            "Hinweis. Das ist ein Sitzungslimit, kein verlässliches "
            "Kalendertagslimit."
        )


# ---------------------------------------------------------------------------
# Eingabeformular
# ---------------------------------------------------------------------------

st.subheader("1. Märchenidee eingeben")

with st.form("story_form"):
    title = st.text_input(
        "Titel oder traditioneller Märchenstoff",
        placeholder="Zum Beispiel Rotkäppchen oder Sterntaler",
        max_chars=120,
    )

    age_range = st.selectbox(
        "Alter der Kinder",
        [
            "3 bis 4 Jahre",
            "4 bis 6 Jahre",
            "6 bis 8 Jahre",
            "8 bis 10 Jahre",
        ],
        index=1,
    )

    length_choice = st.selectbox(
        "Gewünschte Länge",
        [
            "Kurz, etwa 3 bis 5 Minuten",
            "Mittel, etwa 6 bis 8 Minuten",
            "Lang, etwa 10 bis 12 Minuten",
        ],
        index=1,
    )

    length_tokens = {
        "Kurz, etwa 3 bis 5 Minuten": 1800,
        "Mittel, etwa 6 bis 8 Minuten": 3000,
        "Lang, etwa 10 bis 12 Minuten": 4500,
    }

    tone = st.selectbox(
        "Erzählton",
        [
            "Warm, ruhig und geborgen",
            "Abenteuerlich, aber nicht zu aufregend",
            "Humorvoll und leicht",
            "Poetisch und fantasievoll",
            "Spannend mit einem beruhigenden Ende",
        ],
    )

    preserve = st.text_input(
        "Welche bekannten Motive sollen erkennbar bleiben?",
        placeholder="Zum Beispiel Wald, Grossmutter und roter Umhang",
        max_chars=300,
    )

    new_ideas = st.text_area(
        "Was soll in dieser Variante neu oder anders sein?",
        placeholder="Zum Beispiel löst die Hauptfigur das Problem selbst.",
        max_chars=800,
        height=100,
    )

    avoid = st.text_area(
        "Was soll vermieden werden?",
        placeholder="Zum Beispiel sehr beängstigende Szenen oder ein trauriges Ende",
        max_chars=500,
        height=80,
    )

    submitted = st.form_submit_button(
        "Märchenentwurf erstellen",
        type="primary",
    )


# ---------------------------------------------------------------------------
# Entwurf erstellen
# ---------------------------------------------------------------------------

if submitted:
    if not title.strip():
        st.warning("Gib bitte zuerst einen Titel oder Märchenstoff ein.")
    elif not get_active_key():
        st.error(
            "Für die Erstellung fehlt ein KI-Zugang. "
            "Es gibt weder einen Demo-Key in den Secrets noch einen "
            "eingegebenen persönlichen Key."
        )
    elif using_demo_key() and st.session_state.get(
        "successful_demo_calls", 0
    ) >= DEMO_LIMIT:
        st.error(
            f"Das Demo-Limit von {DEMO_LIMIT} erfolgreichen Erstellungen "
            "für diese Sitzung ist erreicht. Du kannst einen eigenen "
            "API-Key eingeben oder es später in einer neuen Sitzung erneut versuchen."
        )
    else:
        prompt = build_story_prompt(
            title=title,
            age_range=age_range,
            length_label=length_choice,
            tone=tone,
            preserve=preserve,
            new_ideas=new_ideas,
            avoid=avoid,
        )

        with st.spinner(
            "Der Entwurf wird erstellt. Das kann je nach Modell etwas dauern."
        ):
            try:
                generated_text, used_model = generate_story(
                    prompt=prompt,
                    max_tokens=length_tokens[length_choice],
                )

                st.session_state["story_draft"] = generated_text
                st.session_state["story_title"] = title.strip()
                st.session_state["story_model"] = used_model

                if using_demo_key():
                    st.session_state["successful_demo_calls"] = (
                        st.session_state.get("successful_demo_calls", 0) + 1
                    )

                st.success(f"Entwurf erstellt mit {used_model}.")
            except ProviderError as exc:
                st.error(str(exc))


# ---------------------------------------------------------------------------
# Prüfen, bearbeiten und herunterladen
# ---------------------------------------------------------------------------

if st.session_state.get("story_draft"):
    st.subheader("2. Entwurf prüfen und bearbeiten")

    st.warning(
        "Das ist ein KI-Entwurf, noch keine freigegebene Kindergeschichte. "
        "Bitte lies den vollständigen Text durch und bearbeite ihn bei Bedarf."
    )

    story_title = st.session_state.get("story_title", "maerchen")
    edited_story = st.text_area(
        "Märchentext",
        value=st.session_state["story_draft"],
        height=520,
        key="edited_story",
    )

    st.caption(
        f"{len(edited_story)} Zeichen. "
        f"Erstellt mit {st.session_state.get('story_model', 'unbekannt')}."
    )

    safe_filename = re.sub(r"[^A-Za-z0-9_-]+", "_", story_title).strip("_")
    if not safe_filename:
        safe_filename = "maerchen"

    st.download_button(
        "Bearbeiteten Text als TXT herunterladen",
        data=edited_story,
        file_name=f"{safe_filename}.txt",
        mime="text/plain; charset=utf-8",
    )

    st.caption(
        "Der Download übernimmt die Geschichte nicht automatisch in die "
        "Vorlesezeit-App. Du entscheidest selbst, wann und wo du sie einfügst."
    )


with st.expander("Was dieser Prototyp noch nicht macht"):
    st.markdown(
        """
- Er gibt Geschichten nicht automatisch für Kinder frei.
- Er veröffentlicht oder speichert Geschichten nicht automatisch im Repository.
- Er erzeugt keine Stimme und keine MP3.
- Er fügt keine Texte in die separate Vorlesezeit-App ein.
- Das Demo-Limit ist momentan pro Sitzung, nicht pro Tag.
"""
    )
