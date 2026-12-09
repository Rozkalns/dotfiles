"""Find text that GitLab Markdown would turn into a reference chip.

GitLab links `~N` (label), `#N` (issue), `!N` (merge request), `%N` (milestone),
`&N` (epic) and `$N` (snippet) anywhere in a comment, as soon as the target
exists. Prose like "~70 ms" then renders as an unrelated label. Code spans and
fenced blocks are never linked, so they are ignored here.
"""

import re

_FENCED = re.compile(r"^(`{3,}|~{3,}).*?^\1[ \t]*$", re.MULTILINE | re.DOTALL)
_INLINE = re.compile(r"(`+)(?:(?!\1).)+?\1", re.DOTALL)
# Not after a word char, `/` or `\` (escaped), so paths and URLs stay out.
_REF = re.compile(r"(?<![\w/\\])([~#!%&$])(\d+)\b")

ALLOW_FLAG = "--allow-refs"


def _blank(match: re.Match) -> str:
    # Keep the length so the reported context stays aligned with the original text.
    return re.sub(r"[^\n]", " ", match.group(0))


def find_autolink_refs(body: str) -> list[str]:
    """Each reference found outside code, with a few words of context around it."""
    text = _INLINE.sub(_blank, _FENCED.sub(_blank, body))
    hits = []
    for m in _REF.finditer(text):
        start, end = max(m.start() - 25, 0), min(m.end() + 25, len(body))
        context = body[start:end].replace("\n", " ").strip()
        hits.append(f"{m.group(0)}  in  “…{context}…”")
    return hits


def report(label: str, hits: list[str]) -> None:
    print(f"  ⛔ {label}: GitLab would turn these into reference chips:")
    for h in hits:
        print(f"       {h}")


def print_fix_hint() -> None:
    print("     Write prose instead (\"about 70 ms\", \"item 3\"), wrap it in backticks,")
    print(f"     or pass {ALLOW_FLAG} when the reference is intended (e.g. !6503).")
