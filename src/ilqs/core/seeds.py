"""Deterministic seeding. Every stochastic component takes a seed derived here."""

from __future__ import annotations

import hashlib

import numpy as np


def stable_seed(*parts: object) -> int:
    """A 32-bit seed that is identical across runs, machines and Python versions."""
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:4], "little")


def rng(*parts: object) -> np.random.Generator:
    return np.random.default_rng(stable_seed(*parts))
