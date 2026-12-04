"""Logique de collecte incrémentale, testée sans navigateur : les Page Objects sont
remplacés par des faux (c'est l'intérêt du Page Object Model)."""

from datetime import datetime, timedelta

import pytest

import fbscraper.collecte as collecte
from fbscraper.config import Page
from fbscraper.pages import ContenuBrut
from fbscraper.storage import cle_post
from serveurs import date_fr

PAGE = Page("https://www.facebook.com/sunubrtofficiel", "BRT")
NOW = datetime(2026, 12, 4, 15, 0)


class FaussePublication:
    def __init__(self, pos, id_, dt, texte="Texte de la publication", images=1):
        self.position, self.id, self.dt, self.texte, self.images = str(pos), id_, dt, texte, images
        self.extraite = False

    def afficher(self): pass
    def attendre_rendu(self): return True
    def deplier_texte(self): pass

    def lire_date_et_lien(self):
        return date_fr(self.dt), f"https://www.facebook.com/sunubrtofficiel/posts/{self.id}?__cft__[0]=x"

    def lire_contenu(self):
        self.extraite = True
        return ContenuBrut(self.texte, ["J’aime : 3 personnes"], [f"img{k}" for k in range(self.images)])

    def image_en_base64(self, src): return "/9j/" + src, "image/jpeg"


class FaussePage:
    fil: list = []

    def __init__(self, driver): pass
    def charger(self, url): return self
    def est_deconnectee(self): return False
    def publications(self): return FaussePage.fil
    def defiler_le_fil(self): pass


@pytest.fixture(autouse=True)
def faux_pom(monkeypatch):
    monkeypatch.setattr(collecte, "PageFacebook", FaussePage)
    monkeypatch.setattr(collecte, "pause", lambda *a: None)


def cle(id_):
    return cle_post({"reseau": "BRT", "url_post": f"https://www.facebook.com/sunubrtofficiel/posts/{id_}"})


def test_premier_passage_garde_le_jour_et_saute_l_epinglee():
    FaussePage.fil = [
        FaussePublication(1, "epingle", NOW - timedelta(days=5)),
        FaussePublication(2, "a", NOW - timedelta(hours=1), images=7),
        FaussePublication(3, "b", NOW - timedelta(hours=3)),
        FaussePublication(4, "hier1", NOW - timedelta(days=1)),
        FaussePublication(5, "hier2", NOW - timedelta(days=1, hours=1)),
        FaussePublication(6, "jamais_lue", NOW - timedelta(days=2)),
    ]
    vus = set()
    res = collecte.scraper_page(None, PAGE, datetime(2026, 12, 4), vus)
    assert [r["url_post"].rsplit("/", 1)[1] for r in res] == ["a", "b"]
    assert res[0]["nb_images"] == 5 and res[0]["images_base64"][0] == "/9j/img0"
    assert "__cft__" not in res[0]["url_post"]
    assert not FaussePage.fil[5].extraite          # arrêt après 2 publications anciennes de suite
    assert vus == {cle("a"), cle("b")}


def test_passage_suivant_ne_prend_que_les_nouvelles():
    FaussePage.fil = [
        FaussePublication(1, "epingle", NOW - timedelta(days=5)),
        FaussePublication(2, "nouvelle", NOW - timedelta(minutes=10)),
        FaussePublication(3, "a", NOW - timedelta(hours=1)),
        FaussePublication(4, "b", NOW - timedelta(hours=3)),
        FaussePublication(5, "c", NOW - timedelta(hours=4)),
    ]
    res = collecte.scraper_page(None, PAGE, datetime(2026, 12, 4), {cle("a"), cle("b"), cle("c")})
    assert [r["url_post"].rsplit("/", 1)[1] for r in res] == ["nouvelle"]
    assert not FaussePage.fil[2].extraite and not FaussePage.fil[4].extraite  # connues : jamais extraites


def test_session_fermee(monkeypatch):
    monkeypatch.setattr(FaussePage, "est_deconnectee", lambda self: True)
    with pytest.raises(collecte.NonConnecte):
        collecte.scraper_page(None, PAGE, NOW, set())
