"""Chargement de config.yaml + .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


@dataclass
class Candidat:
    prenom: str
    nom: str
    email: str
    telephone: str = ""
    ville: str = ""
    linkedin: str = ""
    formation: str = ""
    cv_markdown: str = "profile/cv.md"
    cv_pdf: str = ""

    @property
    def nom_complet(self) -> str:
        return f"{self.prenom} {self.nom}".strip()


@dataclass
class Recherche:
    romes: list[str] = field(default_factory=lambda: ["H1402", "H2502", "H1502"])
    latitude: float = 48.8566
    longitude: float = 2.3522
    rayon_km: int = 60
    score_minimum: int = 35


@dataclass
class Envoi:
    quota_journalier: int = 100
    intervalle_min_s: int = 45
    intervalle_alea_s: int = 60
    relance_apres_jours: int = 10
    from_email: str = ""
    from_nom: str = ""


@dataclass
class Generation:
    model: str = "claude-opus-4-8"
    mode: str = "claude"  # "claude" | "template"


@dataclass
class Config:
    candidat: Candidat
    recherche: Recherche
    envoi: Envoi
    generation: Generation

    @property
    def cv_markdown_path(self) -> Path:
        return ROOT / self.candidat.cv_markdown

    @property
    def cv_pdf_path(self) -> Path | None:
        return (ROOT / self.candidat.cv_pdf) if self.candidat.cv_pdf else None


def load_config(path: Path | None = None) -> Config:
    _load_dotenv(ROOT / ".env")
    cfg_path = path or ROOT / "config.yaml"
    if not cfg_path.exists():
        raise SystemExit(
            f"config.yaml introuvable ({cfg_path}). "
            "Copie config.example.yaml vers config.yaml puis personnalise-le."
        )
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    return Config(
        candidat=Candidat(**raw.get("candidat", {})),
        recherche=Recherche(**raw.get("recherche", {})),
        envoi=Envoi(**raw.get("envoi", {})),
        generation=Generation(**raw.get("generation", {})),
    )
