"""Cited answers: retrieve, augment the prompt, generate, check support.

Report:
    Augmentation and generation, phase 2 of RAG (M3), plus a Self-RAG style
    support check (M3 advanced, M6 misinformation). Every sentence of the answer
    must cite a retrieved chunk id; sentences that cite nothing, or cite an id
    that was not retrieved, are flagged rather than trusted. Feeds the research
    desk chat and the RAG section of the results.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import LLMProvider
from ilqs.rag.prompts import ANSWER_PROMPT, ANSWER_SYSTEM, CHUNK_CLOSE, CHUNK_OPEN
from ilqs.rag.retriever import RetrievedChunk, Retriever

_CITATION = re.compile(r"\[([^\[\]\s]+#\d+)\]")
_TRAILING_CITES = re.compile(r"([.!?])[ \t]*((?:\[[^\[\]\s]+#\d+\][ \t]*)+)")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


class SentenceSupport(BaseModel):
    """One answer sentence and the chunk ids it cites."""

    model_config = ConfigDict(frozen=True)

    sentence: str
    cited: list[str]
    supported: bool


class RagAnswer(BaseModel):
    """A generated answer with its evidence.

    Attributes:
        question: The question asked.
        text: Model answer, verbatim.
        cited_chunk_ids: Valid citations (ids that were retrieved), in first-cited order.
        invalid_citations: Cited ids that were not in the retrieved context.
        retrieved: The chunks placed in the prompt.
        sentences: Per-sentence support check.
        unsupported: Sentences that cite no retrieved chunk.
        status: Provider status; anything but ``ok`` means ``text`` is empty.
    """

    question: str
    text: str
    cited_chunk_ids: list[str] = Field(default_factory=list)
    invalid_citations: list[str] = Field(default_factory=list)
    retrieved: list[RetrievedChunk] = Field(default_factory=list)
    sentences: list[SentenceSupport] = Field(default_factory=list)
    unsupported: list[str] = Field(default_factory=list)
    status: str = "ok"

    @property
    def fully_supported(self) -> bool:
        """True when every sentence cites a retrieved chunk and no citation is invalid."""
        return self.status == "ok" and not self.unsupported and not self.invalid_citations


def build_context(chunks: Sequence[RetrievedChunk]) -> str:
    """Render retrieved chunks between delimiters, each tagged with its id."""
    blocks = [
        f"{CHUNK_OPEN.format(id=rc.chunk.id, title=rc.chunk.title)}\n{rc.chunk.text}\n{CHUNK_CLOSE}"
        for rc in chunks
    ]
    return "\n\n".join(blocks)


def split_sentences(text: str) -> list[str]:
    """Split answer text into sentences (and lines), dropping blanks."""
    return [s.strip() for s in _SENTENCE.split(text) if s and s.strip()]


def check_support(
    text: str, allowed_ids: set[str]
) -> tuple[list[SentenceSupport], list[str], list[str]]:
    """Check each sentence for a citation to an allowed chunk.

    A sentence counts as supported when it cites at least one id in
    ``allowed_ids``. A piece that is only citations (for example ``[a#1]``
    after the full stop, or on its own line) belongs to the sentence before it.

    Returns:
        (per-sentence results, valid ids in first-cited order, invalid ids).
    """
    pieces: list[tuple[str, list[str]]] = []
    # "Claim. [a#1] Next." -> "Claim [a#1]. Next." so the id stays with its claim.
    text = _TRAILING_CITES.sub(lambda m: f" {m.group(2).strip()}{m.group(1)} ", text)
    for sent in split_sentences(text):
        cited = _CITATION.findall(sent)
        if not _CITATION.sub("", sent).strip(" .;,"):
            if pieces:
                pieces[-1][1].extend(cited)
            continue
        pieces.append((sent, cited))
    results: list[SentenceSupport] = []
    valid: list[str] = []
    invalid: list[str] = []
    for sent, cited in pieces:
        for c in cited:
            bucket = valid if c in allowed_ids else invalid
            if c not in bucket:
                bucket.append(c)
        ok = any(c in allowed_ids for c in cited)
        results.append(SentenceSupport(sentence=sent, cited=cited, supported=ok))
    return results, valid, invalid


class RagAnswerer:
    """Answers questions from the notes with chunk-level citations.

    Args:
        retriever: Supplies context chunks.
        provider: Generates the answer.
        k: Chunks placed in the prompt.
        mode: Retrieval mode passed to ``Retriever.retrieve``.

    Report:
        Cited question answering over the research notes (M3).
    """

    def __init__(
        self, retriever: Retriever, provider: LLMProvider, k: int = 5, mode: str = "hybrid"
    ) -> None:
        self.retriever = retriever
        self.provider = provider
        self.k = k
        self.mode = mode

    def build_request(self, question: str, chunks: Sequence[RetrievedChunk]) -> LLMRequest:
        """The augmented prompt: delimited, id-tagged chunks, then the question."""
        prompt = ANSWER_PROMPT.substitute(context=build_context(chunks), question=question)
        return LLMRequest(system=ANSWER_SYSTEM, prompt=prompt, tag="rag.answer")

    def answer(self, question: str) -> RagAnswer:
        """Retrieve, generate and check support.

        Provider failures come back as a ``RagAnswer`` with ``status`` set and no text.
        """
        chunks = self.retriever.retrieve(question, k=self.k, mode=self.mode)  # type: ignore[arg-type]
        res = self.provider.complete(self.build_request(question, chunks))
        if res.status is not LLMStatus.OK:
            return RagAnswer(question=question, text="", retrieved=chunks, status=str(res.status))
        sentences, valid, invalid = check_support(res.text, {rc.chunk.id for rc in chunks})
        return RagAnswer(
            question=question,
            text=res.text,
            cited_chunk_ids=valid,
            invalid_citations=invalid,
            retrieved=chunks,
            sentences=sentences,
            unsupported=[s.sentence for s in sentences if not s.supported],
        )
