"""Suivi des candidatures en SQLite (déduplication, statuts, quota journalier)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from .config import ROOT

DB_PATH = ROOT / "data" / "candidatures.db"

# Cycle de vie d'une offre :
# new -> scored -> drafted -> approved -> sent -> (answered | relanced)
#                        \-> skipped (score trop bas, pas d'email de contact...)
SCHEMA = """
CREATE TABLE IF NOT EXISTS offres (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    job_key TEXT NOT NULL UNIQUE,
    entreprise TEXT,
    titre TEXT,
    ville TEXT,
    contact_email TEXT,
    url TEXT,
    description TEXT,
    score INTEGER,
    statut TEXT NOT NULL DEFAULT 'new',
    motif_skip TEXT,
    lettre_path TEXT,
    cree_le TEXT NOT NULL,
    envoye_le TEXT,
    relance_le TEXT
);
CREATE INDEX IF NOT EXISTS idx_statut ON offres(statut);
"""


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_offre(conn: sqlite3.Connection, offre: dict) -> bool:
    """Insère une offre; renvoie False si déjà connue (déduplication)."""
    try:
        conn.execute(
            """INSERT INTO offres (source, job_key, entreprise, titre, ville,
                                   contact_email, url, description, cree_le)
               VALUES (:source, :job_key, :entreprise, :titre, :ville,
                       :contact_email, :url, :description, :cree_le)""",
            {**offre, "cree_le": datetime.now().isoformat(timespec="seconds")},
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def offres_par_statut(conn: sqlite3.Connection, statut: str, limit: int | None = None) -> list[sqlite3.Row]:
    sql = "SELECT * FROM offres WHERE statut = ? ORDER BY score DESC, id"
    if limit:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql, (statut,)).fetchall()


def maj_statut(conn: sqlite3.Connection, offre_id: int, statut: str, **champs) -> None:
    sets = ", ".join(["statut = ?"] + [f"{k} = ?" for k in champs])
    conn.execute(f"UPDATE offres SET {sets} WHERE id = ?", [statut, *champs.values(), offre_id])
    conn.commit()


def envois_du_jour(conn: sqlite3.Connection) -> int:
    aujourd_hui = datetime.now().date().isoformat()
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM offres WHERE envoye_le LIKE ?", (f"{aujourd_hui}%",)
    ).fetchone()
    return row["n"]


def a_relancer(conn: sqlite3.Connection, apres_jours: int) -> list[sqlite3.Row]:
    seuil = (datetime.now() - timedelta(days=apres_jours)).isoformat(timespec="seconds")
    return conn.execute(
        """SELECT * FROM offres
           WHERE statut = 'sent' AND envoye_le <= ? AND relance_le IS NULL
           ORDER BY envoye_le""",
        (seuil,),
    ).fetchall()


def stats(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute("SELECT statut, COUNT(*) AS n FROM offres GROUP BY statut").fetchall()
    return {r["statut"]: r["n"] for r in rows}
