"""Envoi SMTP : quota journalier, espacement anti-spam, pièce jointe CV."""

from __future__ import annotations

import os
import random
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path

from .config import Config


class QuotaAtteint(Exception):
    pass


def _smtp_connect() -> smtplib.SMTP:
    host = os.environ.get("SMTP_HOST", "")
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER", "")
    password = os.environ.get("SMTP_PASSWORD", "")
    if not (host and user and password):
        raise SystemExit("SMTP_HOST / SMTP_USER / SMTP_PASSWORD manquants (voir .env.example).")
    smtp = smtplib.SMTP(host, port, timeout=30)
    smtp.starttls()
    smtp.login(user, password)
    return smtp


def construire_email(cfg: Config, destinataire: str, objet: str, corps: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = f"{cfg.envoi.from_nom} <{cfg.envoi.from_email}>"
    msg["To"] = destinataire
    msg["Subject"] = objet
    msg["Reply-To"] = cfg.candidat.email
    msg.set_content(corps)

    cv_pdf = cfg.cv_pdf_path
    if cv_pdf and cv_pdf.exists():
        msg.add_attachment(
            cv_pdf.read_bytes(),
            maintype="application",
            subtype="pdf",
            filename=f"CV_{cfg.candidat.nom_complet.replace(' ', '_')}.pdf",
        )
    return msg


class Envoyeur:
    """Session SMTP réutilisée sur le lot, avec pause aléatoire entre envois."""

    def __init__(self, cfg: Config, dry_run: bool = False):
        self.cfg = cfg
        self.dry_run = dry_run
        self._smtp: smtplib.SMTP | None = None
        self._premier = True

    def envoyer(self, destinataire: str, objet: str, corps: str) -> None:
        if not self._premier:
            pause = self.cfg.envoi.intervalle_min_s + random.uniform(0, self.cfg.envoi.intervalle_alea_s)
            print(f"    (pause {pause:.0f}s)")
            if not self.dry_run:
                time.sleep(pause)
        self._premier = False

        msg = construire_email(self.cfg, destinataire, objet, corps)
        if self.dry_run:
            print(f"    [DRY-RUN] -> {destinataire} | {objet}")
            return
        if self._smtp is None:
            self._smtp = _smtp_connect()
        try:
            self._smtp.send_message(msg)
        except smtplib.SMTPServerDisconnected:
            self._smtp = _smtp_connect()
            self._smtp.send_message(msg)

    def fermer(self) -> None:
        if self._smtp is not None:
            try:
                self._smtp.quit()
            except Exception:
                pass
            self._smtp = None
