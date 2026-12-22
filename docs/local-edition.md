# Local edition v0.4.0

[Windows and Mac releases](https://github.com/MehdiMarzban-eng/document-review-agent/releases) · [v0.4.0 build status](https://github.com/MehdiMarzban-eng/document-review-agent/actions/runs/50944698177)

Choose the v0.4.0 EXE for Windows or DMG for Mac once published. Older builds require multi-gigabyte AI downloads.

Run the Windows installer or drag the Mac app to Applications and open it. Choose **Install**. The native app and Python runtime download once, about 40 MB on Windows or 45 MB on Mac. Review opens immediately. No model, GPU or API key is required for search.

1. **Add documents** accepts text-readable PDFs, TXT and Markdown. Uncheck any files to exclude.
2. Use **Find passages** for keywords such as "inference latency" or enter "What is the main takeaway?" to see a representative excerpt per file. Search shows the words extracted from each source. Click a citation to inspect its context. Missing matches can mean the wording differs.
3. **Ask local AI** optionally generates an answer. The app reuses its own installed Ollama and Qwen2.5 7B. If either is missing, it asks before downloading. Cancel to keep the search results.
4. **Save review** exports JSON including passages. **Clear** discards the selection and results. Check citations before relying on an answer.

## Optional AI

Allow 14 GB free for installation and extraction. 16 GB RAM is recommended for AI. Ollama adds about 1.47 GB on Windows or 167 MB on Mac. Qwen adds about 4.7 GB on either system. Model performance depends on hardware. New installs and updates leave existing model files alone.

## Updates

Choose **Check for updates** when online. If a new version is available, choose **Install** or **Cancel**. Install downloads and verifies only the app/runtime package, then restarts the app. Save your review first. Existing Ollama/model files and the previous app version stay in place. The original shortcut opens the installed update.

There are no automatic update checks. The button contacts GitHub without sending documents, questions or findings. A failed check does not prevent offline use. Updates use HTTPS and SHA-256 checksums from the project release; this is not publisher code signing. A failed download leaves the current app selected; a failed process launch restores the previous selection. Runtime failures after a successful launch are not automatically detected.

The local edition has no fixed document-count, file-size, page-count or passage-count cap. Large batches still depend on available memory and processing time; scanned PDFs need OCR. Retrieval and model context/request budgets remain bounded. The hosted website retains its upload limits.

## Data boundaries

The native interface reads PDF/TXT/MD files directly on this computer. Passage search runs in process. Optional AI calls go only to the separate local Ollama process on `127.0.0.1:11435`. The launcher disables Ollama cloud features and inherited provider/tracing/proxy settings. No Gemini key or cloud review option is used by the native interface.

The installer downloads the desktop package from GitHub. Optional AI setup downloads a checksummed Ollama release from GitHub and a model by tag from Ollama's registry. Windows embeds the app payload checksum in its installer; Mac obtains its checksum sidecar over HTTPS from the same release. These checks do not replace publisher code signing.

Local processing is not a confidentiality guarantee. Device security, malicious documents, model errors, deletion and export handling still matter. Launchers are unsigned previews and may be blocked by OS or institutional policy; do not disable protections. Native-control tests and mocked-model reviews do not establish general model quality or security certification. Linux is deferred.

## Removal

Close the app, then remove its launcher/shortcut and per-user data folder if no longer needed:

- Windows: `%LOCALAPPDATA%\DocumentReviewLocal`
- Mac: `~/Library/Application Support/DocumentReviewLocal`

This removes the edition's engine/model files too. Exports saved elsewhere remain separate. Ordinary deletion is not secure erasure. Updates preserve existing models and documents.

## Sources

[Python/Tk](https://docs.python.org/3/library/tkinter.html), [python-build-standalone](https://github.com/astral-sh/python-build-standalone), [Ollama](https://github.com/ollama/ollama/blob/main/LICENSE), [Qwen2.5 7B](https://ollama.com/library/qwen2.5:7b). Runtime/dependency licenses remain in their distributions. Application provenance is recorded in ORIGIN.json and README. The old v0.2.x release used a browser wrapper; v0.3.0 replaces it with native controls.
