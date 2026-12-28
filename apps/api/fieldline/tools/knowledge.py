from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Okapi

from fieldline.config import get_settings

_INDEX: dict[str, tuple[BM25Okapi, list["Chunk"]]] = {}


@dataclass
class Chunk:
    network: str
    doc: str
    section: str
    text: str


def _tokenize(text: str) -> list[str]:
    return [token.lower() for token in text.replace("#", " ").replace("/", " ").split() if token]


def _load_network(network: str) -> tuple[BM25Okapi, list[Chunk]]:
    if network in _INDEX:
        return _INDEX[network]
    root: Path = get_settings().knowledge_dir / network
    chunks: list[Chunk] = []
    if root.exists():
        for path in sorted(root.glob("*.md")):
            current = "Overview"
            buffer: list[str] = []
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("## "):
                    if buffer:
                        chunks.append(
                            Chunk(network, path.name, current, "\n".join(buffer).strip())
                        )
                        buffer = []
                    current = line[3:].strip()
                else:
                    buffer.append(line)
            if buffer:
                chunks.append(Chunk(network, path.name, current, "\n".join(buffer).strip()))
    tokenized = [_tokenize(f"{chunk.section} {chunk.text}") for chunk in chunks] or [["empty"]]
    index = BM25Okapi(tokenized)
    _INDEX[network] = (index, chunks or [Chunk(network, "empty", "empty", "")])
    return _INDEX[network]


def search_knowledge(query: str, network: str, k: int = 4) -> list[dict]:
    index, chunks = _load_network(network)
    scores = index.get_scores(_tokenize(query))
    ranked = sorted(zip(scores, chunks), key=lambda item: item[0], reverse=True)
    hits = []
    for score, chunk in ranked[:k]:
        if score <= 0:
            continue
        hits.append(
            {
                "doc": chunk.doc,
                "section": chunk.section,
                "text": chunk.text[:900],
                "score": round(float(score), 3),
            }
        )
    return hits
