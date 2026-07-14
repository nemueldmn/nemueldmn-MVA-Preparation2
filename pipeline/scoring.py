"""Scoring de pertinence lean manufacturing (0-100), sans appel API.

Le score sert à trier et filtrer les offres AVANT la génération de lettres,
pour ne dépenser des tokens que sur les offres réellement pertinentes.
"""

from __future__ import annotations

import re
import unicodedata

# (motif, poids) — motifs appliqués sur titre + description normalisés
KEYWORDS: list[tuple[str, int]] = [
    (r"\blean\b", 25),
    (r"amelioration continue", 25),
    (r"excellence operationnelle", 25),
    (r"\bkaizen\b", 20),
    (r"\b5s\b", 15),
    (r"\bvsm\b|value stream", 15),
    (r"\bsmed\b", 15),
    (r"\btpm\b", 12),
    (r"\bkanban\b", 10),
    (r"six sigma|6 sigma", 15),
    (r"\bmethodes\b|industrialisation", 15),
    (r"performance industrielle", 15),
    (r"\bproduction\b", 8),
    (r"qualite", 6),
    (r"supply chain|logistique", 5),
    (r"usine|atelier|site industriel|manufacturing", 8),
    (r"alternance|apprentissage|apprenti", 10),
]

# Signaux négatifs : postes hors périmètre qui matchent parfois "production"
NEGATIVE: list[tuple[str, int]] = [
    (r"production audiovisuelle|video|cinema", -40),
    (r"boulangerie|restauration|cuisine", -30),
    (r"agence de communication|marketing", -25),
]


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def score_offre(titre: str, description: str = "") -> int:
    """Score 0-100. Le titre compte double (signal le plus fiable)."""
    titre_n = _normalize(titre or "")
    desc_n = _normalize(description or "")
    total = 0
    for pattern, poids in KEYWORDS:
        if re.search(pattern, titre_n):
            total += poids * 2
        elif re.search(pattern, desc_n):
            total += poids
    for pattern, poids in NEGATIVE:
        if re.search(pattern, titre_n) or re.search(pattern, desc_n):
            total += poids
    return max(0, min(100, total))
