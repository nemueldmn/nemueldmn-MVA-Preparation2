"""Pipeline de candidatures d'alternance en lean manufacturing.

Chaîne : collecte d'offres -> scoring de pertinence -> génération de lettres
personnalisées (API Claude) -> file de relecture -> envoi SMTP plafonné.
"""

__version__ = "0.1.0"
