"""Concrete model backends. Each implements ``ilqs.llm.base.LLMProvider``."""

from ilqs.llm.providers.claude_cli import ClaudeCLIProvider, MCPToolConfig, RunOutput
from ilqs.llm.providers.gemini import GeminiProvider
from ilqs.llm.providers.openai_compat import OpenAICompatProvider

__all__ = [
    "ClaudeCLIProvider",
    "GeminiProvider",
    "MCPToolConfig",
    "OpenAICompatProvider",
    "RunOutput",
]
