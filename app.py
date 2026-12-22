"""Document-review workspace with findings and a source inspector."""
import json
import os
from pathlib import Path
import tempfile
import streamlit as st
from agent import review
from corpus import Corpus
from demo import DEMO_QUESTION
from providers import Gemini, Ollama
from shared_access import RequestLimiter, LimitedProvider


def secret_setting(name, default=""):
    try:
        return st.secrets.get(name, default)
    except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
        return default


@st.cache_resource
def shared_limiter():
    return RequestLimiter()

ROOT = Path(__file__).parent
HOSTED = os.environ.get("DOCUMENT_REVIEW_HOSTED") == "1"
LOCAL_ONLY = os.environ.get("DOCUMENT_REVIEW_LOCAL_ONLY") == "1"
st.set_page_config(page_title="Document Review Agent", layout="wide", initial_sidebar_state="collapsed")
st.markdown("""
<style>
[data-testid="stMainBlockContainer"] {padding:4.4rem 1.25rem 3rem; max-width:830px;}
[data-testid="stMainBlockContainer"]:has(.st-key-edit_inputs) {max-width:1160px;}
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"] {display:none;}
[data-testid="stMain"] h1 {font-size:clamp(1.8rem,4vw,2.35rem); letter-spacing:-.06rem; padding:0;}
[data-testid="stMain"] h3 {font-size:1.08rem; padding:.55rem 0 0;}
.st-key-workspace:not(:has(.st-key-edit_inputs)), .st-key-evidence_inspector,
div[class*="st-key-finding_card_"] {
    background:white; border:1px solid #dce3ed; border-radius:18px; padding:1.25rem;
    box-shadow:0 4px 18px rgba(29,52,83,.045);
}
[data-testid="stFileUploaderDropzone"] {
    background:#f2f7ff; border:1px dashed #8daed7; border-radius:12px; padding:1.3rem 1rem;
}
[data-testid="stTextArea"] textarea {background:#f8faff; box-shadow:inset 0 0 0 1px #cdd8e7; border-radius:10px;}
[data-testid="stTextArea"] textarea:focus {box-shadow:inset 0 0 0 2px #2861c9;}
.st-key-suggestions button {border-radius:30px; border:1px solid #cfddf0; background:#f6f9ff; color:#214e91; min-height:2rem;}
.st-key-suggestions button:hover {border-color:#2861c9; background:#edf4ff;}
.st-key-suggestions button p {font-size:.88rem;}
.st-key-review_start button {min-height:2.8rem; border-radius:10px; font-weight:600;}
[data-testid="stMain"] [data-testid="stCaptionContainer"] p,
[data-testid="stMain"] [data-testid="stCaptionContainer"] {color:#475973 !important; opacity:1;}
.st-key-desktop {padding:.75rem .2rem;}
.st-key-results [data-testid="stText"] {font-family:inherit; line-height:1.6;}
@media (max-width:640px) {
    [data-testid="stMainBlockContainer"] {padding:4rem .8rem 2rem;}
    .st-key-workspace:not(:has(.st-key-edit_inputs)), .st-key-evidence_inspector {padding:.8rem;}
    [data-testid="stFileUploaderDropzone"] {padding:.75rem;}
    .st-key-suggestions button {padding:.25rem .55rem;}
}
</style>
""", unsafe_allow_html=True)

def discard_review():
    st.session_state.pop("review_result", None)
    st.session_state.pop("inspected_passage", None)


def change_api_access():
    discard_review()
    st.session_state.pop("visitor_key", None)
    st.session_state["gemini_consent"] = False


st.title("Document Review Agent", anchor=False)
st.write("Ask questions about your documents and check each answer against the original text.")


def clear_workspace():
    discard_review()
    for field in list(st.session_state):
        if field not in {"review_question", "gemini_consent", "visitor_key", "source_choice", "gemini_key_source"} and not field.startswith(("uploads_", "selected_doc_")):
            continue
        st.session_state.pop(field, None)
    st.session_state["upload_epoch"] = st.session_state.get("upload_epoch", 0) + 1

uploads = []
key = model = ""
cloud_allowed = False
server_key = "" if LOCAL_ONLY else secret_setting("GEMINI_API_KEY")
shared_key = isinstance(server_key, str) and bool(server_key.strip())
use_shared_key = shared_key
mode = "Local Ollama model" if LOCAL_ONLY else "Gemini API"
has_result = bool(st.session_state.get("review_result"))
workspace = st.container(key="workspace", gap="small")
if has_result:
    workspace = workspace.expander("Edit question or documents", key="edit_inputs")
