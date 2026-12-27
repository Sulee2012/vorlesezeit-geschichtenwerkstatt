import os
import requests
import streamlit as st


OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")


st.set_page_config(
    page_title="Vorlesezeit Geschichtenwerkstatt",
    page_icon="📖",
    layout="centered",
)


def build_prompt(
    title: str,
    age_range: str,
    length: str,
    tone: str,
    known_elements: str,
    wishes: str,
    avoid: str,
) -> str:
    """Erstellt eine sichere, klare Anweisung für den lokalen Textentwurf."""

    details = []

    if known_elements.strip():
        details.append(
            f"Gewünschte bekannte Motive oder Figuren: {known_elements.strip()}"
        )

    if wishes.strip():
        details.append(f"Zusätzliche Wünsche der Eltern: {wishes.strip()}")

    if avoid.strip():
        details.append(f"Bitte vermeiden: {avoid.strip()}")

    details_text = "\n".join(details) if details else "Keine weiteren Vorgaben."

    return f"""
Du bist eine einfühlsame Märchenerzählerin und schreibst einen neuen,
eigenständigen Märchentext für Kinder.

AUFGABE
Schreibe eine neue Märchenfassung mit dem Titel oder Ausgangsstoff:
„{title.strip()}“

ZIELGRUPPE
Kinder im Alter von {age_range}.

LÄNGE
{length}. Schreibe zusammenhängende, gut vorlesbare Prosa.

ERZÄHLTON
{tone}.

VORGABEN DER ELTERN
{details_text}

WICHTIGE REGELN
- Schreibe den Märchentext in eigenen, neuen Formulierungen.
- Übernimm keine Sätze aus modernen Büchern, Filmen oder anderen geschützten Fassungen.
- Verwende keine Figuren, Szenen oder Gestaltungselemente aus modernen Verfilmungen.
- Wenn der Ausgangsstoff ein bekanntes Volksmärchen ist, orientiere dich nur an den
  allgemeinen, traditionellen Motiven.
- Erzähle warm, verständlich und altersgerecht.
- Vermeide unnötig bedrohliche, grausame oder beschämende Szenen.
- Die Geschichte soll einen klaren Anfang, eine Entwicklung und ein stimmiges Ende haben.
- Baue keine Belehrung oder Erklärung außerhalb der Geschichte ein.
- Gib nur den fertigen Märchentext aus.
""".strip()


def generate_with_ollama(model: str, prompt: str) -> str:
    """Sendet den Prompt ausschließlich an den lokal laufenden Ollama-Dienst."""

    endpoint = f"{OLLAMA_URL.rstrip('/')}/api/generate"

    response = requests.post(
        endpoint,
        json={
            "model": model.strip(),
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.75,
                "num_predict": 3000,
            },
        },
        timeout=(5, 600),
    )

    response.raise_for_status()
    payload = response.json()
    text = payload.get("response", "").strip()

    if not text:
        raise ValueError("Das Modell hat keinen Text zurückgegeben.")

    return text


st.title("📖 Vorlesezeit Geschichtenwerkstatt")
st.write(
    "Erstelle einen Märchenentwurf, prüfe ihn und bearbeite ihn. "
    "Erst du entscheidest, ob er in die Vorlesezeit-App übernommen wird."
)

st.info(
    "Dieser Prototyp verwendet Ollama auf diesem Rechner. "
    "Die Eingaben werden an den lokalen Ollama-Dienst gesendet, nicht an einen "
    "externen KI-Anbieter. Das gilt nur, wenn Ollama tatsächlich lokal läuft."
)

with st.expander("Voraussetzung für die automatische Erstellung"):
    st.markdown(
        """
Ollama muss auf diesem Rechner installiert und gestartet sein. Zusätzlich muss
mindestens ein Sprachmodell heruntergeladen sein. Der voreingestellte Modellname
ist `llama3.1:8b`.

Wenn du ein anderes lokales Ollama-Modell verwendest, trage dessen genauen Namen
im Feld „Lokales Modell“ ein. Die Qualität und Geschwindigkeit hängen vom
Modell und deinem Rechner ab.
"""
    )

st.subheader("1. Märchenidee")

title = st.text_input(
    "Titel oder Märchenstoff",
    placeholder="Zum Beispiel Rotkäppchen oder Der Sterntaler",
    max_chars=120,
)

col1, col2 = st.columns(2)

with col1:
    age_range = st.selectbox(
        "Für welches Alter?",
        [
            "3 bis 4 Jahre",
            "4 bis 6 Jahre",
            "6 bis 8 Jahre",
            "8 bis 10 Jahre",
        ],
        index=1,
    )

with col2:
    length = st.selectbox(
        "Gewünschte Länge",
        [
            "kurz, etwa 3 bis 5 Minuten",
            "mittel, etwa 6 bis 8 Minuten",
            "lang, etwa 10 bis 12 Minuten",
        ],
        index=1,
    )

