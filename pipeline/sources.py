"""Sources d'offres d'alternance.

Deux sources sont fournies :
- l'API publique "La bonne alternance" (France Travail) ;
- un import CSV (offres repérées à la main sur LinkedIn, Indeed, HelloWork, etc.).

Chaque source renvoie une liste de dicts normalisés :
{source, job_key, entreprise, titre, ville, contact_email, url, description}
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

import requests

from .config import Config

LBA_ENDPOINT = "https://labonnealternance.apprentissage.beta.gouv.fr/api/v1/jobs"
CALLER = "pipeline-alternance-lean"


def _job_key(*parts: str) -> str:
    return hashlib.sha1("|".join(p.lower().strip() for p in parts).encode()).hexdigest()[:16]


def fetch_labonnealternance(cfg: Config) -> list[dict]:
    """Interroge La bonne alternance (offres + entreprises à fort potentiel d'embauche)."""
    params = {
        "romes": ",".join(cfg.recherche.romes),
        "latitude": cfg.recherche.latitude,
        "longitude": cfg.recherche.longitude,
        "radius": cfg.recherche.rayon_km,
        "caller": CALLER,
        "sources": "offres,lba",
    }
    resp = requests.get(LBA_ENDPOINT, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    offres: list[dict] = []

    # Offres d'emploi publiées (France Travail / partenaires)
    for job in (data.get("peJobs") or {}).get("results") or []:
        entreprise = (job.get("company") or {}).get("name") or "Entreprise non précisée"
        titre = job.get("title") or ""
        contact = (job.get("contact") or {}).get("email") or ""
        place = job.get("place") or {}
        offres.append({
            "source": "lba-offre",
            "job_key": _job_key("pe", job.get("job", {}).get("id") or titre, entreprise),
            "entreprise": entreprise,
            "titre": titre,
            "ville": place.get("city") or "",
            "contact_email": contact,
            "url": job.get("url") or "",
            "description": (job.get("job") or {}).get("description") or "",
        })

    # Entreprises identifiées comme recrutant des alternants (candidatures spontanées)
    for comp in (data.get("lbaCompanies") or {}).get("results") or []:
        entreprise = (comp.get("company") or {}).get("name") or ""
        if not entreprise:
            continue
        contact = (comp.get("contact") or {}).get("email") or ""
        place = comp.get("place") or {}
        naf = (comp.get("nafs") or [{}])[0].get("label") or ""
        offres.append({
            "source": "lba-spontanee",
            "job_key": _job_key("lba", (comp.get("company") or {}).get("siret") or entreprise),
            "entreprise": entreprise,
            "titre": f"Candidature spontanée alternance — {naf}" if naf else "Candidature spontanée alternance",
            "ville": place.get("city") or "",
            "contact_email": contact,
            "url": comp.get("url") or "",
            "description": naf,
        })

    return offres


def fetch_csv(path: Path) -> list[dict]:
    """Import CSV. Colonnes attendues : entreprise,titre,ville,email,url,description
    (email et description optionnels)."""
    offres: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            entreprise = (row.get("entreprise") or "").strip()
            titre = (row.get("titre") or "").strip()
            if not entreprise or not titre:
                continue
            offres.append({
                "source": "csv",
                "job_key": _job_key("csv", entreprise, titre, row.get("ville") or ""),
                "entreprise": entreprise,
                "titre": titre,
                "ville": (row.get("ville") or "").strip(),
                "contact_email": (row.get("email") or "").strip(),
                "url": (row.get("url") or "").strip(),
                "description": (row.get("description") or "").strip(),
            })
    return offres
