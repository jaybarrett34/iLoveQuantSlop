"""Base class for providers that wrap another provider (cache, rate limit).

Report:
    Caching and rate limiting are layered around any model the same way, so
    every experiment gets them without the model code knowing about them.
"""

from __future__ import annotations

from typing import Any

from ilqs.core.models import LLMRequest
from ilqs.llm.base import LLMProvider


class ProviderWrapper(LLMProvider):
    """Delegates to ``inner`` and reports the inner provider's identity.

    Subclasses override ``complete`` to add behavior before or after the inner call.

    Args:
        inner: The provider being wrapped.
    """

    def __init__(self, inner: LLMProvider) -> None:
        super().__init__(inner.model)
        self.inner = inner
        self.name = inner.name
        self.supports_temperature = inner.supports_temperature
        self.supports_tools = inner.supports_tools

    def _call(self, req: LLMRequest) -> tuple[str, dict[str, Any]]:
        return self.inner._call(req)
