"""
nicsoft/utils/net_safety.py — NicLink
Vérification du schéma d'une adresse distante avant son ouverture par
urllib, pour les quelques adresses constantes du code (jamais saisies par
l'utilisateur) téléchargées sans passer par le serveur web : Wikipedia
(download_eco_wiki.py), API Lichess (modes/lichess/) — issue #288, famille
B de l'audit sécurité (bandit B310 / ruff S310).

N'importe jamais la couche web (nicsoft.web) : utilisé aussi en CLI pur
(download_eco_wiki.py exécuté hors serveur).

`urlopen_no_redirect` (issue #564) : `ensure_https` ne vérifie que la
PREMIÈRE adresse — urllib suit seul ensuite une redirection HTTP (301,
302, 303, 307, 308, GET comme POST) et renvoie l'en-tête Authorization
(jeton Lichess) au nouveau serveur, même un autre site ou en http. Règle
commune à tout appel Lichess authentifié (transport.py, client.py,
puzzle_client.py) : aucune redirection n'est jamais suivie.
"""

import urllib.request


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """`redirect_request` retournant None, urllib lève HTTPError avec le
    code de redirection d'origine (301/302/303/307/308) au lieu d'ouvrir
    une seconde connexion — jamais de second appel, donc jamais de jeton
    envoyé à l'adresse de redirection. Traitée ensuite par l'appelant
    comme une erreur Lichess ordinaire (TransportHTTPError)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_NO_REDIRECT_OPENER = urllib.request.build_opener(_NoRedirectHandler())


def ensure_https(url: str) -> None:
    """Lève ValueError si `url` ne commence pas par https:// — à appeler
    avant toute ouverture d'une adresse distante avec urllib.request.urlopen."""
    if not url.startswith("https://"):
        raise ValueError(f"Adresse refusée (https:// requis pour une adresse distante) : {url}")


def urlopen_no_redirect(req: urllib.request.Request, timeout: float):
    """Équivalent de `urllib.request.urlopen(req, timeout=timeout)` qui ne
    suit jamais de redirection (voir `_NoRedirectHandler` ci-dessus) — à
    utiliser pour tout appel Lichess authentifié, à la place de
    `urllib.request.urlopen` direct."""
    # Adresse vérifiée par ensure_https avant cet appel, côté appelant.
    return _NO_REDIRECT_OPENER.open(req, timeout=timeout)  # noqa: S310  # nosec B310
