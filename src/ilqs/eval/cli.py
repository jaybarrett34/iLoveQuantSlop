"""``ilqs eval run configs/<name>.yaml``: the evaluation command.

``eval_app`` is a Typer sub-app. The top-level ``ilqs`` CLI mounts it with
``app.add_typer(eval_app, name="eval")``; until then ``python -m ilqs.eval run
configs/smoke.yaml`` runs the same command.

stdout gets one JSON line per event (``ts``, ``run_id``, ``event``, payload);
the last line is ``run_done`` with the results path. Errors go to stderr and
exit non-zero.

Report:
    How an experiment is launched. ``--provider fake`` reruns any config with
    the deterministic fake model, which is how the smoke run and the tests work
    without keys or network.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from ilqs.core.errors import IlqsError
from ilqs.core.logging import emit
from ilqs.core.models import Window, WindowLabel
from ilqs.core.settings import Settings, get_settings
from ilqs.eval.config import ExperimentConfig
from ilqs.eval.runner import Runner, RunSummary
from ilqs.eval.sources import window_source
from ilqs.llm.base import FakeProvider, LLMProvider

eval_app = typer.Typer(help="Run the evaluation experiments.", no_args_is_help=True)


@eval_app.callback()
def _group() -> None:
    """Evaluation commands (kept a group so ``run`` stays a subcommand)."""


def providers_for(name: str, settings: Settings) -> tuple[LLMProvider, LLMProvider]:
    """(cached, uncached) providers for a model name.

    Args:
        name: ``fake`` or a registry name (``claude``, ``gemini``, an added model).
        settings: App settings (cache and keys).

    Returns:
        The provider for first samples and the one for repeat samples.
    """
    if name == "fake":
        fake = FakeProvider()
        return fake, fake
    from ilqs.llm.registry import ProviderRegistry  # real backends only when asked for

    registry = ProviderRegistry(settings)
    return registry.get(name), registry.get(name, cached=False)


def run_config(
    cfg: ExperimentConfig, settings: Settings, *, provider: str | None = None
) -> RunSummary:
    """Run one config with JSON-line progress on stdout.

    Args:
        cfg: The config.
        settings: Where artifacts and results go, and where data lives.
        provider: Overrides ``cfg.provider``; the results file is then
            ``<name>-<provider>.json`` so runs of one config on two models do
            not overwrite each other.

    Returns:
        The run summary.
    """
    name = provider or cfg.provider
    results_name = cfg.name if name == cfg.provider else f"{cfg.name}-{name}"
    if name != cfg.provider:
        cfg = cfg.model_copy(update={"provider": name})
    first, fresh = providers_for(name, settings)
    source = window_source(cfg.sample, settings, cfg.seed)

    def sample(c: ExperimentConfig) -> Sequence[tuple[Window, WindowLabel]]:
        return source.pairs(c.sample, c.seed)

    runner = Runner(
        cfg,
        provider=first,
        fresh_provider=fresh,
        sample_windows=sample,
        artifacts_root=settings.artifacts_dir,
        results_root=settings.results_dir,
        results_name=results_name,
        on_event=lambda event, payload: emit(event, **payload),
    )
    return runner.run()


@eval_app.command("run")
def run(
    config: Annotated[
        Path, typer.Argument(exists=True, dir_okay=False, help="configs/<name>.yaml")
    ],
    provider: Annotated[str | None, typer.Option(help="Override the config's provider.")] = None,
) -> None:
    """Run the experiment in CONFIG and write artifacts/<run_id>/ and results/<name>.json."""
    try:
        run_config(ExperimentConfig.from_yaml(config), get_settings(), provider=provider)
    except (IlqsError, ValidationError) as e:
        typer.echo(f"eval run failed: {e}", err=True)
        raise typer.Exit(code=1) from e
