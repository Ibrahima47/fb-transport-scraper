import base64

import pytest

from fbscraper.api import ApiActualites, construire_payload, envoyer
from serveurs import FausseApi

JPG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 1000).decode()
GROS = base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 1_100_000).decode()
TXT = base64.b64encode(b"pas une image").decode()


@pytest.fixture
def api():
    f = FausseApi()
    yield f, ApiActualites(f.url, "+221771234567", "Scraper@!*")
    f.arreter()


def test_payload_regles_api():
    p, _ = construire_payload({"reseau": "TER", "description": "x" * 6000, "images_base64": [JPG] * 7})
    assert len(p["description"]) == 5000 and p["imagesBase64"] == [JPG]
    p, _ = construire_payload({"reseau": "BRT", "description": "A\n\n\n\nB  c", "images_base64": [JPG, GROS, TXT]})
    assert p == {"description": "A\n\nB c", "imagesBase64": [JPG], "reseau": "BRT"}
    assert construire_payload({"reseau": "BRT", "description": " ok "})[0] is None


def test_envoi_doublons_pagination_et_jeton_expire(api):
    fausse, client = api
    for i in range(150):
        fausse.db.append({"id": str(i), "description": f"ancienne {i}", "reseau": "BRT"})
    fausse.db.append({"id": "x", "description": "Déjà  en\nbase", "reseau": "BRT"})
    posts = [{"reseau": "BRT", "description": "Nouvelle actualité BRT", "images_base64": [JPG]},
             {"reseau": "BRT", "description": "Déjà en base"},
             {"reseau": "DDD", "description": "ok"}]
    client.connexion()
    fausse.expirer_prochain_post = True
    bilan = envoyer(posts, client)
    assert bilan == {"envoyées": 1, "déjà présentes": 1, "ignorées": 1, "erreurs": 0}
    assert posts[0]["api_statut"] == "envoyée" and posts[0]["api_id"]
    assert fausse.connexions == 2  # reconnexion automatique après le 401
    assert fausse.db[-1]["imagesBase64"] == [JPG]
