# Document Review Agent

Find the evidence behind a claim across PDFs, text files and Markdown. Inspect each citation alongside the original passage and see which documents contributed to the review.

[Try Gemini with public documents](https://document-review-agent.streamlit.app/) · [Download the native desktop app](docs/local-edition.md) · [Review workflow](agent.py)

| Task | What runs | What you get |
| --- | --- | --- |
| Find passages on your computer | Python and BM25, zero model calls | Source excerpts with page references |
| Ask local AI | Optional Ollama and Qwen2.5 7B | Generated findings and citations |
| Ask Gemini in the web demo | Hosted Streamlit and Gemini with explicit consent | Generated findings and citations |

Desktop v0.4.0 opens directly into offline search. The Windows download is about 40 MB and Mac about 45 MB. **Ask local AI** reuses the app’s previous installation or asks before downloading several GB. **Check for updates** is manual. See [setup and data handling](docs/local-edition.md) for limitations.

## Try a review

Choose **Try the example reports** in the web demo. Ask which model you would choose if prediction error mattered most, what the latency tradeoff is, and whether either is ready for deployment. Open each citation, then expand **Review activity** to see the route through LangGraph.

The fictional [first report](samples/report-a.md) and [second report](samples/report-b.md) let you check the result yourself. Model B has lower error (1.8 vs 2.4 metres) and takes longer (20 vs 12 milliseconds). Neither report establishes production readiness.

From a source checkout with the dependencies installed, try the same files with no network or API key.

```sh
python review_documents.py samples/report-a.md samples/report-b.md --question "inference latency"
```

[Reproduce the deployment review and check the expected evidence](docs/review-example.md)

## How the graph works

```mermaid
flowchart LR
  A[AI question] --> P[Plan queries] --> R[Retrieve]
  B[Offline search] --> R
  R -->|excerpts| V[Validate citations]
  R -->|AI| D[Decide]
  D -->|search or open page| T[Read source]
  T -->|budget left| D
  T -->|limit reached| E[Stop without an answer]
  D -->|finish| C[Check draft]
  C --> V
  V --> F[Return result or citation error]
```

[agent.py](agent.py) builds a LangGraph StateGraph for each review. State carries the question, plan, retrieved passages, observations, draft, request count and trace. The exported workflow lists the nodes that actually ran. The model can request only a search, page read or finish. Python validates and executes those actions. A failed page read becomes an observation the model can correct on the next turn.

- **Scope** comes from the checked documents. [Corpus](corpus.py) ranks each file separately and shares the model context across files. A plan with an unknown document ID falls back to searching the question.
- **Offline retrieval** uses [keyword matching and overview heuristics](excerpts.py). Try “What is the main takeaway?” for a representative excerpt from each file. A keyword match needs at least two thirds of the retained terms in one passage. These are excerpts from extracted text. They can miss paraphrases and do not synthesize a conclusion.
- **AI review** normally has six requests including planning and checking. If the same model cannot check a valid draft, the result says the check was unavailable. Invalid final citations block the answer. A valid reference establishes where text came from. You still need to check whether it supports the claim.
- **Failure cases** are exercised in [agent tests](tests/test_agent.py), including bad citations, missing matches, invalid pages, scope changes and exhausted budgets. The [desktop smoke test](local/desktop_smoke.py) runs the search path with network connections blocked and checks that cancelling AI setup preserves results.

This project builds on [Document Evidence Assistant](https://document-evidence-assistant.streamlit.app/). Development included AI assistance. The earlier experimental paper-note branch remains separate from the desktop release.

## Developer: run the web demo from source

This is the separate Streamlit web version for contributors. It opens in a browser at a local URL; it is not how the installed native local edition runs.

Python 3.10 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. The web demo opens in **Gemini review**:

1. Upload public/non-confidential documents, or choose **Try the example reports** to use two fictional reports with an explained comparison question.
2. Enter a question. Configure a Gemini key if the host has not provided one, and consent to sending text and metadata to Google.
3. Choose **Start review with Gemini**. Read the findings and click a citation to inspect its source passage. Clear documents and review when finished.

No model request is sent automatically. Optional Ollama access for this source-run web demo is under **Review settings**. The public preview is not suitable for confidential research; see [privacy and security boundaries](docs/privacy-and-security.md).

For the scripted no-key, no-model example, use the CLI:

```powershell
.\.venv\Scripts\python.exe review_documents.py --provider walkthrough
```

For model-driven review in this developer web demo, choose one of:

- **Local Ollama model:** install Ollama and a suitable local model yourself, then enter its installed name. The web demo only calls Ollama's API at `127.0.0.1:11434`; it never downloads a model. Disable Ollama's cloud features separately to keep inference local; loopback alone does not prevent Ollama from using its cloud service. See [local review setup](docs/local-private-review.md). Hardware, electricity, and initial model downloads are your responsibility. Not every small model can reliably follow the schema or review evidence.
- **Gemini API:** the host can configure `GEMINI_API_KEY` in Streamlit Secrets; that key is the default. Visitors can choose **Review settings → Gemini API access → Use my own key**. Without a host key, enter your own key directly. Visitor keys reach the app server and remain in session memory. Visitor access uses their Google quota/billing and does not consume the demo allowance; it never falls back to the host key. Switching access clears findings, the entered key and consent. **Clear documents and review** also restores demo access. A personal key does not make uploads private. Explicitly enable sending retrieved text. The app does not expose the host key or save entered keys to disk. The question and retrieved text go to Google; source files and absolute file paths are not submitted. Filenames and fingerprints are included in the manifest. Free-tier access and quotas are account dependent. Keep billing disabled if you require zero API charges; software cannot determine whether a supplied key belongs to a billed project. No automatic provider fallback or retry occurs.

CLI real-model example (prompts for the key; never put keys in command arguments):

```powershell
.\.venv\Scripts\python.exe review_documents.py samples/report-a.md samples/report-b.md --provider gemini --model gemini-3.5-flash-lite
```

The **hosted web app** accepts up to eight documents, 20 MB per document, 300 pages and 2,000 passages per document. These caps help bound server workload and request context. Local native use does not have fixed document-count, file-size, page-count or passage-count caps; very large batches may need substantial memory and take longer to index and review. Both modes retain bounded retrieval/model-context and request budgets. Scanned PDFs still need OCR. Uploaded web files are processed on the hosting server; temporary working files are removed after review, while upload buffers and review data remain in the app session until cleared or the session ends. Clear resets current app state, not provider copies or secure-erasure guarantees; exported JSON contains source excerpts. TXT/MD files have a single logical page. PDF citations include physical PDF pages and metadata labels.

## Validation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Tests exercise the actual LangGraph with scripted provider responses, synthetic documents, provider transport mocks, and Streamlit's app test runner. They check cross-document provenance, refusal of unknown citations/actions, request limits, recovery from invalid page reads, provider errors, and UI gating of cloud calls. They do not measure LLM factual accuracy or resistance to prompt injection.

## Evaluation plan

Before claiming the agent improves the original pipeline, compare both on the same questions, model, and documents. Reserve independently authored questions before tuning. Score claim support manually against sources, citation correctness, unsupported-question abstention, conflict detection, requests, latency, and provider token usage when available. Include questions answerable by one search and cases requiring further investigation. An agent may increase cost without improving easy questions.

The bundled examples are development fixtures. Four [live Gemini development checks](docs/live-check-2026-10-07.md) verified a cited comparison, a negative answer about undeployed models, and abstention on missing hardware details. These are manually reviewed examples, not a held-out quality benchmark. The app records elapsed time and request count, not monetary cost or token totals.

The [October 10 natural-question development checks](docs/natural-question-development-check-2026-10-10.md) cover planning/retrieval and local Qwen runs on neuroanatomy papers. The [selected-document checks](docs/selected-document-development-check-2026-10-10.md) record checkbox scope, unresolved-request handling and a remaining weakness in cross-paper comparisons. These are development examples, not a quality benchmark.

## Limitations

- Lexical search can miss paraphrases and contradictions. Separate document BM25 scores are not directly comparable; searches retain each document's top matches.
- Extraction can damage tables, equations, and multi-column text. No OCR.
- A valid citation establishes provenance, not that its text supports a claim. Human review remains necessary.
- Prompt instructions tell the model to ignore document instructions, while tool allowlisting prevents arbitrary shell/network actions. This does not prove semantic prompt-injection resistance.
- Invalid final answers stop without displaying findings. Tool errors can be observed and corrected within the remaining budget. A request-limit stop retains the trace but returns no final answer.
- Evidence per decision is bounded to 12,000 characters including a metadata allowance, with space shared across documents. Planning excerpts use 8,000. New retrieval takes priority over old excerpts; page reads are capped at twelve passages. These bounds reduce context pressure but are not exact token counts; providers also have their own context limits.
- Public preview on Streamlit Community Cloud, using `cloud_app.py` and Python 3.12. Hosted mode omits Ollama and processes uploaded files on the server. It supports a host key or visitors' own Gemini keys. Shared-key access has process-local limits (15 requests/minute, 100/day, 30/session), including failed attempts. These reset on restart and are not a billing cap; provider quotas remain necessary. No production reliability claim. See [deployment notes](DEPLOYMENT.md).

## Reused code and provider references

`evidence_search.py` and `evidence_answers.py` are unchanged snapshots of the original project's `evidence_search.py` and `answer_question.py`, respectively, taken October 6, 2026. Only the latter's schema, citation validator, and key normalization are used by this project; its legacy CLI is not a supported entry point here. These were developed with AI assistance; this project does not establish sole independent authorship. See `ORIGIN.json` for hashes.

- [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview)
- [Gemini structured outputs](https://ai.google.dev/gemini-api/docs/structured-output)
- [Gemini pricing and free-tier data-use notes](https://ai.google.dev/gemini-api/docs/pricing)
- [Ollama chat API](https://docs.ollama.com/api/chat)
