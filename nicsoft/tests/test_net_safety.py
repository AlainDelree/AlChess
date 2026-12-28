"""
nicsoft/tests/test_net_safety.py — NicLink
Test de la vérification de schéma avant ouverture d'une adresse distante
avec urllib (issue #288, famille B de l'audit sécurité : bandit B310 /
ruff S310). Aucun accès réseau — `urllib.request.urlopen` est systématiquement
mocké pour garantir qu'aucune requête n'est tentée quand l'adresse est
refusée.
"""
from unittest.mock import patch

import pytest

from nicsoft.utils.net_safety import ensure_https


def test_ensure_https_accepte_une_adresse_https():
    ensure_https("https://example.com/api")  # ne lève rien


@pytest.mark.parametrize("url", [
    "http://example.com/api",   # http distant — refusé, seule l'adresse locale y a droit
    "file:///etc/passwd",
    "ftp://example.com/api",
    "example.com/api",          # sans schéma
])
def test_ensure_https_refuse_les_schemas_non_https(url):
    with pytest.raises(ValueError, match="https"):
        ensure_https(url)


def test_download_wikitext_refuse_une_adresse_non_https(monkeypatch):
    from nicsoft.modes.exercices import download_eco_wiki

    monkeypatch.setattr(download_eco_wiki, "API_URL", "http://en.wikipedia.org/w/api.php")
    with patch("urllib.request.urlopen") as mock_urlopen:
        with pytest.raises(ValueError, match="https"):
            download_eco_wiki.download_wikitext()
    mock_urlopen.assert_not_called()
