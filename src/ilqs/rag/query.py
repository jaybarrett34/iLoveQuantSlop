"""Query rewriting (multi-query) through an injected LLM provider.

Report:
    Query transformation (M3, advanced RAG). The model writes a few paraphrases
    of the question in the notes' own vocabulary; each is retrieved separately
    and the rankings are fused. The original question is always kept first, so
    a failed or empty rewrite degrades to plain retrieval, never to nothing.
"""

from __future__ import annotations

from ilqs.core.logging import get_logger
from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import LLMProvider, extract_json
from ilqs.rag.prompts import REWRITE_PROMPT, REWRITE_SYSTEM

_log = get_logger("rag.query")


def _parse_queries(text: str, parsed: dict[str, object] | None) -> list[str]:
    obj = parsed if parsed is not None else extract_json(text)
    if obj is not None and isinstance(obj.get("queries"), list):
        return [str(q) for q in obj["queries"]]
    lines = [ln.strip().lstrip("-*0123456789.) ").strip() for ln in text.splitlines()]
    return [ln for ln in lines if ln]


class QueryRewriter:
    """Expands one question into the original plus up to ``n`` rewrites.

    Args:
        provider: Any ``LLMProvider``.
        n: Number of rewrites to ask for.

    Report:
        Multi-query rewriting for the retrieval ablation (M3).
    """

    def __init__(self, provider: LLMProvider, n: int = 3) -> None:
        self.provider = provider
        self.n = n

    def rewrite(self, question: str) -> list[str]:
        """Return ``[question, *rewrites]``, deduplicated case-insensitively.

        Provider failures are logged and yield ``[question]``.
        """
        req = LLMRequest(
            system=REWRITE_SYSTEM,
            prompt=REWRITE_PROMPT.substitute(n=self.n, question=question),
            tag="rag.rewrite",
        )
        res = self.provider.complete(req)
        if res.status is not LLMStatus.OK:
            _log.warning("query rewrite failed", status=str(res.status), error_code=res.error_code)
            return [question]
        out: list[str] = []
        seen: set[str] = set()
        for q in [question, *_parse_queries(res.text, res.parsed)[: self.n]]:
            key = q.strip().lower()
            if key and key not in seen:
                seen.add(key)
                out.append(q.strip())
        return out
