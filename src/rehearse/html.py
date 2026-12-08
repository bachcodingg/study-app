"""Small helpers for the two local web pages: escaping, light Markdown and maths."""

from __future__ import annotations

import html
import re

_KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.22/dist"
HEAD = f"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="{_KATEX}/katex.min.css" crossorigin="anonymous"
  integrity="sha384-5TcZemv2l/9On385z///+d7MSYlvIEw9FuZTIdZ14vJLqWphw7e7ZPuOiCHJcFCP">
<script defer src="{_KATEX}/katex.min.js" crossorigin="anonymous"
  integrity="sha384-cMkvdD8LoxVzGF/RPUKAcvmm49FQ0oxwDF3BGKtDXcEc+T1b2N+teh/OJfpU0jr6"></script>
<script defer src="{_KATEX}/contrib/auto-render.min.js" crossorigin="anonymous"
  integrity="sha384-hCXGrW6PitJEwbkoStFjeJxv+fSOOQKOPbJxSfM6G5sWZjAyWhXiTIIAmQqnlLlh"
  onload="renderMathInElement(document.body, {{delimiters: [
    {{left: '$', right: '$', display: false}}]}})"></script>"""


def escape(text: str) -> str:
    return html.escape(text, quote=True)


def inline(text: str) -> str:
    """Escape text and apply **bold** and *emphasis*, leaving $maths$ alone."""
    parts = re.split(r"(\$[^$]*\$)", text)
    for i, part in enumerate(parts):
        parts[i] = escape(part)
        if i % 2 == 0:
            parts[i] = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", parts[i])
            parts[i] = re.sub(r"\*(.+?)\*", r"<em>\1</em>", parts[i])
    return "".join(parts)


def paragraphs(text: str) -> str:
    blocks = re.split(r"\n\s*\n", text.strip())
    return "".join(f"<p>{inline(block)}</p>" for block in blocks)
