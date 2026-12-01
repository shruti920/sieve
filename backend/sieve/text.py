"""Text helpers: turn job-board HTML into clean text, and fingerprint content."""

from __future__ import annotations

import hashlib
import html
import re

from selectolax.lexbor import LexborHTMLParser as HTMLParser

_BLOCK_TAGS = ("p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol")


def html_to_text(raw: str | None) -> str:
    """HTML -> readable plain text that keeps line breaks between blocks.

    Keeping line breaks matters later: we'll give each line an id so the LLM
    can cite "JD line 14" when it explains a match.
    """
    if not raw:
        return ""
    # Greenhouse sends HTML that is itself HTML-escaped (&lt;p&gt;), so unescape first.
    if "&lt;" in raw:
        raw = html.unescape(raw)
    tree = HTMLParser(raw)
    for tag in ("script", "style"):
        for node in tree.css(tag):
            node.decompose()
    for tag in _BLOCK_TAGS:
        for node in tree.css(tag):
            node.insert_after("\n")
    for node in tree.css("li"):
        node.insert_before("- ")
    text = tree.text(separator="") if tree.body else tree.text()
    return normalize_whitespace(text)


def normalize_whitespace(text: str) -> str:
    text = text.replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):  # collapse runs of blank lines into one
            out.append(line)
    return "\n".join(out).strip()


def content_hash(*parts: str | None) -> str:
    """A fingerprint of the content we care about.

    We hash only meaningful fields (title, location, description...), not the
    ATS's own `updated_at`, because boards bump timestamps without changing
    the job. Same hash = nothing to re-process (no new embedding, no LLM call).
    """
    h = hashlib.sha256()
    for p in parts:
        h.update(normalize_whitespace(p or "").lower().encode("utf-8"))
        h.update(b"\x1f")  # separator so ("ab","c") != ("a","bc")
    return h.hexdigest()
