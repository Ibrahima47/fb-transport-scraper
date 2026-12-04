from datetime import datetime

from fbscraper.parsing import nettoyer_url, parse_count, parse_counters, parse_fb_date


def test_dates():
    assert parse_fb_date("Lundi 30 novembre 2026 à 11:29") == datetime(2026, 11, 30, 11, 29)
    assert parse_fb_date("Vendredi 4 décembre 2026 à 08:05") == datetime(2026, 12, 4, 8, 5)
    assert parse_fb_date("Monday, November 30, 2026 at 1:05 PM") == datetime(2026, 11, 30, 13, 5)
    assert parse_fb_date("") is None and parse_fb_date("hier") is None


def test_nombres():
    assert [parse_count(x) for x in ["12", "5,7 K", "1.2M", "1 234", "3"]] == [12, 5700, 1200000, 1234, 3]


def test_compteurs_ignore_commentaires_internautes():
    labels = ["Commenter la publication de X, 21 commentaires", "Partager la publication de X, 20 partages",
              "J’aime : 5,7 K personnes", "J’adore : 1 personne", "Commentaire de Awa il y a 4 semaines"]
    assert parse_counters(labels) == (5701, 21, 20)


def test_nettoyer_url_garde_l_identifiant():
    assert nettoyer_url("https://www.facebook.com/x/posts/pfbid0ab?__cft__[0]=AZ&__tn__=R") == \
        "https://www.facebook.com/x/posts/pfbid0ab"
    assert nettoyer_url("https://www.facebook.com/photo/?fbid=123&set=a.9&__tn__=R") == \
        "https://www.facebook.com/photo/?fbid=123&set=a.9"
