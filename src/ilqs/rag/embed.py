"""Text embeddings for dense retrieval.

``default_embedder()`` picks sentence-transformers ``all-MiniLM-L6-v2`` when the
package is importable (``pip install .[rag]``) and otherwise a TF-IDF plus
truncated SVD model (latent semantic analysis) that needs only scikit-learn.
Both return L2-normalized float32 rows, so a dot product is a cosine.

Report:
    Embeddings, phase 1 of RAG (M3). The sentence-transformer is the course's
    recommended embedder; the TF-IDF/SVD fallback keeps the app and tests
    running on any laptop, deterministically, with no model download. Which one
    was used is recorded in the index fingerprint and in eval artifacts.
"""

from __future__ import annotations

import importlib.util
import pickle
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray

Matrix = NDArray[np.float32]


def l2_normalize(m: NDArray[Any]) -> Matrix:
    """Row-normalize to unit length; all-zero rows stay zero."""
    m = np.asarray(m, dtype=np.float32)
    if m.ndim == 1:
        m = m[None, :]
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return np.divide(m, norms, out=np.zeros_like(m), where=norms > 0)


@runtime_checkable
class Embedder(Protocol):
    """Maps texts to unit-length vectors.

    ``fit`` is called once with the corpus before ``encode``; embedders that need
    no fitting implement it as a no-op.
    """

    name: str

    def fit(self, texts: Sequence[str]) -> None:
        """Learn whatever the embedder needs from the corpus."""
        ...

    def encode(self, texts: Sequence[str]) -> Matrix:
        """Return one L2-normalized row per text."""
        ...

    def save(self, path: Path) -> None:
        """Persist fitted state to ``path`` (a file)."""
        ...

    def load(self, path: Path) -> None:
        """Restore fitted state written by ``save``."""
        ...


class TfidfSvdEmbedder:
    """TF-IDF (word 1-2 grams, sublinear tf, top ``max_features`` terms) plus truncated SVD.

    Deterministic: SVD runs with a fixed ``random_state``. When the corpus is too
    small for the requested dimension, the dimension shrinks; below two
    components the normalized TF-IDF vectors are used directly.

    Report:
        The no-download embedding fallback (M3): classic latent semantic
        analysis, so dense retrieval works with scikit-learn alone.
    """

    name = "tfidf-svd"

    def __init__(self, dim: int = 256, seed: int = 0, max_features: int = 20000) -> None:
        self.dim = dim
        self.seed = seed
        self.max_features = max_features
        self._tfidf: Any = None
        self._svd: Any = None

    def fit(self, texts: Sequence[str]) -> None:
        """Fit TF-IDF and SVD on the corpus texts."""
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer

        self._tfidf = TfidfVectorizer(
            lowercase=True,
            sublinear_tf=True,
            ngram_range=(1, 2),
            max_features=self.max_features,
            token_pattern=r"(?u)\b\w+\b",
        )
        x = self._tfidf.fit_transform(list(texts))
        k = min(self.dim, x.shape[0] - 1, x.shape[1] - 1)
        self._svd = None
        if k >= 2:
            self._svd = TruncatedSVD(
                n_components=k, algorithm="randomized", n_iter=5, random_state=self.seed
            )
            self._svd.fit(x)

    def encode(self, texts: Sequence[str]) -> Matrix:
        """Project texts into the fitted space."""
        if self._tfidf is None:
            raise RuntimeError("TfidfSvdEmbedder.encode called before fit")
        x = self._tfidf.transform(list(texts))
        dense = self._svd.transform(x) if self._svd is not None else x.toarray()
        return l2_normalize(dense)

    def save(self, path: Path) -> None:
        """Pickle the fitted vectorizer and SVD."""
        path.write_bytes(pickle.dumps({"tfidf": self._tfidf, "svd": self._svd, "dim": self.dim}))

    def load(self, path: Path) -> None:
        """Load state written by ``save`` (a file this app wrote into its own cache)."""
        state = pickle.loads(path.read_bytes())
        self._tfidf, self._svd, self.dim = state["tfidf"], state["svd"], state["dim"]


class SentenceTransformerEmbedder:
    """sentence-transformers bi-encoder, ``all-MiniLM-L6-v2`` by default.

    Imported lazily, so constructing this class without the package installed
    only fails when ``encode`` is first called.

    Report:
        The course's recommended embedding model (M3). Used automatically when
        the ``rag`` extra is installed.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self.name = f"st-{model_name}"
        self._model: Any = None

    def _get(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def fit(self, texts: Sequence[str]) -> None:
        """No fitting needed for a pretrained model."""

    def encode(self, texts: Sequence[str]) -> Matrix:
        """Encode with the pretrained model."""
        vecs = self._get().encode(list(texts), normalize_embeddings=True, show_progress_bar=False)
        return l2_normalize(np.asarray(vecs))

    def save(self, path: Path) -> None:
        """Record the model name; weights live in the sentence-transformers cache."""
        path.write_text(self.model_name)

    def load(self, path: Path) -> None:
        """Nothing to restore beyond the model name."""
        self.model_name = path.read_text().strip()


def sentence_transformers_available() -> bool:
    """True when ``sentence_transformers`` can be imported."""
    return importlib.util.find_spec("sentence_transformers") is not None


def default_embedder(prefer: str = "auto") -> Embedder:
    """Pick an embedder.

    Args:
        prefer: ``"auto"`` (sentence-transformers if importable, else TF-IDF/SVD),
            ``"st"`` or ``"tfidf"``.

    Returns:
        A fresh, unfitted embedder.
    """
    if prefer == "st" or (prefer == "auto" and sentence_transformers_available()):
        return SentenceTransformerEmbedder()
    if prefer not in ("auto", "tfidf"):
        raise ValueError(f"unknown embedder preference: {prefer}")
    return TfidfSvdEmbedder()