tone = st.selectbox(
    "Erzählton",
    [
        "warm, ruhig und geborgen",
        "abenteuerlich, aber nicht zu aufregend",
        "humorvoll und leicht",
        "poetisch und fantasievoll",
        "spannend mit gutem, beruhigendem Ende",
    ],
)

known_elements = st.text_input(
    "Welche traditionellen Motive sollen vorkommen?",
    placeholder="Zum Beispiel ein roter Umhang und ein Wald",
    max_chars=300,
)

wishes = st.text_area(
    "Was soll in dieser neuen Fassung anders oder besonders sein?",
    placeholder=(
        "Zum Beispiel soll die Hauptfigur selbst eine kluge Lösung finden."
    ),
    max_chars=1000,
    height=100,
)

avoid = st.text_area(
    "Gibt es etwas, das vermieden werden soll?",
    placeholder="Zum Beispiel starke Angst, Gewalt oder ein trauriges Ende",
    max_chars=500,
    height=80,
)

st.subheader("2. Lokale Erstellung")

model_name = st.text_input(
    "Lokales Modell",
    value=DEFAULT_MODEL,
    help=(
        "Der Name muss zu einem Modell passen, das bereits mit Ollama "
        "heruntergeladen wurde."
    ),
)

if st.button("Märchenentwurf erstellen", type="primary"):
    if not title.strip():
        st.warning("Bitte gib zuerst einen Titel oder Märchenstoff ein.")
    elif not model_name.strip():
        st.warning("Bitte gib den Namen eines lokalen Ollama-Modells ein.")
    else:
        prompt = build_prompt(
            title=title,
            age_range=age_range,
            length=length,
            tone=tone,
            known_elements=known_elements,
            wishes=wishes,
            avoid=avoid,
        )

        with st.spinner(
            "Das lokale Modell schreibt den Entwurf. "
            "Beim ersten Start kann es länger dauern."
        ):
            try:
                generated_text = generate_with_ollama(model_name, prompt)
                st.session_state["story_draft"] = generated_text
                st.session_state["story_title"] = title.strip()
                st.success("Der Entwurf ist da. Bitte lies ihn vollständig durch.")
            except requests.exceptions.ConnectionError:
                st.error(
                    "Ollama wurde unter "
                    f"`{OLLAMA_URL}` nicht gefunden. "
                    "Prüfe, ob Ollama installiert und gestartet ist."
                )
            except requests.exceptions.Timeout:
                st.error(
                    "Das Modell hat zu lange gebraucht. "
                    "Versuche es mit einem kürzeren Text oder einem kleineren Modell."
                )
            except requests.exceptions.HTTPError as error:
                detail = ""
                if error.response is not None:
                    detail = error.response.text[:500]

                st.error(
                    "Ollama hat die Anfrage abgelehnt. "
                    "Prüfe, ob das Modell genau so installiert ist, "
                    "wie es im Feld angegeben ist."
                )
                if detail:
                    st.code(detail)
            except (ValueError, requests.exceptions.RequestException) as error:
                st.error(f"Der Entwurf konnte nicht erstellt werden: {error}")
            except Exception as error:
                st.error(
                    "Unerwarteter Fehler. "
                    "Notiere die Meldung, damit wir sie gemeinsam prüfen können."
                )
                st.code(str(error))


if "story_draft" in st.session_state:
    st.subheader("3. Prüfen und bearbeiten")

    st.warning(
        "Der Text ist ein KI-Entwurf und noch nicht freigegeben. "
        "Prüfe Inhalt, Altersangemessenheit, Sprache und Ende selbst."
    )

    edited_story = st.text_area(
        "Märchentext",
        value=st.session_state["story_draft"],
        height=500,
        key="edited_story",
    )

    st.caption(
        f"Zeichen im aktuellen Text: {len(edited_story)}"
    )

    safe_title = (
        st.session_state.get("story_title", "maerchen")
        .strip()
        .replace(" ", "_")
    )
    safe_title = "".join(
        character
        for character in safe_title
        if character.isalnum() or character in ("_", "-")
    )
    if not safe_title:
        safe_title = "maerchen"

    st.download_button(
        label="Geprüften Text als TXT herunterladen",
        data=edited_story,
        file_name=f"{safe_title}.txt",
        mime="text/plain",
    )

    st.caption(
        "Der Download speichert nur die von dir bearbeitete Textfassung. "
        "Er fügt sie nicht automatisch in die Vorlesezeit-App ein."
    )

with st.expander("Was diese erste Version noch nicht macht"):
    st.markdown(
        """
- Sie veröffentlicht keine Geschichte automatisch.
- Sie überträgt keinen Text in die bestehende Vorlesezeit-App.
- Sie erzeugt keine Stimme und keine MP3.
- Sie ist noch nicht für den öffentlichen Betrieb auf Streamlit Hosting eingerichtet.
- Die KI kann Fehler machen. Eltern prüfen den vollständigen Text vor der Nutzung.
"""
    )

