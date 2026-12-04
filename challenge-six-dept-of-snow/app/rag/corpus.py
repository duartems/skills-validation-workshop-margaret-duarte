"""Local Policy Corpus Manager and Retrieval Engine for synthetic ADS SOPs."""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path
import re

POLICY_DIR = Path(__file__).parent / "policies"

STOP_WORDS = frozenset({
    "what", "is", "the", "for", "in", "and", "of", "to", "are", "on", "a", "an",
    "at", "by", "from", "how", "when", "where", "which", "with", "or", "as", "be",
    "can", "do", "does", "if", "must", "under", "per", "into", "their", "about",
    "policy", "question", "rules", "rule", "check", "requirements", "requirement",
    "pull", "guideline", "guidelines", "info", "information"
})


@dataclasses.dataclass
class PolicyChunk:
    doc_id: str
    section: str
    title: str
    full_citation: str
    text: str
    score: float = 0.0


def _tokenize(text: str) -> list[str]:
    """Simple lowercase word tokenizer."""
    return [w.lower() for w in re.findall(r"\b[a-zA-Z0-9_\-\.§]+\b", text)]


class PolicyCorpusManager:
    """Manages parsing, chunking, and semantic BM25/cosine retrieval over ADS SOPs."""

    def __init__(self, policy_dir: Path | str | None = None) -> None:
        self.policy_dir = Path(policy_dir) if policy_dir else POLICY_DIR
        self.chunks: list[PolicyChunk] = []
        self.chunk_tokens: list[list[str]] = []
        self.doc_freqs: dict[str, int] = {}
        self.total_docs: int = 0
        self.avg_doc_len: float = 0.0
        self._load_and_index()

    def _load_and_index(self) -> None:
        self.chunks = []
        if not self.policy_dir.exists():
            return

        for fpath in sorted(self.policy_dir.glob("*.md")):
            with open(fpath, "r", encoding="utf-8") as f:
                content = f.read()
                self._parse_document(content, fpath.stem)

        self.total_docs = len(self.chunks)
        if self.total_docs == 0:
            return

        self.chunk_tokens = [_tokenize(f"{c.doc_id} {c.section} {c.title} {c.text}") for c in self.chunks]
        self.avg_doc_len = sum(len(toks) for toks in self.chunk_tokens) / float(self.total_docs)

        # Compute document frequencies for BM25
        self.doc_freqs = {}
        for toks in self.chunk_tokens:
            unique_words = set(toks)
            for w in unique_words:
                self.doc_freqs[w] = self.doc_freqs.get(w, 0) + 1

    def _parse_document(self, content: str, default_doc_id: str) -> None:
        lines = content.splitlines()
        doc_id = default_doc_id
        doc_title = default_doc_id

        # Extract doc id and title from top header
        for line in lines[:10]:
            if line.startswith("# "):
                doc_title = line[2:].strip()
            elif "**Document ID**:" in line:
                doc_id = line.split("**Document ID**:")[1].strip().split()[0]

        # Match markdown ### and #### headers
        section_pattern = re.compile(r"^(#{3,4})\s+(Section\s+[\d\.]+.*?)$", re.MULTILINE)
        splits = list(section_pattern.finditer(content))

        if not splits:
            self.chunks.append(
                PolicyChunk(
                    doc_id=doc_id,
                    section="1.0",
                    title=doc_title,
                    full_citation=f"[POLICY: {doc_id} §1.0]",
                    text=content.strip(),
                )
            )
            return

        for i, match in enumerate(splits):
            header_level = len(match.group(1))
            header_text = match.group(2).strip()
            start_pos = match.end()
            end_pos = splits[i + 1].start() if i + 1 < len(splits) else len(content)
            body_text = content[start_pos:end_pos].strip()

            # Skip parent section headers that have no body of their own (e.g. ### Section 2.0 when #### 2.1 follows)
            if header_level == 3 and i + 1 < len(splits) and len(splits[i + 1].group(1)) == 4 and len(body_text) < 40:
                continue

            sec_match = re.match(r"Section\s+([\d\.]+)\s*:?\s*(.*)", header_text)
            if sec_match:
                section_num = sec_match.group(1).rstrip(".")
                section_title = sec_match.group(2).strip() or header_text
            else:
                section_num = f"{i+1}.0"
                section_title = header_text

            full_text = f"{header_text}\n{body_text}"
            self.chunks.append(
                PolicyChunk(
                    doc_id=doc_id,
                    section=section_num,
                    title=section_title,
                    full_citation=f"[POLICY: {doc_id} §{section_num}]",
                    text=full_text,
                )
            )

    def search(
        self,
        query: str,
        top_k: int = 3,
        min_confidence: float = 0.50,
    ) -> list[PolicyChunk]:
        """Performs BM25 + keyword relevance scoring over policy chunks."""
        if not self.chunks:
            return []

        all_tokens = _tokenize(query)
        if not all_tokens:
            return []

        content_tokens = [t for t in all_tokens if t not in STOP_WORDS]
        if not content_tokens:
            content_tokens = all_tokens

        scores: list[tuple[float, PolicyChunk]] = []
        k1 = 1.5
        b = 0.75

        for idx, chunk in enumerate(self.chunks):
            doc_tokens = self.chunk_tokens[idx]
            doc_len = len(doc_tokens)
            doc_token_set = set(doc_tokens)
            score = 0.0

            # Count term frequencies in this document
            tf_dict: dict[str, int] = {}
            for t in doc_tokens:
                tf_dict[t] = tf_dict.get(t, 0) + 1

            matched_content_tokens = 0
            for q in content_tokens:
                if q in doc_token_set:
                    matched_content_tokens += 1
                if q not in tf_dict:
                    continue
                tf = tf_dict[q]
                df = self.doc_freqs.get(q, 0)
                idf = math.log(1.0 + (self.total_docs - df + 0.5) / (df + 0.5))
                tf_comp = (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * (doc_len / self.avg_doc_len)))
                score += idf * tf_comp

                # Section/Doc ID exact match bonus
                if q in chunk.doc_id.lower() or q in chunk.section.lower():
                    score += 3.0

            # Coverage filter: require matching at least 30% of content tokens to prevent irrelevant matches
            coverage = matched_content_tokens / float(len(content_tokens)) if content_tokens else 1.0
            if coverage < 0.30:
                continue

            # target_score = max(3.0, len(content_tokens) * 2.5)
            confidence = min(1.0, (score / 12.0) * (0.5 + 0.5 * coverage))
            if confidence >= min_confidence:
                chunk_copy = dataclasses.replace(chunk, score=confidence)
                scores.append((confidence, chunk_copy))

        scores.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scores[:top_k]]