results = st.container(key="results")
settings = st.expander("Review settings", icon=":material/tune:")
with settings:
    if not HOSTED and not LOCAL_ONLY:
        mode = st.selectbox("Review engine", ["Gemini API", "Local Ollama model"], on_change=discard_review)
    if mode == "Gemini API" and shared_key:
        key_source = st.radio("Gemini API access", ["Use the demo's key", "Use my own key"],
                              key="gemini_key_source", on_change=change_api_access)
        use_shared_key = key_source == "Use the demo's key"
        st.caption("The demo key is the default. Use your own key for your own Gemini quotas and billing; it does not make uploads private.")
    budget = st.slider("Maximum model requests per review", 3, 10, 6)
    st.caption("A review stops at this limit, including the final answer request.")
    if mode == "Local Ollama model":
        model = "qwen2.5:7b" if LOCAL_ONLY else st.text_input("Installed Ollama model", placeholder="Local model name")
    elif not use_shared_key:
        model = st.text_input("Gemini model", value="gemini-3.5-flash-lite")

if mode == "Gemini API":
    if use_shared_key:
        key = server_key.strip()
        model = secret_setting("GEMINI_MODEL", "gemini-3.5-flash-lite")
    else:
        with settings:
            st.caption("Your key goes to this server and stays in session memory. Your Google quotas and billing apply. Clear documents and review to remove it.")
            key = st.text_input("Gemini API key", type="password", key="visitor_key", on_change=discard_review)
else:
    if LOCAL_ONLY:
        st.info("Local edition · Documents and AI processing stay on this computer in this configuration. No Google connection or API key is used.")
        st.caption("Keep this computer and exported reviews protected. Local processing does not guarantee confidentiality or correct answers. Close the local launcher to stop the app.")
    else:
        st.info("Local Ollama review · Text is sent only to Ollama at 127.0.0.1 on the computer running this app. Use an installed local model and disable Ollama cloud features separately before reviewing.")


def change_source():
    discard_review()
    st.session_state["gemini_consent"] = False
    st.session_state["review_question"] = DEMO_QUESTION if st.session_state["source_choice"] == "Try the example reports" else ""


def suggest(prompt):
    discard_review()
    st.session_state["review_question"] = prompt


with workspace:
    source_choice = st.radio("Document source", ["Upload my documents", "Try the example reports"],
                             horizontal=True, label_visibility="collapsed",
                             key="source_choice", on_change=change_source)
    use_samples = source_choice == "Try the example reports"
    if use_samples:
        st.write("Compare two fictional reports on model accuracy and speed. We’ve filled in a question to get you started.")
        with st.expander("Read the example reports"):
            for path in sorted((ROOT / "samples").glob("*.md")):
                st.text(path.read_text(encoding="utf-8"))
    else:
        if HOSTED:
            st.markdown("**Public files only.** Files upload immediately to this server. Use the desktop app for confidential files.")
        elif not LOCAL_ONLY:
            st.caption("Selecting a file uploads it to this server immediately. Use public or fictional documents only.")
        uploads = st.file_uploader("Add up to 8 files", type=["pdf", "txt", "md"], accept_multiple_files=True,
                                   key=f"uploads_{st.session_state.get('upload_epoch', 0)}",
                                   on_change=discard_review, label_visibility="collapsed")
        st.caption("Up to 8 files · PDFs need selectable text.")


documents = sorted((ROOT / "samples").glob("*.md")) if use_samples else uploads
document_keys = [f"selected_doc_{'sample' if use_samples else 'upload'}_{getattr(doc, 'file_id', str(doc))}"
                 for doc in documents]

def select_documents(keys, selected):
    for name in keys:
        st.session_state[name] = selected
    discard_review()

