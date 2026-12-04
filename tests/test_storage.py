from datetime import datetime, timedelta

from fbscraper.run import calculer_seuil
from fbscraper.storage import Stockage, a_envoyer, cle_post


def post(url, dt, texte="Texte de test", reseau="BRT"):
    return {"reseau": reseau, "url_post": url, "date_publication": dt.isoformat(), "description": texte}


def test_ajout_sans_ecraser_ni_doublon(tmp_path):
    s = Stockage(tmp_path)
    j = datetime(2026, 12, 4, 9, 0)
    assert len(s.ajouter([post("u1", j), post("u2", j)])) == 2
    assert len(s.ajouter([post("u2", j), post("u3", j + timedelta(hours=1))])) == 1  # u2 déjà là
    assert [p["url_post"] for p in s.lire_jour(j.date())] == ["u1", "u2", "u3"]


def test_fichier_par_jour_de_publication(tmp_path):
    s = Stockage(tmp_path)
    s.ajouter([post("hier", datetime(2026, 12, 3, 23, 40)), post("auj", datetime(2026, 12, 4, 0, 20))])
    assert s.fichier(datetime(2026, 12, 3).date()).exists() and s.fichier(datetime(2026, 12, 4).date()).exists()


def test_meme_lien_sur_deux_reseaux_compte_deux_fois(tmp_path):
    j = datetime(2026, 12, 4, 9, 0)
    assert cle_post(post("u", j, reseau="BRT")) != cle_post(post("u", j, reseau="DDD"))


def test_seuil():
    maintenant = datetime(2026, 12, 4, 14, 0)
    debut = datetime(2026, 12, 4)
    assert calculer_seuil(None, maintenant) == debut
    assert calculer_seuil("2026-12-04T13:01:00", maintenant) == debut           # même jour : tout le jour
    assert calculer_seuil("2026-12-03T23:10:00", datetime(2026, 12, 4, 0, 9)) == datetime(2026, 12, 3, 23, 0)
    assert calculer_seuil("2026-12-01T10:00:00", maintenant) == debut           # trop ancien


def test_statuts_a_envoyer():
    assert a_envoyer({}) and a_envoyer({"api_statut": "erreur 500 : x"})
    assert not a_envoyer({"api_statut": "envoyée"}) and not a_envoyer({"api_statut": "ignorée : vide"})
