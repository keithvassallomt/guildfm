"""GuildFM's help, as Mags' manual: the same topics people read in the app (web/src/help/topics),
each as the person asking would see it on a computer, without its screenshots."""

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from guildfm.config import ROOT
from guildfm.permissions import Permission
from guildfm.readable import readable

TOPICS = ROOT / "web" / "src" / "help" / "topics"


@dataclass(frozen=True)
class HelpTopic:
    id: str  # from its file name: requesting.md is "requesting"
    title: str
    summary: str
    needs: str | None  # the permission it takes to read it at all
    pages: tuple[str, ...]  # the app's pages it's the help for, such as /admin/settings
    text: str  # its Markdown, front matter aside

    def readable(self, permissions: frozenset[Permission]) -> bool:
        return self.needs is None or self.needs in permissions


@cache
def topics(folder: Path = TOPICS) -> tuple[HelpTopic, ...]:
    """Every help topic, by file name."""
    found = []
    for path in sorted(folder.glob("*.md")):
        parts = re.match(r"---\n(.*?)\n---\n(.*)$", path.read_text(), re.DOTALL)
        if parts is None:
            continue
        meta = {}
        for line in parts[1].splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
        found.append(
            HelpTopic(
                id=path.stem,
                title=meta.get("title", path.stem),
                summary=meta.get("summary", ""),
                needs=meta.get("needs") or None,
                pages=tuple(page.strip() for page in meta.get("pages", "").split(",") if page),
                text=parts[2],
            )
        )
    return tuple(found)


def read(topic: HelpTopic, permissions: frozenset[Permission]) -> str:
    """A topic as the person would read it on a computer: the parts for other roles and for
    phones left out, screenshots left out, and links to other topics named."""
    kept = []
    for line in readable(topic.text, permissions, "desktop"):
        line = re.sub(r"!\[[^\]]*\]\(shot:[^)]+\)", "", line)
        line = re.sub(r"\[([^\]]+)\]\(topic:([^)]+)\)", r"\1 (help topic \2)", line)
        kept.append(line)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
    return f"# {topic.title}\n\n{text}"