with workspace:
    if documents:
        for name in document_keys:
            st.session_state.setdefault(name, True)
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption("Include in review")
            st.button("Select all", type="tertiary", on_click=select_documents, args=(document_keys, True), key="select_documents")
            st.button("Clear selection", type="tertiary", on_click=select_documents, args=(document_keys, False), key="unselect_documents")
        selected_documents = [doc for doc, name in zip(documents, document_keys)
                              if st.checkbox(doc.name, key=name, on_change=discard_review)]
    else:
        selected_documents = []

    st.subheader("What would you like to know?", anchor=False)
    question = st.text_area("Your question", label_visibility="collapsed",
                            placeholder="What are the main takeaways?",
                            max_chars=2000, height=90, key="review_question", on_change=discard_review)
    prompts = {
        "Key findings": "What are the main findings of each document? Explain in plain language and cite the supporting passages.",
        "Compare documents": "Where do these documents agree or disagree? Compare their conclusions and cite evidence from each.",
        "Limitations": "What limitations do the authors report, and how do those affect their conclusions?",
    }
    with st.container(horizontal=True, key="suggestions", gap="xsmall"):
        for label, prompt in prompts.items():
            st.button(label, key=f"suggest_{label}", on_click=suggest, args=(prompt,))
    if mode == "Gemini API":
        cloud_allowed = st.checkbox("I agree to send my question, file details and relevant passages to Google Gemini for review.", key="gemini_consent")
    ready = bool(question.strip()) and bool(selected_documents) and (
        bool(key) and cloud_allowed if mode == "Gemini API" else bool(model.strip()))
    if len(uploads) > 8:
        st.error("Remove extra files to review up to 8 at a time.")
        ready = False
    elif mode == "Gemini API" and not key:
        st.caption("Enter your Gemini API key in Review settings below.")
    elif documents and not selected_documents:
        st.caption("Select at least one document.")
    elif selected_documents and not question.strip():
        st.caption("Enter a question or choose a suggestion.")
    run_review = st.button("Start review with Gemini" if mode == "Gemini API" else "Start local review",
                           type="primary", key="review_start", disabled=not ready, width="stretch")

with workspace:
    if run_review:
        discard_review()
        try:
            if mode == "Gemini API" and (not cloud_allowed or not key):
                raise ValueError("Enter a key and enable sending retrieved text to Gemini.")
            if len(uploads) > 8:
                raise ValueError("Supply at most eight documents.")
            with tempfile.TemporaryDirectory(prefix="document-review-") as temporary:
                if use_samples:
                    paths = selected_documents
                else:
                    paths = []
                    for number, upload in enumerate(selected_documents):
                        if upload.size > 20 * 1024 * 1024:
                            raise ValueError("Each document must be at most 20 MB.")
                        folder = Path(temporary) / str(number)
                        folder.mkdir()
                        path = folder / Path(upload.name.replace("\\", "/")).name
                        path.write_bytes(upload.getvalue())
                        paths.append(path)
                corpus = Corpus.from_paths(paths)
                provider = Gemini(key, model) if mode == "Gemini API" else Ollama(model, port=11435 if LOCAL_ONLY else 11434)
                if mode == "Gemini API" and use_shared_key:
                    provider = LimitedProvider(provider, shared_limiter(), st.session_state)
                with st.spinner("Investigating the documents and preparing findings…"):
                    result = review(corpus, question, provider, budget)
                result["mode"] = mode
                st.session_state["review_result"] = result
                st.rerun()
        except (ValueError, OSError, UnicodeError) as error:
            st.error(str(error))


