"""Native Tk desktop controls; no browser, HTML or UI web server."""
import json
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText


class ReviewWindow:
    def __init__(self, root, launcher):
        self.root, self.launcher = root, launcher
        self.paths, self.citations = [], []
        self.document_vars, self.document_checks = {}, []
        self.corpus_cache = None
        self.result = None
        self.busy = False
        self.updating = False
        self.events = queue.Queue()
        root.title("Document Review Agent")
        root.geometry("1050x760")
        root.minsize(760, 580)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.preparing = False
        self.update_button = ttk.Button(root, text="Check for updates", command=self.check_updates)
        self.update_button.pack(side="bottom", anchor="e", padx=20, pady=8)
        self.build_review()
        self.review_page.pack(fill="both", expand=True)
        self.poll_id = root.after(100, self.poll)

    def begin_setup(self, allow_download=False):
        self.preparing = True
        self.set_busy(True)
        self.launcher.update("working", "Starting local AI…", 0)
        threading.Thread(target=self.launcher.setup, kwargs={"allow_download": allow_download},
                         daemon=True).start()

    def setup_finished(self, state):
        self.preparing = False
        self.set_busy(False)
        if state["status"] == "ready":
            self.start_review(use_ai=True)
        elif state["status"] == "needs_download":
            size = "6.2 GB" if self.launcher.PLATFORM == "windows-x64" else "4.9 GB"
            if messagebox.askokcancel("Download local AI?",
                    f"Ollama and Qwen2.5 7B need about {size} of downloads and 14 GB of free space.\n\n"
                    "You can keep searching without AI.", parent=self.root, default="cancel"):
                self.begin_setup(allow_download=True)
            else:
                self.status.set("Download cancelled. You can still find passages.")
        else:
            self.status.set(state["message"] + " You can still find passages.")

    def build_review(self):
        self.review_page = ttk.Frame(self.root, padding=20)
        page = self.review_page
        ttk.Label(page, text="Document Review Agent", font=("", 20, "bold")).pack(anchor="w")
        ttk.Label(page, text="Offline search · Find exact excerpts or use optional AI on this computer.").pack(anchor="w", pady=(0, 12))
        bar = ttk.Frame(page)
        bar.pack(fill="x")
        self.add = ttk.Button(bar, text="Add documents", command=self.choose_documents)
        self.add.pack(side="left")
        self.clear = ttk.Button(bar, text="Clear", command=self.clear_review)
        self.clear.pack(side="left", padx=8)
        self.files = tk.StringVar(value="Choose PDF, TXT or MD files. No fixed document or file-size cap.")
        ttk.Label(page, textvariable=self.files, wraplength=950).pack(anchor="w", pady=8)
        self.document_selector = ttk.Frame(page)
        self.document_selector.pack(fill="x", pady=(0, 8))
        selection_bar = ttk.Frame(self.document_selector)
        selection_bar.pack(fill="x")
        ttk.Label(selection_bar, text="Review checked documents").pack(side="left")
        self.select_all = ttk.Button(selection_bar, text="Select all", command=lambda: self.select_documents(True))
        self.select_all.pack(side="left", padx=(12, 4))
        self.select_none = ttk.Button(selection_bar, text="Clear selection", command=lambda: self.select_documents(False))
        self.select_none.pack(side="left")
        list_frame = ttk.Frame(self.document_selector)
        list_frame.pack(fill="x", pady=(4, 0))
        self.document_canvas = tk.Canvas(list_frame, height=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.document_canvas.yview)
        self.document_canvas.configure(yscrollcommand=scrollbar.set)
        self.document_canvas.pack(side="left", fill="x", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.document_rows = ttk.Frame(self.document_canvas)
        row_window = self.document_canvas.create_window((0, 0), window=self.document_rows, anchor="nw")
        self.document_rows.bind("<Configure>", lambda event: self.document_canvas.configure(
            scrollregion=self.document_canvas.bbox("all")))
        self.document_canvas.bind("<Configure>", lambda event: self.document_canvas.itemconfigure(row_window, width=event.width))
        self.document_canvas.bind("<MouseWheel>", self.scroll_documents)
        ttk.Label(page, text="Enter keywords or a question. For an overview, try “What is the main takeaway?”").pack(anchor="w")
        self.question = ScrolledText(page, height=3, wrap="word", font=("", 11))
        self.question.pack(fill="x", pady=6)
        self.question.bind("<<Modified>>", self.question_changed)
        actions = ttk.Frame(page)
        actions.pack(fill="x", pady=6)
        self.start = ttk.Button(actions, text="Find passages", command=self.start_review, state="disabled")
        self.start.pack(side="left")
        self.ai = ttk.Button(actions, text="Ask local AI…", command=self.ask_ai, state="disabled")
        self.ai.pack(side="left", padx=(8, 0))
        self.export = ttk.Button(actions, text="Save review", command=self.save_review, state="disabled")
        self.export.pack(side="left", padx=8)
        self.status = tk.StringVar(value="Ready")
        ttk.Label(page, textvariable=self.status, wraplength=950).pack(anchor="w", pady=6)
        split = ttk.Panedwindow(page, orient="horizontal")
        split.pack(fill="both", expand=True)
        findings = ttk.Frame(split)
        ttk.Label(findings, text="Findings", font=("", 12, "bold")).pack(anchor="w")
        self.findings = ScrolledText(findings, wrap="word", width=48, state="disabled")
        self.findings.pack(fill="both", expand=True)
        split.add(findings, weight=1)
        evidence = ttk.Frame(split, padding=(12, 0, 0, 0))
        ttk.Label(evidence, text="Source evidence", font=("", 12, "bold")).pack(anchor="w")
        self.sources = tk.Listbox(evidence, height=5, exportselection=False)
        self.sources.pack(fill="x")
        self.sources.bind("<<ListboxSelect>>", self.inspect)
        self.passage = ScrolledText(evidence, wrap="word", width=42, state="disabled")
        self.passage.pack(fill="both", expand=True)
        split.add(evidence, weight=1)
        ttk.Label(page, text="Check cited passages before relying on findings. Saved reviews include excerpts.").pack(anchor="w", pady=(8, 0))

    @staticmethod
    def set_text(widget, value):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def question_changed(self, event=None):
        if self.question.edit_modified():
            self.question.edit_modified(False)
            self.invalidate()

    def invalidate(self):
        self.result, self.citations = None, []
        self.status.set("Ready")
        self.set_text(self.findings, "")
        self.set_text(self.passage, "")
        self.sources.delete(0, "end")
        self.export.configure(state="disabled")
        selected = self.selected_paths()
        self.files.set(f"{len(selected)} of {len(self.paths)} documents selected" if self.paths else
                       "Choose PDF, TXT or MD files. No fixed document or file-size cap.")
        valid = selected and self.question.get("1.0", "end").strip() and not self.busy
        self.start.configure(state="normal" if valid else "disabled")
        self.ai.configure(state=self.start["state"])

    def selected_paths(self):
        return [path for path in self.paths if self.document_vars[path].get()]

    def scroll_documents(self, event):
        self.document_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def set_documents(self, paths):
        previous = self.document_vars
        self.paths = list(dict.fromkeys(paths))
        self.document_vars = {path: previous[path] if path in previous else tk.BooleanVar(value=True)
                              for path in self.paths}
        for child in self.document_rows.winfo_children():
            child.destroy()
        self.document_checks = []
        names = [Path(path).name for path in self.paths]
        for path in self.paths:
            label = Path(path).name
            if names.count(label) > 1:
                label += f" — {Path(path).parent}"
            checkbox = ttk.Checkbutton(self.document_rows, text=label,
                variable=self.document_vars[path], command=self.invalidate)
            checkbox.pack(anchor="w", fill="x")
            checkbox.bind("<MouseWheel>", self.scroll_documents)
            self.document_checks.append(checkbox)
        self.document_canvas.configure(height=min(len(self.paths), 6) * 24)
        self.document_canvas.yview_moveto(0)
        self.corpus_cache = None
        self.invalidate()

    def select_documents(self, selected):
        for variable in self.document_vars.values():
            variable.set(selected)
        self.invalidate()

    def choose_documents(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="Choose documents",
            filetypes=[("Documents", "*.pdf *.txt *.md")])
        if not paths:
            return
        self.set_documents(self.paths + list(paths))

    def clear_review(self):
        self.set_documents([])
        self.question.delete("1.0", "end")
        self.files.set("Choose PDF, TXT or MD files. No fixed document or file-size cap.")
        self.status.set("Ready")
        self.invalidate()

    def set_busy(self, busy):
        self.busy = busy
        self.update_button.configure(state="disabled" if busy else "normal")
        for widget in (self.add, self.clear, self.start, self.ai, self.select_all, self.select_none, *self.document_checks):
            widget.configure(state="disabled" if busy else "normal")
        self.question.configure(state="disabled" if busy else "normal")
        if not busy:
            valid = self.selected_paths() and self.question.get("1.0", "end").strip()
            self.start.configure(state="normal" if valid else "disabled")
        self.ai.configure(state=self.start["state"])
        self.export.configure(state="normal" if self.result and not busy else "disabled")

    def ask_ai(self):
        if self.busy:
            return
        if len(self.question.get("1.0", "end").strip()) > 2000:
            self.status.set("Use a question of up to 2,000 characters.")
            return
        if self.launcher.STATE["status"] == "ready":
            self.start_review(use_ai=True)
        else:
            self.begin_setup()

    def start_review(self, use_ai=False):
        question = self.question.get("1.0", "end").strip()
        paths = self.selected_paths()
        if not paths or not question or len(question) > 2000:
            self.status.set("Check at least one document and enter a question of up to 2,000 characters.")
            return
        self.invalidate()
        self.set_busy(True)
        self.status.set("Reviewing with local AI…" if use_ai else "Finding passages…")
        def work():
            try:
                from agent import review
                from corpus import Corpus
                signature = tuple((p, Path(p).stat().st_size, Path(p).stat().st_mtime_ns) for p in paths)
                if not self.corpus_cache or self.corpus_cache[0] != signature:
                    self.corpus_cache = (signature, Corpus.from_paths(paths, max_documents=None,
                        max_file_bytes=None, max_pages=None, max_passages=None))
                provider = None
                if use_ai:
                    from providers import Ollama
                    provider = Ollama(self.launcher.MODEL, port=11435)
                result = review(self.corpus_cache[1], question, provider)
                if use_ai and result.get("stop_reason") == "error":
                    self.launcher.stop_children()
                    self.launcher.update("idle", "Ready")
                self.events.put(("result", result))
            except Exception as error:
                self.events.put(("error", str(error)))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        with self.launcher.LOCK:
            state = dict(self.launcher.STATE)
        if self.preparing:
            if state["status"] == "working":
                self.status.set(state["message"])
            else:
                self.setup_finished(state)
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "result":
                    self.show_result(value)
                elif kind == "update_check":
                    self.offer_update(value)
                elif kind == "update_progress":
                    self.status.set(value)
                elif kind == "update_ready":
                    self.finish_update(value)
                    return
                elif kind == "update_error":
                    self.updating = False
                    self.update_button.configure(state="normal")
                    if self.review_page.winfo_manager():
                        self.set_busy(False)
                    messagebox.showinfo("App updates", value, parent=self.root)
                else:
                    self.set_busy(False)
                    self.status.set(value)
        except queue.Empty:
            pass
        self.poll_id = self.root.after(100, self.poll)

    def check_updates(self):
        if self.busy or self.updating or self.launcher.STATE["status"] == "working":
            return
        self.updating = True
        if self.review_page.winfo_manager():
            self.set_busy(True)
        self.update_button.configure(state="disabled")
        def work():
            try:
                import updates
                self.events.put(("update_check", updates.check(self.launcher.ROOT, self.launcher.PLATFORM)))
            except Exception as error:
                self.events.put(("update_error", str(error)))
        threading.Thread(target=work, daemon=True).start()

    def offer_update(self, info):
        self.updating = False
        if self.review_page.winfo_manager():
            self.set_busy(False)
        self.update_button.configure(state="normal")
        if not info:
            messagebox.showinfo("App updates", "You're up to date.", parent=self.root)
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Update available")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        ttk.Label(dialog, text=f"{info['version'].replace('local-preview-', '')} is available.", padding=20).pack()
        ttk.Label(dialog, text="The app will restart. Save your review first.").pack(padx=20)
        buttons = ttk.Frame(dialog, padding=20)
        buttons.pack()
        def install():
            dialog.destroy()
            self.install_update(info)
        ttk.Button(buttons, text="Install", command=install).pack(side="left", padx=6)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left", padx=6)
        dialog.grab_set()

    def install_update(self, info):
        self.updating = True
        self.set_busy(True)
        self.update_button.configure(state="disabled")
        def work():
            try:
                import updates
                destination = updates.prepare(info, self.launcher.DATA, self.launcher.PLATFORM,
                    self.launcher.extract, lambda text: self.events.put(("update_progress", text)), self.launcher.CANCELLED)
                self.events.put(("update_ready", destination))
            except Exception:
                self.events.put(("update_error", "Couldn't install the update. Your current app is unchanged. Try again when online."))
        threading.Thread(target=work, daemon=True).start()

    def finish_update(self, destination):
        import updates
        try:
            self.launcher.stop_children()
            self.launcher.update("idle", "Ready")
            updates.activate(self.launcher.DATA, self.launcher.ROOT, destination, self.launcher.PLATFORM)
        except Exception as error:
            self.events.put(("update_error", str(error)))
            self.launcher.update("idle", "Ready")
            self.poll_id = self.root.after(100, self.poll)
            return
        self.close()

    def show_result(self, result):
        self.result = result
        self.set_busy(False)
        answer = result.get("answer")
        if not answer:
            self.status.set(result.get("clarification") or result.get("error") or
                            "Review budget reached. Try selecting one document or narrowing the question.")
            return
        excerpts = result.get("answer_kind") == "source_excerpts"
        if excerpts:
            self.status.set("Source excerpts · No AI used" if answer["claims"] else
                            "No close keyword matches. Try fewer terms or ask local AI.")
        else:
            self.status.set("Local AI · " + answer["status"].replace("_", " ").capitalize())
        lines = []
        for number, claim in enumerate(answer["claims"], 1):
            lines.append(f"{number}. {claim['text']}")
            for citation in claim["evidence"]:
                self.citations.append(citation)
                label = f"[{len(self.citations)}] {citation['source_name']} · page {citation['pdf_page']}"
                self.sources.insert("end", label)
                lines.append(label)
            lines.append("")
        document_coverage = result.get("document_coverage", {})
        if document_coverage and excerpts:
            lines.append(f"Excerpts from {document_coverage['cited']} of {document_coverage['total']} documents.")
            if document_coverage["not_cited"]:
                lines += ["No close keyword match", *document_coverage["not_cited"]]
        elif document_coverage:
            lines += [f"Passages available: {document_coverage['in_context']}/{document_coverage['total']} selected documents. "
                      f"Cited: {document_coverage['cited']}/{document_coverage['total']}."]
            if document_coverage.get("not_cited"):
                lines += ["No citations in this answer:", *document_coverage["not_cited"]]
        if answer["unanswered_parts"]:
            lines += ["", "Not fully answered:", *answer["unanswered_parts"]]
        if result.get("workflow"):
            lines += ["", "Review steps", " → ".join(result["workflow"])]
        if result.get("coverage_check") == "unavailable":
            lines += ["", "Final answer check was unavailable. Check the cited passages."]
        self.set_text(self.findings, "\n".join(lines))
        if self.citations:
            self.sources.selection_set(0)
            self.inspect()

    def inspect(self, event=None):
        selected = self.sources.curselection()
        if selected and selected[0] < len(self.citations):
            citation = self.citations[selected[0]]
            self.set_text(self.passage, citation["passage_text"])
            if self.result.get("answer_kind") == "source_excerpts":
                excerpt = self.result["answer"]["claims"][selected[0]]["text"]
                offset = citation["passage_text"].find(excerpt)
                if offset >= 0:
                    start = f"1.0 + {offset} chars"
                    self.passage.tag_configure("excerpt", background="#ffecaa", foreground="#17243b")
                    self.passage.tag_add("excerpt", start, f"{start} + {len(excerpt)} chars")
                    self.passage.see(start)

    def save_review(self):
        if self.result:
            path = filedialog.asksaveasfilename(parent=self.root, title="Save review",
                initialfile="document-review.json", defaultextension=".json", filetypes=[("JSON", "*.json")])
            if path:
                try:
                    Path(path).write_text(json.dumps(self.result, ensure_ascii=False, indent=2), encoding="utf-8")
                except OSError as error:
                    messagebox.showerror("Could not save", str(error), parent=self.root)

    def close(self):
        self.launcher.CANCELLED.set()
        self.launcher.stop_children()
        self.root.after_cancel(self.poll_id)
        self.root.destroy()


def run_window(launcher=None):
    if launcher is None:
        import launcher
    sys.path.insert(0, str(launcher.ROOT / "app"))
    root = tk.Tk()
    ReviewWindow(root, launcher)
    root.mainloop()
