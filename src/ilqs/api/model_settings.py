"""The chat's model picker and the offline switch, over ``ilqs.llm.registry.ProviderRegistry``."""

from __future__ import annotations

from ilqs.api.schemas import ModelEntry, ModelSettings, ModelSettingsUpdate
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.settings import Settings
from ilqs.llm.base import LLMProvider
from ilqs.llm.registry import ProviderRegistry


class ModelSettingsView:
    """Lists models, adds OpenAI-compatible ones, picks the active one, flips offline mode.

    Offline mode is ``settings.offline``: the registry wraps every provider in
    the response cache with ``offline`` read at call time, so flipping it takes
    effect on the next chat turn without a restart.

    Args:
        registry: The provider registry.
        settings: The app's settings object (its ``offline`` flag is the switch).
    """

    def __init__(self, registry: ProviderRegistry, settings: Settings) -> None:
        self.registry = registry
        self.settings = settings
        self.active = settings.default_model

    def provider(self, name: str | None = None) -> LLMProvider:
        """The provider for ``name`` or the active model."""
        return self.registry.get(name or self.active)

    def view(self) -> ModelSettings:
        """Every model the picker shows (the fake model is hidden; fake mode serves all names)."""
        custom = self.registry.custom()
        entries = []
        for row in self.registry.list():
            name = str(row["name"])
            if row["kind"] == "fake":
                continue
            kind = name if row["kind"] == "builtin" else "openai_compat"
            base = custom[name].base_url if name in custom else None
            entries.append(
                ModelEntry(
                    name=name,
                    kind=kind,
                    model=str(row["model"]),
                    base_url=base,
                    available=bool(row["available"]),
                    builtin=row["kind"] == "builtin",
                    detail=str(row.get("reason", "")),
                )
            )
        return ModelSettings(models=entries, active=self.active, offline=self.settings.offline)

    def update(self, u: ModelSettingsUpdate) -> ModelSettings:
        """Apply an add, an active-model change and the offline switch, in that order.

        Raises:
            IlqsError: ``E_CONFIG`` for a bad model or an unknown active name.
        """
        if u.add is not None:
            self.registry.add(u.add.name, u.add.base_url, u.add.model)
        if u.active is not None:
            names = {m.name for m in self.view().models}
            if u.active not in names:
                raise IlqsError(ErrorCode.E_CONFIG, "unknown model", name=u.active)
            self.active = u.active
        if u.offline is not None:
            self.settings.offline = u.offline
        return self.view()
