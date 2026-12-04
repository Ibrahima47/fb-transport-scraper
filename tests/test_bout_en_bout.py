"""Test de bout en bout : vrai Chrome + Page Objects + collecte incrémentale + envoi API,
sur un faux Facebook local (aucun accès à facebook.com)."""

import json
import os
import random
import shutil
from datetime import datetime, timedelta

import pytest

from fbscraper.config import Config, Page
from fbscraper.run import executer
from fbscraper.storage import Stockage
from serveurs import FausseApi, FauxFacebook

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
pytestmark = [pytest.mark.selenium, pytest.mark.skipif(not CHROME, reason="Chrome absent")]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(random, "uniform", lambda a, b: 0.05)  # pas d'attente dans les tests
    fb, api = FauxFacebook(), FausseApi()
    cfg = Config(
        pages=[Page(f"{fb.base}/sunubrtofficiel", "BRT"), Page(f"{fb.base}/terdedakar", "TER")],
        data_dir=tmp_path / "data", profile_dir=tmp_path / "profil", cookies_file=tmp_path / "absent.json",
        intervalle_minutes=59, max_posts=40, headless=True, chrome_bin=os.environ.get("CHROME_BIN"),
        chromedriver=os.environ.get("CHROMEDRIVER"), no_sandbox=True,
        api_url=api.url, api_identifiant="+221771234567", api_mot_de_passe="Scraper@!*", log_level="INFO",
    )
    yield cfg, fb, api
    fb.arreter()
    api.arreter()


def test_deux_passages_incrementaux(env):
    cfg, fb, api = env
    now = datetime.now().replace(second=0, microsecond=0)
    texte_long = "Le BRT reprend son service normal ce matin sur toute la ligne. " * 4
    fb.pages["sunubrtofficiel"] = [
        {"id": "epingle", "dt": now - timedelta(days=3), "texte": "Publication épinglée ancienne"},
        {"id": "b2", "dt": now - timedelta(minutes=30), "texte": texte_long, "images": 2, "likes": 12, "partages": 1},
        {"id": "b3", "dt": now - timedelta(minutes=50), "texte": "Horaires du week-end JOJ", "images": 1},
        {"id": "b4", "dt": now - timedelta(days=1, hours=2), "texte": "Hier soir"},
        {"id": "b5", "dt": now - timedelta(days=1, hours=5), "texte": "Hier après-midi"},
    ]
    fb.pages["terdedakar"] = [
        {"id": "t1", "dt": now - timedelta(minutes=20), "texte": "Le TER circule normalement", "images": 7},
        {"id": "t2", "dt": now - timedelta(days=2), "texte": "Ancienne"},
        {"id": "t3", "dt": now - timedelta(days=2, hours=1), "texte": "Ancienne 2"},
    ]
    depuis = now - timedelta(hours=2)

    # --- Passage 1 : 2 publications BRT + 1 TER, toutes envoyées
    r1 = executer(cfg, depuis=depuis)
    assert r1["nouveaux"] == 3 and r1["pages_en_echec"] == []
    assert r1["api"]["envoyées"] == 3
    stock = Stockage(cfg.data_dir)
    posts = [p for f in sorted((cfg.data_dir / "posts").glob("*.json")) for p in json.loads(f.read_text())]
    brt = next(p for p in posts if p["url_post"].endswith("/sunubrtofficiel/posts/pfbidb2"))
    assert brt["description"] == texte_long.strip()           # texte déplié en entier
    assert brt["nb_images"] == 2 and brt["images_base64"][0].startswith("/9j/")  # base64 sans préfixe
    assert (brt["reactions_total"], brt["partages"]) == (12, 1)
    assert "__cft__" not in brt["url_post"]
    ter = next(p for p in posts if p["reseau"] == "TER")
    assert ter["nb_images"] == 5                                # plafonné à 5
    assert all(p["api_statut"] == "envoyée" for p in posts)
    assert {a["reseau"] for a in api.db} == {"BRT", "TER"} and len(api.db) == 3

    # --- Nouvelle publication BRT entre les deux passages (sous l'épinglée)
    fb.pages["sunubrtofficiel"].insert(1, {"id": "b1", "dt": now - timedelta(minutes=5),
                                           "texte": "Perturbation à la station Petersen", "images": 1})

    # --- Passage 2 : seule la nouvelle est collectée et envoyée ; le JSON est complété
    r2 = executer(cfg, depuis=depuis)
    assert r2["nouveaux"] == 1 and r2["api"]["envoyées"] == 1
    assert len(api.db) == 4 and api.db[-1]["description"] == "Perturbation à la station Petersen"
    posts2 = [p for f in sorted((cfg.data_dir / "posts").glob("*.json")) for p in json.loads(f.read_text())]
    assert len(posts2) == 4                                     # 3 anciennes conservées + 1 ajoutée

    # --- Passage 3 sans nouveauté : rien n'est collecté ni envoyé
    r3 = executer(cfg, depuis=depuis)
    assert r3["nouveaux"] == 0 and r3["api"] == {"envoyées": 0} and len(api.db) == 4
    assert set(stock.lire_etat()["reseaux"]) == {"BRT", "TER"}
