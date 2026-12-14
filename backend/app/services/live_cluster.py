"""Live unsupervised clustering for resolved badges.

Uses char n-gram TF-IDF cosine similarity + perceptual icon fingerprints with
complete-linkage AgglomerativeClustering. Unrelated packages that happen to
share a default/template icon (e.g. Vercel favicon) are blocked from merging.
"""

from __future__ import annotations

import re

import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.services.icon_fingerprint import fingerprints_close

_DELIM_RE = re.compile(r"[-_/.@]+")


def normalize_package_text(name: str) -> str:
    """Split ecosystem delimiters (-, _, /, ., @) into spaces for char_wb TF-IDF."""
    return _DELIM_RE.sub(" ", name.lower()).strip()


def cluster_resolved_badge(
    names: list[str],
    fingerprints: list[tuple[str, str] | None],
    *,
    template_flags: list[bool] | None = None,
    name_only_threshold: float = 0.65,
    icon_min_name_sim: float = 0.25,
    distance_threshold: float = 0.45,
) -> list[int]:
    """Return cluster IDs for resolved badges using two-signal Agglomerative clustering.

    - Same/close non-template icon + name_sim >= icon_min_name_sim -> 0.15 (merge allowed)
    - Same/close icon + name_sim < icon_min_name_sim, or template icon -> 1.0 (blocked)
    - Different/missing icon -> name cosine distance when >= name_only_threshold, else 1.0
    """
    n = len(names)
    if n < 2:
        return list(range(n))

    # Build a fresh vectorizer per call: fit_transform mutates vocabulary_/idf_,
    # so a shared instance races when concurrent scans cluster at the same time.
    vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        preprocessor=normalize_package_text,
    )
    tfidf = vectorizer.fit_transform(names)
    name_sim = cosine_similarity(tfidf)
    dist = np.clip(1.0 - name_sim, 0.0, 1.0)
    np.fill_diagonal(dist, 0.0)

    is_tpl = template_flags or [False] * n

    for i in range(n):
        for j in range(i + 1, n):
            if is_tpl[i] or is_tpl[j]:
                dist[i, j] = dist[j, i] = 1.0
                continue
            fp_i, fp_j = fingerprints[i], fingerprints[j]
            if fp_i is not None and fp_j is not None:
                if fingerprints_close(fp_i, fp_j):
                    d = 0.15 if name_sim[i, j] >= icon_min_name_sim else 1.0
                else:
                    # Icons visibly differ: never merge distinct tools on spelling alone.
                    d = 1.0
            else:
                d = dist[i, j] if name_sim[i, j] >= name_only_threshold else 1.0
            dist[i, j] = dist[j, i] = d

    model = AgglomerativeClustering(
        n_clusters=None,
        metric="precomputed",
        linkage="complete",
        distance_threshold=distance_threshold,
    )
    return model.fit_predict(dist).tolist()
