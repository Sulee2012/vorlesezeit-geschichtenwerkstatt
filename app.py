# -*- coding: utf-8 -*-
"""Vorlesezeit Geschichtenwerkstatt: Bibliothek, Märchen-Generator und Seitenübersetzer."""
import json
import re
from pathlib import Path


import streamlit as st


import generator as gen
import sources as src


st.set_page_config(page_title="Vorlesezeit Geschichtenwerkstatt", page_icon="📖", layout="centered")


ROOT = Path(__file__).parent
STORIES_DIR = ROOT / "stories"
DEMO_LIMIT = 3
REGIONS = ["Europa", "Japan", "China", "Andere Länder"]
W_FOLK = "Volksmärchen"
W_ART = "Kunstmärchen"
W_FILM = "Verfilmungen und Adaptionen"
W_FANT = "Fantasy-Märchen"
W_LESS = "Lehrgeschichten und Weisheiten"
WORLDS = [W_FOLK, W_ART, W_FILM, W_FANT, W_LESS]


OPERATOR_KEY = gen.read_secret("GROQ_API_KEY")



def user_key() -> str:
    return (st.session_state.get("user_api_key") or "").strip()



def active_key() -> str:
    return user_key() or OPERATOR_KEY



def using_demo() -> bool:
    return bool(OPERATOR_KEY) and not user_key()



def demo_exhausted() -> bool:
    return using_demo() and st.session_state.get("demo_calls", 0) >= DEMO_LIMIT



def count_demo() -> None:
    if using_demo():
        st.session_state["demo_calls"] = st.session_state.get("demo_calls", 0) + 1



@st.cache_data(show_spinner=False)
def load_tales() -> list[dict]:
    try:
        tales = json.loads((ROOT / "tales.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    for t in tales:
        t.setdefault("world", W_FOLK)
        t.setdefault("aliases", [])
    return tales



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
            "world": meta.get("WELT", ""),
            "origin": meta.get("HERKUNFT", ""),
            "body": body.strip(),
            "raw": raw,
            "file": path.name,
        })
    return items



def split_parts(text: str, first: int, last: int) -> dict:
    """Teilt die Antwort anhand der Überschriften 'Teil N' auf. Gibt {Nummer: Text} zurück, sonst {}."""
    marks = list(re.finditer(r"(?im)^[#*\s]*Teil\s+(\d+)[^\n]*$", text))
    if not marks:
        return {}
    nums = [int(m.group(1)) for m in marks]
    offset = 0
    if nums[0] not in range(first, last + 1):
        if nums[0] == 1:
            offset = first - 1
        else:
            return {}
    parts = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        n = nums[i] + offset
        if first <= n <= last:
            parts[n] = (parts.get(n, "") + "\n" + text[m.end():end]).strip()
    return parts



def label_of(t: dict) -> str:
    return f"{t['title']} ({t['country']})" if t.get("country") else t["title"]



def start_tale(world: str, region: str, label: str) -> None:
    st.session_state["mode"] = "Aus der Liste"
    st.session_state["world"] = world
    st.session_state[f"new_region_{world}"] = region
    st.session_state[f"new_tale_{world}_{region}"] = label
    st.session_state["jump_hint"] = label



