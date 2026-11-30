"""ClaudeBinary: finding ``claude`` without the login shell's PATH (tmp_path fakes only)."""

from __future__ import annotations

from pathlib import Path

import pytest
from llm_helpers import FakeRunner, envelope, ok_run

from ilqs.core.models import LLMRequest, LLMStatus
from ilqs.llm.base import ProviderFailure
from ilqs.llm.providers.claude_cli import ClaudeBinary, ClaudeCLIProvider


def fake_exe(path: Path, executable: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755 if executable else 0o644)
    return path


def nvm_bin(home: Path, version: str) -> Path:
    return home / ".nvm" / "versions" / "node" / version / "bin" / "claude"


def no_path(_: str) -> str | None:
    return None


def resolver(home: Path, system: tuple[Path, ...] = (), configured: str = "claude") -> ClaudeBinary:
    return ClaudeBinary(configured, which=no_path, home=home, system_dirs=system)


def test_path_lookup_wins_over_fallbacks(tmp_path: Path) -> None:
    fake_exe(nvm_bin(tmp_path, "v22.14.0"))
    found = ClaudeBinary(which=lambda _: "/on/path/claude", home=tmp_path, system_dirs=()).resolve()
    assert found == "/on/path/claude"


def test_newest_nvm_node_is_chosen_by_version_not_by_text(tmp_path: Path) -> None:
    fake_exe(nvm_bin(tmp_path, "v9.11.2"))
    newest = fake_exe(nvm_bin(tmp_path, "v22.14.0"))
    fake_exe(nvm_bin(tmp_path, "v20.18.1"))
    assert resolver(tmp_path).resolve() == str(newest)


def test_nvm_comes_before_system_folders(tmp_path: Path) -> None:
    brew = fake_exe(tmp_path / "opt" / "claude")
    nvm = fake_exe(nvm_bin(tmp_path, "v22.14.0"))
    assert resolver(tmp_path, (brew.parent,)).resolve() == str(nvm)


def test_system_folders_come_before_home_local_installs(tmp_path: Path) -> None:
    brew = fake_exe(tmp_path / "opt" / "claude")
    fake_exe(tmp_path / ".local" / "bin" / "claude")
    assert resolver(tmp_path, (brew.parent,)).resolve() == str(brew)


def test_claude_local_install_is_the_last_fallback(tmp_path: Path) -> None:
    local = fake_exe(tmp_path / ".claude" / "local" / "claude")
    assert resolver(tmp_path).resolve() == str(local)


def test_non_executable_files_are_skipped(tmp_path: Path) -> None:
    fake_exe(nvm_bin(tmp_path, "v22.14.0"), executable=False)
    local = fake_exe(tmp_path / ".local" / "bin" / "claude")
    assert resolver(tmp_path).resolve() == str(local)


def test_explicit_path_is_used_as_given(tmp_path: Path) -> None:
    fake_exe(nvm_bin(tmp_path, "v22.14.0"))
    custom = str(tmp_path / "tools" / "claude")
    assert resolver(tmp_path, configured=custom).resolve() == custom


def test_nothing_found_names_the_env_var(tmp_path: Path) -> None:
    with pytest.raises(ProviderFailure) as err:
        resolver(tmp_path).resolve()
    assert "ILQS_CLAUDE_BIN" in err.value.detail
    assert resolver(tmp_path).find() is None


def test_provider_runs_the_resolved_binary(tmp_path: Path) -> None:
    exe = fake_exe(nvm_bin(tmp_path, "v22.14.0"))
    runner = FakeRunner(ok_run(envelope(result="hi")))
    ClaudeCLIProvider("sonnet", binary=resolver(tmp_path), runner=runner).complete(
        LLMRequest(prompt="hi")
    )
    assert runner.calls[0][0][0] == str(exe)


def test_provider_without_a_binary_fails_without_running(tmp_path: Path) -> None:
    runner = FakeRunner()
    result = ClaudeCLIProvider("sonnet", binary=resolver(tmp_path), runner=runner).complete(
        LLMRequest(prompt="hi")
    )
    assert result.status is LLMStatus.PROVIDER_ERROR
    assert "ILQS_CLAUDE_BIN" in (result.error_detail or "")
    assert runner.calls == []


def test_settings_read_ilqs_claude_bin(monkeypatch: pytest.MonkeyPatch) -> None:
    from ilqs.core.settings import Settings

    monkeypatch.setenv("ILQS_CLAUDE_BIN", "/custom/claude")
    assert Settings(_env_file=None).claude_bin == "/custom/claude"  # type: ignore[call-arg]
