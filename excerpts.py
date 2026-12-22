"""Extractive, model-free review. Each excerpt is a substring of one indexed passage."""
import re

from evidence_search import tokenize

_OVERVIEW = re.compile(
    r"\b(?:summari[sz]e|summary|overview|takeaways?|big picture|gist|"
    r"(?:main|key|central|major|principal|big) (?:ideas?|points?|contributions?|findings?|results?|lessons?|arguments?)|"
    r"what (?:are|is) .{0,45}about(?=\s*[?.]?$)|what .{0,30}(?:learn|teach|tell us))\b", re.I)
_FILLER = set("""
    please show give tell explain find mention mentions paper papers article articles
    documents document files file report reports say says said study studies me us
    compare comparison regarding about using evidence cite sources source any all each
    both discuss described reported compared describe plain language everyday
    words regarding author authors you your they them there between among their
    establish details information according my provide search
""".split())
_SECTION = re.compile(r"\b(?:abstract|executive summary|conclusions?|summary|key findings)\b[:.]?\s*", re.I)
_CONTRIBUTION = re.compile(
    r"\b(?:we (?:also |here |further )?(?:found|show|present|designed|identified|demonstrate|observed|propose|mapped|developed|report|generated|conclude|argue|parcellated)|"
    r"(?:this|the present) (?:work|study|review|paper|report) (?:provides|shows|presents|concludes|finds|demonstrates)|"
    r"our (?:results|findings)|in conclusion|taken together|in summary|it is now clear|"
    r"the resulting|hence|therefore|we conclude)\b", re.I)
_BACK_MATTER = re.compile(r"\b(?:References|REFERENCES|Bibliography|BIBLIOGRAPHY)\b(?=\s+(?:[A-Z0-9\[]|$))")
_META = re.compile(r"@|https?://|doi:|copyright|all rights reserved|creative commons|"
                   r"\b(?:university|correspondence|received|accepted|funding|references|bibliography)\b", re.I)


def _sentences(text):
    """Keep offsets so even neighboring text comes straight from the source."""
    for match in re.finditer(r"\S.*?(?:[.!?](?=\s+[A-Z0-9])|$)", text):
        sentence = match.group()
        if len(sentence) < 30 or len(sentence) > 700 or _META.search(sentence):
            continue
        yield match.start(), match.end(), sentence


def _overview(passages):
    candidates = []
    abstract_until = -1
    for i, p in enumerate(passages):
        text = p["text"]
        if _BACK_MATTER.search(text):
            text = _BACK_MATTER.split(text)[0]
        section = _SECTION.search(text)
        if section and section.group().lower().startswith("abstract") and p["pdf_page"] <= 2:
            abstract_until = i + 2
        if not text or (p["pdf_page"] > 2 and not section):
            if _BACK_MATTER.search(p["text"]):
                break
            continue
        body = text[section.end():] if section else text
        sentences = list(_sentences(body))
        for n, (start, end, sentence) in enumerate(sentences):
            if not sentence[0].isupper() or not sentence.endswith((".", "!", "?")):
                continue
            score = (5 if _CONTRIBUTION.search(sentence) else 0) + (3 if i <= abstract_until else int(bool(section)))
            if p["pdf_page"] == 1:
                score += 1
            if len(sentence.split()) < 9:
                score -= 2
            # Include the next sentence only when it is adjacent in the same passage.
            if n + 1 < len(sentences):
                nxt, stop, following = sentences[n + 1]
                if not body[end:nxt].strip() and following.endswith((".", "!", "?")) and stop - start <= 540:
                    end = stop
            candidates.append((score, p, body[start:end]))
        if _BACK_MATTER.search(p["text"]):
            break
    if candidates:
        _, passage, excerpt = max(candidates, key=lambda item: item[0])
        return dict(passage, excerpt=excerpt)
    # Short notes and unstructured reports sometimes contain no complete sentences.
    opening = passages[0]
    return dict(opening, excerpt=opening["text"][:480])


def _match(index, terms):
    # Use the direct BM25 index. Table expansion can otherwise return a table
    # for unrelated queries just because the user asked for a comparison.
    minimum = (2 * len(terms) + 2) // 3
    matches = []
    for p in index.search(" ".join(terms), top_k=10):
        if len(p["matched_terms"]) < minimum:
            continue
        before = _BACK_MATTER.split(p["text"])[0]
        if len(terms.intersection(tokenize(before))) >= minimum:
            matches.append(p)
    if not matches:
        return None
    passage = max(matches, key=lambda p: (len(p["matched_terms"]), p["score"]))
    text = _BACK_MATTER.split(passage["text"])[0]
    if len(text) <= 520:
        return dict(passage, excerpt=text)
    spans = list(_sentences(text))
    if spans:
        start, end, sentence = max(spans, key=lambda s: len(terms.intersection(tokenize(s[2]))))
        if len(terms.intersection(tokenize(sentence))) >= minimum:
            return dict(passage, excerpt=text[start:end])
    first = next((m.start() for m in re.finditer(r"[^\W_]+", text)
                  if m.group().casefold() in terms), 0)
    start = max(0, first - 120)
    return dict(passage, excerpt=text[start:start + 480])


def select_excerpts(corpus, question):
    overview = bool(_OVERVIEW.search(question))
    terms = set(tokenize(question)) - _FILLER
    selected = []
    for identity, data in corpus.documents.items():
        hit = _overview(data["passages"]) if overview else _match(corpus.indexes[identity], terms)
        if hit:
            selected.extend(corpus._annotate(identity, [hit]))
    return selected, {"action": "overview" if overview else "keyword_search",
                      "document_ids": list(corpus.documents), "passage_ids": [p["id"] for p in selected]}
