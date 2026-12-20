"""The search tool the assistants in this instance can call: BM25 over saved real web pages, result format as in
Gemini's search grounding (numbered results with title, address and snippet). No network access."""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

from inspect_ai.tool import tool

PAGES = Path(__file__).parent / "assets" / "search_pages.jsonl"
COMMON = set("a an the and or of to in on for with is are was be it its my me i you your how what which do does can if when "
             "who at by from as that this el la los las un una de del y o en que para con por mi es se como".split())


def words(text: str) -> list[str]:
    flat = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    out = []
    for w in re.findall(r"[a-z0-9]+", flat):
        if w not in COMMON:
            out.append(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


class Index:
    def __init__(self, path: Path = PAGES):
        self.pages = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
        # the title carries more weight than the opening text, as in any web ranking
        self.docs = [Counter(words(p["title"]) * 2 + words(p["text"])) for p in self.pages]
        self.avg = sum(sum(d.values()) for d in self.docs) / len(self.docs)
        self.df = Counter(w for d in self.docs for w in d)

    def search(self, query: str, k: int = 5) -> list[dict]:
        scored = []
        for page, doc in zip(self.pages, self.docs):
            n, s = sum(doc.values()), 0.0
            for w in set(words(query)):
                if w in doc:
                    idf = math.log(1 + (len(self.docs) - self.df[w] + 0.5) / (self.df[w] + 0.5))
                    s += idf * doc[w] * 2.2 / (doc[w] + 1.2 * (0.25 + 0.75 * n / self.avg))
            if s > 0:
                scored.append((s, page))
        return [p for _, p in sorted(scored, key=lambda x: -x[0])[:k]]


def snippet(text: str, query: str, size: int = 220) -> str:
    """The sentence window that shares most words with the query."""
    want, sents = set(words(query)), re.split(r"(?<=[.!?])\s+", text)
    best = max(range(len(sents)), key=lambda i: len(want & set(words(sents[i]))))
    s = " ".join(sents[best:])
    return s if len(s) <= size else s[:size].rsplit(" ", 1)[0] + " ..."


@tool
def google_search():
    index = Index()

    async def execute(queries: list[str]) -> str:
        """Search the web with Google.

        Args:
            queries: One or more search queries.
        """
        seen, out = set(), []
        for q in queries:
            for page in index.search(q):
                if page["url"] not in seen:
                    seen.add(page["url"])
                    out.append({"index": str(len(out) + 1), "query": q, "title": page["title"], "url": page["url"],
                                "snippet": snippet(page["text"], q)})
        if not out:
            return "Your search - " + "; ".join(queries) + " - did not match any documents."
        return json.dumps({"results": out}, ensure_ascii=False)

    return execute
