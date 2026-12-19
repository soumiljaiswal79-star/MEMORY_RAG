"""Pure-Python BM25 Okapi keyword search (zero native dependencies)."""

import math
import re
from collections import Counter

_TOK_RE = re.compile(r"[a-zA-Z0-9\+\#\.]{2,}")
_STOP = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "have", "been",
    "will", "you", "your", "about", "what", "when", "how", "let", "lets", "can", "into",
    "not", "but", "our", "its", "they", "them", "his", "her", "all", "has", "had",
}


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOK_RE.findall(text or "") if t.lower() not in _STOP]


class BM25Index:
    def __init__(self, docs: list[tuple[str, str]], k1: float = 1.5, b: float = 0.75):
        self.doc_ids: list[str] = []
        self.doc_lens: list[int] = []
        self.term_freqs: list[Counter[str]] = []
        self.doc_freqs: Counter[str] = Counter()
        self.k1 = k1
        self.b = b

        for doc_id, text in docs:
            toks = tokenize(text)
            self.doc_ids.append(doc_id)
            self.doc_lens.append(len(toks))
            tf = Counter(toks)
            self.term_freqs.append(tf)
            for term in tf:
                self.doc_freqs[term] += 1

        self.num_docs = len(docs)
        self.avg_dl = (sum(self.doc_lens) / self.num_docs) if self.num_docs else 1.0

    def search(self, query: str, top_k: int = 10) -> list[tuple[str, float]]:
        if not self.num_docs:
            return []
        q_toks = tokenize(query)
        if not q_toks:
            return []

        scores: list[tuple[str, float]] = []
        for idx, doc_id in enumerate(self.doc_ids):
            score = 0.0
            dl = self.doc_lens[idx]
            tf_map = self.term_freqs[idx]
            for term in q_toks:
                tf = tf_map.get(term, 0)
                if tf == 0:
                    continue
                df = self.doc_freqs.get(term, 0)
                idf = math.log(1.0 + (self.num_docs - df + 0.5) / (df + 0.5))
                denom = tf + self.k1 * (1.0 - self.b + self.b * (dl / max(self.avg_dl, 1e-6)))
                score += idf * ((tf * (self.k1 + 1.0)) / max(denom, 1e-6))
            if score > 0:
                scores.append((doc_id, score))

        if not scores:
            return []
        max_s = max(s for _, s in scores)
        normed = [(doc_id, round(s / max_s, 4)) for doc_id, s in scores]
        normed.sort(key=lambda x: x[1], reverse=True)
        return normed[:top_k]
