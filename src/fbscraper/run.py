"""Un passage complet : collecte des nouvelles publications -> JSON du jour -> envoi à l'API."""

from __future__ import annotations

import logging
import urllib.error
from datetime import date, datetime, time, timedelta

from .api import ApiActualites, ErreurApi, envoyer
from .browser import charger_cookies, creer_driver, sauver_cookies
from .config import Config
from .collecte import NonConnecte, scraper_page
from .pages import pause
from .storage import Stockage, a_envoyer

log = logging.getLogger(__name__)

MARGE = timedelta(minutes=10)      # recouvrement entre deux passages (les dates sont à la minute)
OUBLI_APRES = timedelta(hours=24)  # au-delà, on repart du début de la journée


def calculer_seuil(dernier_passage: str | None, maintenant: datetime) -> datetime:
    """Publications à examiner : celles du jour, plus celles publiées depuis le dernier passage
    s'il date d'hier (pour ne pas perdre les publications de fin de soirée)."""
    debut_jour = datetime.combine(maintenant.date(), time.min)
    if not dernier_passage:
        return debut_jour
    dernier = datetime.fromisoformat(dernier_passage)
    if maintenant - dernier > OUBLI_APRES:
        return debut_jour
    return min(debut_jour, dernier - MARGE)


def creer_api(cfg: Config) -> ApiActualites | None:
    if not cfg.api_identifiant or not cfg.api_mot_de_passe:
        return None
    return ApiActualites(cfg.api_url, cfg.api_identifiant, cfg.api_mot_de_passe)


def envoyer_en_attente(cfg: Config, stock: Stockage, debut: date, fin: date) -> dict | None:
    """Envoie à l'API les publications pas encore envoyées (les nouvelles, et celles d'un
    passage précédent dont l'envoi a échoué). Les fichiers du jour sont mis à jour."""
    api = creer_api(cfg)
    if api is None:
        log.warning("API_IDENTIFIANT / API_MOT_DE_PASSE absents : envoi à l'API sauté.")
        return None
    fichiers = stock.en_attente(debut, fin)
    posts = [p for liste in fichiers.values() for p in liste if a_envoyer(p)]
    if not posts:
        log.info("API : rien à envoyer.")
        return {"envoyées": 0}
    log.info("API : %d publication(s) à envoyer.", len(posts))
    bilan = None
    try:
        bilan = envoyer(posts, api)
        log.info("Bilan API : %s", ", ".join(f"{v} {k}" for k, v in bilan.items()))
    except (ErreurApi, urllib.error.URLError, OSError) as e:
        log.error("Envoi API interrompu (%s) ; nouvel essai au prochain passage.", e)
    finally:
        for jour, liste in fichiers.items():
            stock.ecrire_jour(jour, liste)
    return bilan


def executer(cfg: Config, reseaux: list[str] | None = None, sans_api: bool = False,
             depuis: datetime | None = None) -> dict:
    """Un passage. Renvoie un résumé."""
    stock = Stockage(cfg.data_dir)
    maintenant = datetime.now()
    etat = stock.lire_etat()
    etat.setdefault("reseaux", {})
    pages = [p for p in cfg.pages if not reseaux or p.reseau in reseaux]

    seuils = {p.reseau: depuis or calculer_seuil(etat["reseaux"].get(p.reseau, {}).get("dernier_passage"),
                                                 maintenant) for p in pages}
    premier_jour = min([s.date() for s in seuils.values()] + [maintenant.date()])
    deja_vus = stock.cles_connues(premier_jour, maintenant.date())

    nouveaux_total, erreurs = [], []
    driver = creer_driver(cfg)
    try:
        if cfg.cookies_file.exists():
            charger_cookies(driver, cfg.cookies_file)
        for page in pages:
            debut_page = datetime.now()
            try:
                nouveaux = scraper_page(driver, page, seuils[page.reseau], deja_vus, cfg.max_posts)
            except NonConnecte:
                raise
            except Exception as e:  # noqa: BLE001 — une page en échec n'arrête pas les autres
                log.exception("[%s] échec de la collecte : %s", page.reseau, e)
                erreurs.append(page.reseau)
                continue
            # Sauvegarde immédiate, page par page.
            ajoutes = stock.ajouter(nouveaux)
            nouveaux_total += ajoutes
            # Le seuil n'avance que si la page a été lue sans erreur.
            etat["reseaux"][page.reseau] = {"dernier_passage": debut_page.isoformat(timespec="seconds"),
                                            "nouveaux": len(ajoutes)}
            stock.ecrire_etat(etat)
            pause(3, 6)
        if cfg.cookies_file.parent.exists():
            sauver_cookies(driver, cfg.cookies_file)  # Facebook renouvelle certains cookies
    finally:
        driver.quit()

    etat["derniere_execution"] = maintenant.isoformat(timespec="seconds")
    stock.ecrire_etat(etat)
    log.info("Passage terminé : %d nouvelle(s) publication(s)%s.", len(nouveaux_total),
             f", pages en échec : {', '.join(erreurs)}" if erreurs else "")

    bilan_api = None
    if not sans_api:
        bilan_api = envoyer_en_attente(cfg, stock, min(premier_jour, maintenant.date() - timedelta(days=1)),
                                       maintenant.date())
    return {"nouveaux": len(nouveaux_total), "pages_en_echec": erreurs, "api": bilan_api}