result = st.session_state.get("review_result")
if result:
    with results:
        st.subheader("Review findings", anchor=False)
        st.text(question)
        if (result.get("answer") or {}).get("claims"):
            findings_column, evidence_column = st.columns([1.15, 1], gap="medium")
        else:
            findings_column = st.container()
        citations = {}
        with findings_column:
            answer = result.get("answer")
            st.caption(f"{result['mode']} · {result['model_requests']} model requests · {result['elapsed_seconds']} seconds")
            if answer:
                st.caption(answer["status"].replace("_", " ").upper())
                if not answer["claims"]:
                    st.info("The retrieved evidence did not support an answer.")
                for number, claim in enumerate(answer["claims"], start=1):
                    with st.container(key=f"finding_card_{number}"):
                        st.caption(f"FINDING {number:02d}")
                        st.text(claim["text"])
                        for index, citation in enumerate(claim["evidence"]):
                            identity = citation["passage_id"]
                            citations[identity] = citation
                            if st.button(f"{citation['source_name']} · page {citation['pdf_page']} ↗",
                                         key=f"cite_{number}_{index}"):
                                st.session_state["inspected_passage"] = identity
                if answer["unanswered_parts"]:
                    st.markdown("### Not fully answered")
                    for missing in answer["unanswered_parts"]:
                        st.text(missing)
                coverage = result.get("document_coverage")
                if coverage:
                    st.caption(f"Passages available: {coverage['in_context']}/{coverage['total']} selected documents. "
                               f"Cited: {coverage['cited']}/{coverage['total']}.")
                    if coverage["not_cited"]:
                        with st.expander("No citations in this answer"):
                            for name in coverage["not_cited"]:
                                st.text(name)
                if result.get("coverage_check") == "unavailable":
                    st.caption("Final answer check was unavailable. Check the cited passages.")
            else:
                st.warning(result.get("clarification") or result.get("error") or
                           "The request budget was reached without an accepted final answer. Inspect the activity below.")
        if citations:
            with evidence_column.container(key="evidence_inspector"):
                st.subheader("Source evidence", anchor=False)
                selected = st.session_state.get("inspected_passage", next(iter(citations)))
                if selected not in citations:
                    selected = next(iter(citations))
                citation = citations[selected]
                st.text(citation["source_name"])
                st.caption(f"PDF / logical page {citation['pdf_page']} · document label {citation['page_label']}")
                st.divider()
                st.text(citation["passage_text"])
                st.divider()
                st.caption("Resolved from the source document. Check that this passage supports the finding.")

    with results:
        st.divider()
        with st.expander("Review activity", expanded=False):
            st.caption(f"Stopped: {result['stop_reason']} · {result.get('decision_steps', len(result['trace']))} decision steps")
            if result.get("workflow"):
                st.write("LangGraph workflow")
                st.text(" → ".join(result["workflow"]))
                st.caption("Retrieval finds passages. The model can request another search or page. Validation checks citation IDs against the retrieved text.")
            st.json(result["trace"])
        st.caption("Check each cited passage before relying on a finding. The download contains source excerpts.")
        st.download_button("Download review and source excerpts", json.dumps(result, ensure_ascii=False, indent=2),
                           "document-review.json", "application/json")

with st.expander("Where does my document go?"):
    st.write("Uploads are processed on the computer running this app. On the public preview, that is the hosting server. Temporary working files are removed when processing ends; uploads and review excerpts can remain in session memory.")
    if LOCAL_ONLY:
        st.write("This local edition sends review requests only to its local AI engine. Google Gemini is unavailable in this configuration. Protect your computer and exported files; local processing does not establish secure erasure or protection against malicious documents.")
    else:
        st.write("Gemini receives your question, filenames, document identifiers and the passages retrieved during review. Google’s data-use and retention terms depend on its service and billing setup; the app cannot verify those settings. Disabling stored API interactions does not guarantee zero provider retention.")
        st.markdown("[Google API data-use terms](https://ai.google.dev/gemini-api/terms) · [Google retention guidance](https://ai.google.dev/gemini-api/docs/zdr)")
    st.caption("Clear documents and review removes the app’s current upload selection and review state. It cannot erase copies already sent to a provider or exported to a file, or guarantee secure erasure of server memory/disk. Exported reviews contain document excerpts.")

if documents or (mode == "Gemini API" and not use_shared_key) or question or has_result or cloud_allowed:
    results.button("Clear documents and review", key="clear_review", on_click=clear_workspace, type="tertiary")

if HOSTED:
    with st.container(key="desktop", gap="xsmall"):
        st.markdown("**Confidential files?** Use the desktop app for offline search without a PDF size limit.")
        release = "https://github.com/MehdiMarzban-eng/document-review-agent/releases/download/local-preview-v0.4.0"
        st.markdown(f"[Windows]({release}/Document-Review-Setup.exe) · **41 MB**  |  "
                    f"[Mac]({release}/Document-Review-Setup.dmg) · **~45 MB**")
        st.caption("Sizes include setup. Optional local AI adds ~6.2 GB on Windows or ~4.9 GB on Mac.")
        with st.expander("Setup details"):
            st.write("Windows x64, Intel Mac or Apple silicon. Run the installer and choose Install.")
            st.write("Find passages shows excerpts and page references. Ask local AI generates answers and asks before downloading.")
            st.markdown("| Optional AI | Windows | Mac |\n| --- | ---: | ---: |\n| Ollama | ~1.47 GB | ~167 MB |\n| Qwen2.5 7B | ~4.7 GB | ~4.7 GB |")
            st.write("For AI, allow 14 GB of free space. 16 GB RAM recommended.")
            st.caption("Unsigned preview. Local processing does not guarantee confidentiality.")
            st.markdown("[Setup help and limitations](https://github.com/MehdiMarzban-eng/document-review-agent/blob/main/docs/local-edition.md)")
