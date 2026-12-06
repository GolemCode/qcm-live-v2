import time
from datetime import timedelta

import pytest
from django.utils import timezone


@pytest.fixture(autouse=True)
def _fast_password_hasher(settings) -> None:
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def _steady_clock(monkeypatch) -> None:
    """Horloge sans saut pour le serveur de test : sous WSL2, l'horloge système recule d'environ
    2 s toutes les 30 s, ce qui ferait échouer au hasard les tests de temps."""
    wall, start = timezone.now(), time.monotonic()
    monkeypatch.setattr(timezone, "now", lambda: wall + timedelta(seconds=time.monotonic() - start))
