"""Help-style Markdown as one reader sees it. Help topics and What's new mark parts for some
readers only: between `::: needs x` and `:::` for people who can x, `::: lacks x` for people who
can't, and `::: phone` or `::: desktop` for one size of screen. The front end reads them the
same way (web/src/help/topics.ts)."""

import re
from collections.abc import Collection
from typing import Literal

Size = Literal["phone", "desktop"]


def readable(text: str, permissions: Collection[str], size: Size = "desktop") -> list[str]:
    """The lines of `text` someone with `permissions` sees on a `size` of screen, without the
    blocks' markers."""
    kept, shown = [], [True]
    for line in text.splitlines():
        if block := re.match(r"^:::\s*(needs|lacks)\s+([a-z_]+)\s*$", line):
            has = block[2] in permissions
            shown.append(shown[-1] and (has if block[1] == "needs" else not has))
        elif screen := re.match(r"^:::\s*(phone|desktop)\s*$", line):
            shown.append(shown[-1] and screen[1] == size)
        elif re.match(r"^:::\s*$", line):
            if len(shown) > 1:
                shown.pop()
        elif shown[-1]:
            kept.append(line)
    return kept
