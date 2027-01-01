# -*- coding: utf-8 -*-
"""Vorlesezeit Geschichtenwerkstatt: Bibliothek und Märchen-Generator."""
import json
from pathlib import Path

import streamlit as st

import generator as gen
import sources as src

st.set_page_config(page_title="Vorlesezeit Geschichtenwerkstatt", page_icon="📖", layout="centered")

ROOT = Path(__file__).parent
STORIES_DIR = ROOT / "stories"
DEMO_LIMIT = 3
REGIONS = ["Europa", "Japan", "China", "Andere Länder"]

OPERATOR_KEY = gen.read_secret("GROQ_API_KEY")


def user_key() -> str:
    return (st.session_state.get("user_api_key") or "").strip()


def active_key() -> str:
    return user_key() or OPERATOR_KEY


def using_demo() -> bool:
    return bool(OPERATOR_KEY) and not user_key()


@st.cache_data(show_spinner=False)
def load_tales() -> list[dict]:
    try:
        return json.loads((ROOT / "tales.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def load_library() -> list[dict]:
    items = []
    for path in sorted(STORIES_DIR.glob("*.txt")):
        raw = path.read_text(encoding="utf-8")
        head, sep, body = raw.partition("\n-----\n")
        meta = {}
        if sep:
            for line in head.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().upper()] = v.strip()
        else:
            body = raw
        items.append({
            "title": meta.get("TITEL", path.stem),
            "region": meta.get("REGION", "Andere Länder"),
            "origin": meta.get("HERKUNFT", ""),
            "body": body.strip(),
            "raw": raw,
            "file": path.name,
        })
    return items


st.title("📖 Vorlesezeit Geschichtenwerkstatt")
st.write(
    "Märchen aus aller Welt, frei für alle. Lies fertige Geschichten in der Bibliothek "
    "oder lass ein Märchen nach einer gemeinfreien Vorlage neu erzählen."
)

with st.sidebar:
    st.header("Einstellungen")
    st.selectbox("Bevorzugtes Modell", gen.MODELS, key="selected_model")
    st.divider()
    st.subheader("Eigener API-Key")
    st.text_input("API-Key", type="password", key="user_api_key", placeholder="Key hier einfügen",
                  help="Wird nur in dieser Sitzung im Arbeitsspeicher gehalten.")
    if user_key():
        st.success("Eigener Key aktiv.")
    elif OPERATOR_KEY:
        left = max(0, DEMO_LIMIT - st.session_state.get("demo_calls", 0))
        st.info(f"Demo-Zugang: noch {left} von {DEMO_LIMIT} Geschichten in dieser Sitzung.")
    else:
        st.warning("Kein Demo-Zugang eingerichtet. Mit eigenem Key kannst du trotzdem erzählen lassen.")

tab_lib, tab_new, tab_help = st.tabs(["📚 Bibliothek", "✨ Neu erzählen", "❓ Hilfe"])

# ---------------------------------------------------------------- Bibliothek
with tab_lib:
    st.caption("Fertige Märchen. Das Lesen und Herunterladen kostet keine KI-Anfrage.")
    region_filter = st.radio("Rubrik", ["Alle"] + REGIONS, horizontal=True, key="lib_region")
    library = load_library()
    shown = [s for s in library if region_filter == "Alle" or s["region"] == region_filter]
    if not shown:
        st.info("In dieser Rubrik liegen noch keine fertigen Märchen.")
    for story in shown:
        with st.expander(f"{story['title']}  ·  {story['region']}"):
            if story["origin"]:
                st.caption(f"Herkunft: {story['origin']}")
            st.text(story["body"])
            st.download_button("Als TXT herunterladen", data=story["raw"],
                               file_name=story["file"], mime="text/plain; charset=utf-8",
                               key=f"dl_{story['file']}")

# ---------------------------------------------------------------- Neu erzählen
with tab_new:
    tales = load_tales()
    mode = st.radio("Wie möchtest du ein Märchen wählen?", ["Aus der Liste", "Titel suchen"],
                    horizontal=True, key="mode")

    tale = None
    version_title = ""
    version_lang = "de"

    def choose_version(t: dict, key: str) -> tuple[str, str]:
        if t["source"] == "wikisource":
            hits = src.filter_hits(src.search_versions(t["query"], "de"), t["title"])
            if hits:
                return st.radio("Welche Fassung?", [h["title"] for h in hits], key=key), "de"
            st.warning("Bei Wikisource wurde dazu nichts gefunden. Unten kannst du eine Gliederung erstellen oder eine eigene Vorlage einfügen.")
        elif t["source"] == "wikisource_en":
            return t["page"], "en"
        return "", "de"

    if mode == "Aus der Liste":
        region = st.selectbox("Rubrik", REGIONS, key="new_region")
        options = [t for t in tales if t["region"] == region]
        if not options:
            st.info("In dieser Rubrik gibt es noch keine Einträge.")
        else:
            labels = [f"{t['title']} ({t['country']})" for t in options]
            pick = st.selectbox("Märchen", labels, key="new_tale")
            tale = options[labels.index(pick)]
            st.caption(f"Vorlage: {tale['origin']}. Status der Quelle: {tale['status']}.")
            version_title, version_lang = choose_version(tale, "new_version")
    else:
        query = st.text_input("Titel des Märchens", placeholder="Zum Beispiel Schneewittchen oder Mulan",
                              max_chars=120, key="q_title")
        q = query.strip()
        if q:
            local = [t for t in tales if q.lower() in t["title"].lower()]
            if local:
                labels = [f"{t['title']} ({t['country']})" for t in local]
                pick = st.radio("Gefundene Märchen", labels, key="q_local")
                tale = local[labels.index(pick)]
                st.caption(f"Vorlage: {tale['origin']}.")
                version_title, version_lang = choose_version(tale, "q_local_version")
            else:
                hits = src.filter_hits(src.search_versions(f"{q} Märchen", "de"), q, strict=True)
                lang = "de"
                if not hits:
                    hits = src.filter_hits(src.search_versions(q, "en"), q, strict=True)
                    lang = "en"
                if hits:
                    st.caption("Nicht in der Liste. Treffer bei Wikisource, bitte die passende Seite wählen:")
                    version_title = st.radio("Welche Fassung?", [h["title"] for h in hits], key="q_version")
                    version_lang = lang
                    tale = {"title": q, "region": "Andere Länder", "country": "",
                            "source": "wikisource_en" if lang == "en" else "wikisource",
                            "page": version_title, "origin": f"Wikisource ({lang})", "status": "ungeprüft"}
                else:
                    st.warning("Zu diesem Titel wurde nichts gefunden. Unten kannst du eine Gliederung erstellen "
                               "oder eine eigene Vorlage einfügen.")
                    tale = {"title": q, "region": "Andere Länder", "country": "",
                            "source": "paste", "origin": "ohne Textvorlage", "status": "ungeprüft"}

    st.markdown("**Vorlage**")
    if st.button("Vorlage laden", disabled=tale is None or tale["source"] == "paste"):
        with st.spinner("Vorlage wird geholt ..."):
            if tale["source"] in ("wikisource", "wikisource_en") and version_title:
                text, cut = src.fetch_wikisource(version_title, version_lang)
                label = f"Wikisource ({version_lang}): {version_title}"
                if tale["source"] == "wikisource_en":
                    label += " (Übersetzung unter CC BY-SA 3.0)"
            elif tale["source"] == "gutenberg":
                ref = tale.get("book_id") or tale.get("book_search")
                text, cut = src.fetch_gutenberg(str(ref), tale["heading"])
                label = f"Project Gutenberg: {tale['origin']}"
            else:
                text, cut, label = "", False, ""
        if text:
            st.session_state["source"] = {"text": text, "label": label, "cut": cut, "tale": tale["title"],
                                          "english": version_lang == "en" or tale["source"] == "gutenberg"}
        else:
            st.session_state.pop("source", None)
            st.warning("Die Vorlage konnte nicht geladen werden. Erstelle unten eine Gliederung oder füge eine Vorlage ein.")

    loaded = st.session_state.get("source")
    if loaded and tale and loaded["tale"] == tale["title"]:
        st.success(f"Geladen: {loaded['label']}")
        if loaded["cut"]:
            st.caption("Die Vorlage wurde auf die ersten Absätze gekürzt, damit die Anfrage klein bleibt.")

    if loaded and tale and loaded["tale"] == tale["title"]:
        with st.expander("Vorlage ansehen (bitte kurz prüfen)"):
            st.text(loaded["text"][:1500] + (" ..." if len(loaded["text"]) > 1500 else ""))

    with st.expander("Keine Vorlage? Gliederung erstellen lassen"):
        st.caption("Die KI fasst die bekannte Handlung in Stichpunkten zusammen. Du prüfst und korrigierst sie. "
                   "Danach dient die Gliederung als Vorlage.")
        if st.button("Gliederung erstellen", disabled=tale is None, key="btn_outline"):
            if not active_key():
                st.error("Es fehlt ein KI-Zugang.")
            elif using_demo() and st.session_state.get("demo_calls", 0) >= DEMO_LIMIT:
                st.error("Das Demo-Kontingent dieser Sitzung ist aufgebraucht.")
            else:
                with st.spinner("Gliederung wird erstellt ..."):
                    try:
                        outline, _, _ = gen.generate(
                            active_key(), st.session_state.get("selected_model", gen.MODELS[0]),
                            gen.build_outline_prompt(tale["title"], tale["region"]))
                        oid = st.session_state.get("outline_counter", 0) + 1
                        st.session_state["outline_counter"] = oid
                        st.session_state["outline"] = {"id": oid, "text": outline, "tale": tale["title"]}
                        if using_demo():
                            st.session_state["demo_calls"] = st.session_state.get("demo_calls", 0) + 1
                    except gen.ProviderError as exc:
                        st.error(str(exc))
        outline = st.session_state.get("outline")
        use_outline = False
        outline_text = ""
        if outline and tale and outline["tale"] == tale["title"]:
            outline_text = st.text_area("Gliederung (bitte prüfen und ändern)", value=outline["text"],
                                        height=260, key=f"outline_{outline['id']}")
            use_outline = st.checkbox("Diese Gliederung als Vorlage verwenden", key="use_outline")

    with st.expander("Eigene Vorlage einfügen (hat Vorrang)"):
        own_source = st.text_area("Text der Vorlage", height=200, key="own_source",
                                  help="Nur gemeinfreie Texte oder eigene Zusammenfassungen der Handlung.")

    length = st.selectbox("Länge", list(gen.LENGTH_HINTS.keys()), key="length")
    wishes = st.text_input("Zusätzlicher Wunsch (optional)", max_chars=300, key="wishes",
                           placeholder="Zum Beispiel: erzähle es poetischer")
    no_source_ok = st.checkbox("Auch ohne Vorlage erzählen (nicht empfohlen, ungenauer)", key="no_source_ok")

    if st.button("Märchen erzählen", type="primary", disabled=tale is None):
        if own_source.strip():
            source_text, source_label, english = own_source.strip()[: src.MAX_SOURCE_CHARS], "eigene Vorlage", False
        elif use_outline and outline_text.strip():
            source_text, source_label, english = outline_text.strip(), "Gliederung der KI, vom Nutzer geprüft", False
        elif loaded and loaded["tale"] == tale["title"]:
            source_text, source_label, english = loaded["text"], loaded["label"], loaded.get("english", False)
        else:
            source_text, source_label, english = "", "", False

        if not source_text and not no_source_ok:
            st.warning("Bitte zuerst eine Vorlage laden, eine Gliederung verwenden oder eine Vorlage einfügen.")
        elif not active_key():
            st.error("Es fehlt ein KI-Zugang. Trage in der Seitenleiste einen eigenen Key ein.")
        elif using_demo() and st.session_state.get("demo_calls", 0) >= DEMO_LIMIT:
            st.error("Das Demo-Kontingent dieser Sitzung ist aufgebraucht. Mit eigenem Key geht es weiter. "
                     "Die Bibliothek bleibt immer nutzbar.")
        else:
            prompt = gen.build_prompt(tale["title"], tale["region"], source_text, english, length, wishes)
            with st.spinner("Das Märchen wird erzählt. Das kann eine Weile dauern."):
                try:
                    text, model, truncated = gen.generate(
                        active_key(), st.session_state.get("selected_model", gen.MODELS[0]), prompt)
                    if "KEINE_MÄRCHENVORLAGE" in text:
                        raise gen.ProviderError("Die gewählte Vorlage ist kein Märchen. Bitte wähle eine andere Fassung.")
                    draft_id = st.session_state.get("draft_counter", 0) + 1
                    st.session_state["draft_counter"] = draft_id
                    st.session_state["draft"] = {
                        "id": draft_id, "text": text, "model": model, "truncated": truncated,
                        "tale": tale, "source_label": source_label, "has_source": bool(source_text),
                    }
                    if using_demo():
                        st.session_state["demo_calls"] = st.session_state.get("demo_calls", 0) + 1
                except gen.ProviderError as exc:
                    st.error(str(exc))

    draft = st.session_state.get("draft")
    if draft:
        st.divider()
        st.subheader(draft["tale"]["title"])
        st.caption(f"KI-Entwurf, erstellt mit {draft['model']}. Ungekürzt und ohne Altersfilter, "
                   "die Anpassung erfolgt in der Vorlesezeit-App.")
        if draft["truncated"]:
            st.warning("Der Text wurde wegen des Längenlimits abgeschnitten. Erzähle noch einmal mit 'Eher knapp'.")
        if not draft["has_source"]:
            st.warning("Dieser Text wurde ohne Vorlage erzählt und kann von der Überlieferung abweichen.")
        edited = st.text_area("Märchentext", value=draft["text"], height=480, key=f"edit_{draft['id']}")
        st.caption(f"{len(edited.split())} Wörter, ungefähr {max(1, round(len(edited.split()) / 130))} Minuten Vorlesezeit.")
        txt = gen.make_txt(draft["tale"]["title"], draft["tale"]["region"], draft["tale"]["origin"],
                           draft["source_label"], draft["model"], edited, draft["has_source"])
        st.download_button("Als TXT herunterladen", data=txt,
                           file_name=f"{gen.safe_filename(draft['tale']['title'])}.txt",
                           mime="text/plain; charset=utf-8")
        st.caption("Für die Bibliothek: Datei im GitHub-Ordner 'stories' ablegen.")

# ---------------------------------------------------------------- Hilfe
with tab_help:
    st.subheader("Warum ein eigener Key?")
    st.write(
        "Die KI-Anfragen laufen über ein begrenztes Kontingent beim Anbieter. Wenn viele Menschen "
        "den Demo-Zugang nutzen, kann nicht garantiert werden, dass jede Anfrage klappt. "
        "Die Bibliothek ist davon nicht betroffen."
    )
    st.subheader("Eigenen Key erstellen")
    st.markdown(
        "1. Konto bei [console.groq.com](https://console.groq.com) anlegen.\n"
        "2. Im Bereich **API Keys** einen neuen Key erstellen und kopieren.\n"
        "3. Den Key in der Seitenleiste unter **Eigener API-Key** einfügen.\n\n"
        "Der Key gilt nur für diese Sitzung und wird nicht gespeichert. "
        "Gib ihn niemals öffentlich weiter."
    )
    st.subheader("Datenschutz")
    st.write(
        "Titel und Vorlagentext gehen über den App-Server an den KI-Anbieter. Bitte gib keine "
        "persönlichen Angaben über Kinder ein. Hosting-Anbieter und KI-Anbieter können technische "
        "Daten erfassen."
    )
    st.subheader("Quellen und Rechte")
    st.write(
        "Die Vorlagen stammen aus gemeinfreien Texten (Wikisource, Project Gutenberg). Bei Übersetzungen "
        "gilt der Schutz des Übersetzers. Einträge mit Status 'ungeprüft' sind noch nicht endgültig kontrolliert."
    )