st.title("📖 Vorlesezeit Geschichtenwerkstatt")
st.write(
    "Märchen, Legenden und Lehrgeschichten aus aller Welt, ohne Altersfilter. Lies fertige Geschichten in der "
    "Bibliothek oder lass eine Geschichte nach einer gemeinfreien Vorlage neu erzählen. "
    "Die Anpassung an Kinder erfolgt in der Vorlesezeit-App."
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
        st.info(f"Demo-Zugang: noch {left} von {DEMO_LIMIT} Anfragen in dieser Sitzung.")
    else:
        st.warning("Kein Demo-Zugang eingerichtet. Mit eigenem Key kannst du trotzdem erzählen lassen.")


tab_lib, tab_new, tab_trans, tab_help = st.tabs(
    ["📚 Bibliothek", "✨ Neu erzählen", "🖼️ Seite übersetzen", "❓ Hilfe"])


# ---------------------------------------------------------------- Bibliothek
with tab_lib:
    st.caption("Fertige Geschichten. Das Lesen und Herunterladen kostet keine KI-Anfrage.")
    region_filter = st.radio("Rubrik", ["Alle"] + REGIONS, horizontal=True, key="lib_region")
    library = load_library()
    shown = [s for s in library if region_filter == "Alle" or s["region"] == region_filter]
    if not shown:
        st.info("In dieser Rubrik liegen noch keine fertigen Geschichten.")
    for story in shown:
        head = f"{story['title']}  ·  {story['region']}"
        if story["world"]:
            head += f"  ·  {story['world']}"
        with st.expander(head):
            if story["origin"]:
                st.caption(f"Herkunft: {story['origin']}")
            st.text(story["body"])
            st.download_button("Als TXT herunterladen", data=story["raw"],
                               file_name=story["file"], mime="text/plain; charset=utf-8",
                               key=f"dl_{story['file']}")

    done = {s["title"].strip().lower() for s in library}
    open_tales = [t for t in load_tales()
                  if (region_filter == "Alle" or t["region"] == region_filter)
                  and t["title"].strip().lower() not in done]
    with st.expander(f"Katalog: noch nicht erzählt ({len(open_tales)})"):
        st.caption("Wähle eine Geschichte und wechsle dann in den Reiter 'Neu erzählen'. Dort ist sie schon ausgewählt.")
        for i, t in enumerate(open_tales):
            c1, c2 = st.columns([4, 1])
            c1.write(f"{label_of(t)}  \n:gray[{t['world']}]")
            c2.button("Erzählen", key=f"cat_{i}", on_click=start_tale,
                      args=(t["world"], t["region"], label_of(t)))
        if st.session_state.get("jump_hint"):
            st.success(f"Ausgewählt: {st.session_state['jump_hint']}. Weiter im Reiter 'Neu erzählen'.")


# ---------------------------------------------------------------- Neu erzählen
with tab_new:
    tales = load_tales()
    world = st.selectbox("Erzählwelt", WORLDS, key="world")
    tale = None
    version_title = ""
    version_lang = "de"
    length_default = 0


    def choose_version(t: dict, key: str) -> tuple[str, str]:
        source = t["source"]
        if source == "wikisource":
            hits = src.filter_hits(src.search_versions(t["query"], "de"), t["title"])
            if hits:
                return st.radio("Welche Fassung?", [h["title"] for h in hits], key=key), "de"
            st.warning("Bei Wikisource wurde dazu nichts gefunden. Unten kannst du eine Gliederung erstellen oder eine eigene Vorlage einfügen.")
        elif source == "wikisource_en":
            return t["page"], "en"
        elif source in ("wikisource_it", "wikisource_cs", "wikisource_zh"):
            return t["page"], source.split("_")[1]
        return "", "de"


    def show_extras(t: dict) -> None:
        if t.get("saying"):
            st.caption(f"Redewendung: {t['saying']}")
        if t.get("lesson"):
            st.caption(f"Lehre: {t['lesson']}")


    if world == W_FANT:
        st.caption("Eine ganz neue Geschichte aus deiner Idee. Es gibt keine Vorlage, die KI erfindet sie.")
        fant_idea = st.text_area("Grundidee", height=110, key="fant_idea",
                                 placeholder="Zum Beispiel: Ein Mädchen findet einen Wald, in dem die Jahreszeiten gefangen sind.")
        fant_figures = st.text_input("Figuren (optional)", key="fant_figures", max_chars=300)
        fant_place = st.text_input("Ort und Zeit (optional)", key="fant_place", max_chars=300)
    elif mode := st.radio("Wie möchtest du die Geschichte wählen?", ["Aus der Liste", "Titel suchen"],
                          horizontal=True, key="mode"):
        if mode == "Aus der Liste":
            in_world = [t for t in tales if t["world"] == world]
            present = [r for r in REGIONS if any(t["region"] == r for t in in_world)]
            region = st.selectbox("Rubrik", ["Alle"] + present, key=f"new_region_{world}")
            options = [t for t in in_world if region == "Alle" or t["region"] == region]
            if not options:
                st.info("In dieser Erzählwelt gibt es noch keine Einträge.")
            else:
                labels = [label_of(t) for t in options]
                pick = st.selectbox("Geschichte", labels, key=f"new_tale_{world}_{region}")
                tale = options[labels.index(pick)]
                st.caption(f"Vorlage: {tale['origin']}. Status: {tale['status']}.")
                show_extras(tale)
                version_title, version_lang = choose_version(tale, f"new_version_{tale['title']}")
        else:
            query = st.text_input("Titel, Filmtitel oder Redewendung", max_chars=120, key="q_title",
                                  placeholder="Zum Beispiel Schneewittchen, Mulan oder Fantaghirò")
            q = query.strip()
            if q:
                ql = q.lower()
                local = [t for t in tales
                         if ql in t["title"].lower() or any(ql in a.lower() or a.lower() in ql for a in t["aliases"])]
                if local:
                    labels = [f"{label_of(t)}  ·  {t['world']}" for t in local]
                    pick = st.radio("Gefundene Geschichten", labels, key="q_local")
                    tale = local[labels.index(pick)]
                    st.caption(f"Vorlage: {tale['origin']}.")
                    show_extras(tale)
                    version_title, version_lang = choose_version(tale, f"q_local_version_{tale['title']}")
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
                        tale = {"title": q, "region": "Andere Länder", "country": "", "world": W_FOLK,
                                "source": "wikisource_en" if lang == "en" else "wikisource",
                                "page": version_title, "origin": f"Wikisource ({lang})", "status": "ungeprüft"}
                    else:
                        st.warning("Zu diesem Titel wurde nichts gefunden. Unten kannst du eine Gliederung erstellen "
                                   "oder eine eigene Vorlage einfügen.")
                        tale = {"title": q, "region": "Andere Länder", "country": "", "world": W_FOLK,
                                "source": "paste", "origin": "ohne Textvorlage", "status": "ungeprüft"}


    loaded = st.session_state.get("source")
    outline = st.session_state.get("outline")
    use_outline, outline_text, own_source = False, "", ""
    no_source_ok = False
    state_lesson = False

    if world != W_FANT:
        st.markdown("**Vorlage**")
        if st.button("Vorlage laden", disabled=tale is None or tale["source"] == "paste"):
            with st.spinner("Vorlage wird geholt ..."):
                source = tale["source"]
                lang_word = "deutscher"
                if source == "text":
                    text, cut = tale.get("text", ""), False
                    label = f"Eingebaute Vorlage: {tale['origin']}"
                elif source in ("wikisource", "wikisource_en", "wikisource_it", "wikisource_cs", "wikisource_zh") and version_title:
                    text, cut = src.fetch_wikisource(version_title, version_lang)
                    label = f"Wikisource ({version_lang}): {version_title}"
                    lang_word = gen.LANG_WORDS.get(version_lang, "fremdsprachiger")
                    if source == "wikisource_en":
                        label += " (Übersetzung unter CC BY-SA 3.0)"
                elif source == "gutenberg":
                    ref = tale.get("book_id") or tale.get("book_search")
                    text, cut = src.fetch_gutenberg(str(ref), tale["heading"])
                    label = f"Project Gutenberg: {tale['origin']}"
                    lang_word = "englischer"
                else:
                    text, cut, label = "", False, ""
            if text:
                st.session_state["source"] = {"text": text, "label": label, "cut": cut,
                                              "tale": tale["title"], "lang": lang_word}
            else:
                st.session_state.pop("source", None)
                st.warning("Die Vorlage konnte nicht geladen werden. Erstelle unten eine Gliederung oder füge eine Vorlage ein.")

        loaded = st.session_state.get("source")
        if loaded and tale and loaded["tale"] == tale["title"]:
            st.success(f"Geladen: {loaded['label']}")
            if loaded["cut"]:
                st.caption("Die Vorlage wurde auf die ersten Absätze gekürzt, damit die Anfrage klein bleibt.")
            with st.expander("Vorlage ansehen (bitte kurz prüfen)"):
                st.text(loaded["text"][:1500] + (" ..." if len(loaded["text"]) > 1500 else ""))


        with st.expander("Keine Vorlage? Gliederung erstellen lassen"):
            st.caption("Die KI fasst die bekannte Handlung in Stichpunkten zusammen. Du prüfst und korrigierst sie. "
                       "Danach dient die Gliederung als Vorlage.")
            if st.button("Gliederung erstellen", disabled=tale is None, key="btn_outline"):
                if not active_key():
                    st.error("Es fehlt ein KI-Zugang.")
                elif demo_exhausted():
                    st.error("Das Demo-Kontingent dieser Sitzung ist aufgebraucht.")
                else:
                    with st.spinner("Gliederung wird erstellt ..."):
                        try:
                            outline_raw, _, _ = gen.generate(
                                active_key(), st.session_state.get("selected_model", gen.MODELS[0]),
                                gen.build_outline_prompt(tale["title"], tale["region"]))
                            oid = st.session_state.get("outline_counter", 0) + 1
                            st.session_state["outline_counter"] = oid
                            st.session_state["outline"] = {"id": oid, "text": outline_raw, "tale": tale["title"]}
                            count_demo()
                        except gen.ProviderError as exc:
                            st.error(str(exc))
            outline = st.session_state.get("outline")
            if outline and tale and outline["tale"] == tale["title"]:
                outline_text = st.text_area("Gliederung (bitte prüfen und ändern)", value=outline["text"],
                                            height=260, key=f"outline_{outline['id']}")
                use_outline = st.checkbox("Diese Gliederung als Vorlage verwenden", key="use_outline")


        with st.expander("Eigene Vorlage einfügen (hat Vorrang)"):
            own_source = st.text_area("Text der Vorlage", height=200, key="own_source",
                                      help="Nur gemeinfreie Texte oder eigene Zusammenfassungen der Handlung.")

        if tale is not None and tale.get("world") == W_LESS:
            state_lesson = st.radio("Lehre", ["Offen lassen (Bild statt Predigt)", "Am Schluss nennen"],
                                    horizontal=True, key="state_lesson").startswith("Am Schluss")

    length_options = list(gen.LENGTH_HINTS.keys())
    length_index = length_options.index(gen.LENGTH_SHORT) if world == W_FANT else 0
    length = st.selectbox("Länge", length_options, index=length_index, key=f"length_{world}")
    wishes = st.text_input("Zusätzlicher Wunsch (optional)", max_chars=300, key="wishes",
                           placeholder="Zum Beispiel: erzähle es poetischer")
    if world != W_FANT:
        no_source_ok = st.checkbox("Auch ohne Vorlage erzählen (nicht empfohlen, ungenauer)", key="no_source_ok")


    def store_draft(text: str, model: str, truncated: bool, t: dict, label: str, has_source: bool) -> None:
        draft_id = st.session_state.get("draft_counter", 0) + 1
        st.session_state["draft_counter"] = draft_id
        st.session_state["draft"] = {"id": draft_id, "text": text, "model": model, "truncated": truncated,
                                     "tale": t, "source_label": label, "has_source": has_source}
        count_demo()


    if world == W_FANT:
        go = st.button("Fantasy-Märchen erzählen", type="primary", disabled=not fant_idea.strip())
        if go:
            if not active_key():
                st.error("Es fehlt ein KI-Zugang. Trage in der Seitenleiste einen eigenen Key ein.")
            elif demo_exhausted():
                st.error("Das Demo-Kontingent dieser Sitzung ist aufgebraucht. Mit eigenem Key geht es weiter.")
            else:
                prompt = gen.build_fantasy_prompt(fant_idea, fant_figures, fant_place, length, wishes)
                with st.spinner("Die Geschichte wird erfunden. Das kann eine Weile dauern."):
                    try:
                        text, model, truncated = gen.generate(
                            active_key(), st.session_state.get("selected_model", gen.MODELS[0]), prompt)
                        first_line = text.splitlines()[0].strip("# *").strip() if text.strip() else "Fantasy-Märchen"
                        store_draft(text, model, truncated,
                                    {"title": first_line[:80] or "Fantasy-Märchen", "region": "Fantasy", "country": "",
                                     "origin": "eigene Idee", "world": W_FANT},
                                    "eigene Idee (Fantasy)", True)
                    except gen.ProviderError as exc:
                        st.error(str(exc))
    else:
        if st.button("Geschichte erzählen", type="primary", disabled=tale is None):
            if own_source.strip():
                source_text, source_label, source_lang = own_source.strip()[: src.MAX_SOURCE_CHARS], "eigene Vorlage", "deutscher"
            elif use_outline and outline_text.strip():
                source_text, source_label, source_lang = outline_text.strip(), "Gliederung der KI, vom Nutzer geprüft", "deutscher"
            elif loaded and loaded["tale"] == tale["title"]:
                source_text, source_label, source_lang = loaded["text"], loaded["label"], loaded.get("lang", "deutscher")
            else:
                source_text, source_label, source_lang = "", "", "deutscher"


            if not source_text and not no_source_ok:
                st.warning("Bitte zuerst eine Vorlage laden, eine Gliederung verwenden oder eine Vorlage einfügen.")
            elif not active_key():
                st.error("Es fehlt ein KI-Zugang. Trage in der Seitenleiste einen eigenen Key ein.")
            elif demo_exhausted():
                st.error("Das Demo-Kontingent dieser Sitzung ist aufgebraucht. Mit eigenem Key geht es weiter. "
                         "Die Bibliothek bleibt immer nutzbar.")
            else:
                if tale.get("world") == W_LESS and source_text:
                    prompt = gen.build_lesson_prompt(tale["title"], tale.get("country", ""), tale.get("saying", ""),
                                                     tale.get("lesson", ""), source_text, state_lesson, length, wishes)
                else:
                    prompt = gen.build_prompt(tale["title"], tale["region"], source_text, False, length, wishes,
                                              source_lang=source_lang)
                with st.spinner("Die Geschichte wird erzählt. Das kann eine Weile dauern."):
                    try:
                        text, model, truncated = gen.generate(
                            active_key(), st.session_state.get("selected_model", gen.MODELS[0]), prompt)
                        if "KEINE_MÄRCHENVORLAGE" in text:
                            raise gen.ProviderError("Die gewählte Vorlage ist kein Märchen. Bitte wähle eine andere Fassung.")
                        store_draft(text, model, truncated, tale, source_label, bool(source_text))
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
        edited = st.text_area("Geschichtentext", value=draft["text"], height=480, key=f"edit_{draft['id']}")
        st.caption(f"{len(edited.split())} Wörter, ungefähr {max(1, round(len(edited.split()) / 130))} Minuten Vorlesezeit.")
        txt = gen.make_txt(draft["tale"]["title"], draft["tale"].get("region", ""), draft["tale"].get("origin", ""),
                           draft["source_label"], draft["model"], edited, draft["has_source"],
                           draft["tale"].get("world", ""))
        st.download_button("Als TXT herunterladen", data=txt,
                           file_name=f"{gen.safe_filename(draft['tale']['title'])}.txt",
                           mime="text/plain; charset=utf-8")
        st.caption("Für die Bibliothek: Datei im GitHub-Ordner 'stories' ablegen.")


# ---------------------------------------------------------------- Seite übersetzen
with tab_trans:
    st.caption("Liest den Text aus Sprechblasen und übersetzt ihn ins Deutsche. Die Bilder werden nur im "
               "Arbeitsspeicher gehalten und nicht gespeichert. Nutze nur Seiten, die du privat nutzen darfst. "
               "Manche Anbieter verbieten Übersetzung und Kopien in ihren Bedingungen.")
    st.caption("Lange Streifen (Webtoons) schneidet die App automatisch an leeren Stellen zwischen den Bildern "
               "in Ausschnitte. Jeder Ausschnitt erscheint mit seiner Übersetzung darunter. Übersetzt werden drei Ausschnitte pro Klick, du bestimmst das Tempo.")
    uploads = st.file_uploader("Bilder hochladen", type=["png", "jpg", "jpeg", "webp"],
                               accept_multiple_files=True, key="trans_files")
    page_url = st.text_input("oder Adresse eines Bildes oder einer Seite mit Bildern", key="trans_url",
                             placeholder="https://...")
    if st.button("Vorbereiten", key="btn_prep", disabled=not (uploads or page_url.strip())):
        images, note = [], ""
        if uploads:
            for f in uploads[:30]:
                data = f.getvalue()
                images.append((f.type or "image/jpeg", data))
        elif page_url.strip():
            with st.spinner("Bilder werden geholt ..."):
                images, note = src.fetch_page_images(page_url)
        with st.spinner("Bilder werden in Ausschnitte geschnitten ..."):
            slices = []
            for mime, data in images:
                slices += src.slice_long_image(mime, data)
        if note:
            st.caption(note)
        if not slices:
            st.warning("Es liegen keine nutzbaren Bilder vor.")
        else:
            st.session_state["trans_slices"] = slices[:60]
            st.session_state["trans_pos"] = 0
            st.session_state["trans_text"] = ""
            st.session_state["trans_blocks"] = []
            st.session_state["trans_id"] = st.session_state.get("trans_id", 0) + 1
            if len(slices) > 60:
                st.caption("Es werden die ersten 60 Ausschnitte verwendet.")

    slices = st.session_state.get("trans_slices")
    if slices:
        total = len(slices)
        pos = st.session_state.get("trans_pos", 0)
        st.progress(min(1.0, pos / total), text=f"{pos} von {total} Ausschnitten übersetzt")

        for block in st.session_state.get("trans_blocks", []):
            first, last, parts = block["first"], block["last"], block["parts"]
            for n in range(first, last + 1):
                st.image(slices[n - 1][1])
                if parts:
                    st.text(parts.get(n, "(kein Text erkannt)"))
            if not parts:
                st.text(block["raw"])

        if pos < total:
            last = min(pos + gen.MAX_IMAGES_PER_REQUEST, total)
            if st.button(f"Ausschnitte {pos + 1} bis {last} übersetzen", type="primary", key="btn_trans"):
                if not active_key():
                    st.error("Es fehlt ein KI-Zugang. Trage in der Seitenleiste einen eigenen Key ein.")
                elif demo_exhausted():
                    st.error("Das Demo-Kontingent dieser Sitzung ist aufgebraucht. Mit eigenem Key geht es weiter.")
                else:
                    prompt = gen.build_translate_prompt(pos + 1, last, total, st.session_state.get("trans_text", ""))
                    with st.spinner("Die Ausschnitte werden gelesen und übersetzt ..."):
                        try:
                            result, truncated = gen.call_vision(active_key(), slices[pos:last], prompt)
                            old = st.session_state.get("trans_text", "")
                            st.session_state["trans_text"] = (old + "\n\n" + result).strip()
                            blocks = st.session_state.setdefault("trans_blocks", [])
                            blocks.append({"first": pos + 1, "last": last, "raw": result,
                                           "parts": split_parts(result, pos + 1, last)})
                            st.session_state["trans_pos"] = last
                            count_demo()
                            st.rerun()
                        except gen.ProviderError as exc:
                            st.error(str(exc))
        else:
            st.success("Alle Ausschnitte sind übersetzt.")

    if st.session_state.get("trans_text"):
        with st.expander("Gesamttext (zum Kopieren und Herunterladen)"):
            out = st.text_area("Deutsche Übersetzung", value=st.session_state["trans_text"], height=360,
                               key=f"trans_{st.session_state.get('trans_id', 0)}_{st.session_state.get('trans_pos', 0)}")
            st.download_button("Als TXT herunterladen", data=out, file_name="uebersetzung.txt",
                               mime="text/plain; charset=utf-8", key="dl_trans")


# ---------------------------------------------------------------- Hilfe
with tab_help:
    st.subheader("Die Erzählwelten")
    st.markdown(
        "- **Volksmärchen:** überlieferte Märchen aus gemeinfreien Sammlungen.\n"
        "- **Kunstmärchen:** Märchen bekannter Autorinnen und Autoren, zum Beispiel Andersen.\n"
        "- **Verfilmungen und Adaptionen:** Hier steht der Filmtitel als Suchbegriff, erzählt wird aber nur die "
        "gemeinfreie Vorlage dahinter. Der Film selbst ist geschützt.\n"
        "- **Fantasy-Märchen:** Eine neue Geschichte aus deiner Idee, ohne Vorlage.\n"
        "- **Lehrgeschichten und Weisheiten:** Kurze Geschichten hinter Redewendungen, vor allem aus Asien. "
        "Die Lehre kann offen bleiben oder am Schluss genannt werden."
    )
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
        "Titel, Vorlagentext und hochgeladene Bilder gehen über den App-Server an den KI-Anbieter. Bitte gib keine "
        "persönlichen Angaben über Kinder ein. Hosting-Anbieter und KI-Anbieter können technische "
        "Daten erfassen."
    )
    st.subheader("Quellen und Rechte")
    st.write(
        "Die Vorlagen stammen aus gemeinfreien Texten (Wikisource, Project Gutenberg) oder sind eigene "
        "Zusammenfassungen der überlieferten Handlung. Bei Übersetzungen gilt der Schutz des Übersetzers. "
        "Einträge mit Status 'ungeprüft' sind noch nicht endgültig kontrolliert."
    )