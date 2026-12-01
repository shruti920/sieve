"""Split a job description into sections and keep only the useful ones.

Why: a typical posting is ~1,600 tokens, but the parts that say what the job
*is* (role, responsibilities, qualifications) are maybe a third of that. The
rest is "About us", benefits and legal text, which is the same for every job at
that company. It's noise for matching, wastes the embedding model's 512-token
window, and wastes LLM tokens (our scarcest resource).

Heuristic: a "heading" is a short line (<= 8 words, no full stop). Each
heading is classified KEEP / DROP by keywords; the text under it inherits that.
"""

from __future__ import annotations

import re

_KEEP = re.compile(
    r"role|responsibilit|what you.?(ll|will)|you will|in this role|day.to.day|your impact|"
    r"qualification|requirement|looking for|who you are|you (have|bring|are|might)|what you bring|"
    r"experience|skills|good fit|nice to have|bonus|good to have|preferred|must|"
    r"job description|overview|the opportunity|about the team|tech stack|what we need", re.I)
_DROP = re.compile(
    r"^about\b|company description|who we are|why (join|work|us)|why [a-z]+\?|what we offer|"
    r"benefit|perks|compensation|salary|pay range|equal opportunit|\beeo\b|inclusion|diversity|"
    r"additional information|^location|supports|our (values|culture|mission|story)|life at|"
    r"privacy|accommodation|how we work|the [a-z]+ experience|disclaimer", re.I)


def _is_heading(line: str) -> bool:
    s = line.strip()
    return (0 < len(s) <= 70 and len(s.split()) <= 8 and not s.startswith("-")
            and not s.endswith(".") and not s.endswith(","))


def useful_text(description: str, max_chars: int = 2500) -> str:
    """The role/requirements part of a posting. Falls back to the start of the
    full text if no section headings are recognised."""
    kept: list[str] = []
    mode = "intro"  # text before the first heading
    intro: list[str] = []
    found_keep = False
    for line in description.splitlines():
        if _is_heading(line):
            h = line.strip().rstrip(":?").strip()
            if _KEEP.search(h):         # check KEEP first: "About the role" is useful
                mode, found_keep = "keep", True
                kept.append(h + ":")
                continue
            if _DROP.search(h):
                mode = "drop"
                continue
        if mode == "keep":
            kept.append(line)
        elif mode == "intro":
            intro.append(line)
    text = "\n".join(kept if found_keep else intro or description.splitlines())
    text = re.sub(r"\n{2,}", "\n", text).strip() or description
    return text[:max_chars]


def job_card(title: str, company: str, department: str | None, location: str | None,
             description: str, max_chars: int = 2500) -> str:
    """Compact text that represents a job for embedding and for the LLM."""
    head = f"{title} at {company}"
    if department:
        head += f" ({department})"
    if location:
        head += f". Location: {location}"
    return f"{head}.\n{useful_text(description, max_chars)}"
