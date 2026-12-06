"""Crée .env avec une clé secrète aléatoire, lisible par l'utilisateur seul. Jamais versionné."""

import os
import secrets
from pathlib import Path

path = Path(".env")
path.write_text(f"DJANGO_SECRET_KEY={secrets.token_urlsafe(50)}\nDJANGO_DEBUG=1\n")
os.chmod(path, 0o600)
