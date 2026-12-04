"""Logique de collecte : quelles publications garder, et quand s'arrêter.

Aucun sélecteur ici : tout passe par les Page Objects (fbscraper.pages).
"""

from __future__ import annotations

import logging
from datetime import datetime

from selenium.common.exceptions import StaleElementReferenceException

from .config import Page
from .pages import PageFacebook, Publication, pause
from .parsing import nettoyer_url, parse_counters, parse_fb_date
from .storage import cle_post

log = logging.getLogger(__name__)

MAX_IMAGES = 5
CONNUES_AVANT_ARRET = 2  # 2 et non 1 : une publication épinglée en tête ne bloque pas la collecte


class NonConnecte(RuntimeError):
    """La session Facebook n'est pas ouverte."""


def _vers_record(page: Page, pub: Publication, dt: datetime, url_post: str | None) -> dict:
    pub.deplier_texte()
    contenu = pub.lire_contenu()
    images = [pub.image_en_base64(src) for src in contenu.images[:MAX_IMAGES]]
    images = [(b, t) for b, t in images if b]
    reactions, commentaires, partages = parse_counters(contenu.libelles)
    return {
        "reseau": page.reseau,
        "page": page.slug,
        "date_publication": dt.isoformat(),
        "url_post": url_post,
        "description": contenu.texte,
        "images_base64": [b for b, _ in images],
        "images_types": [t for _, t in images],
        "nb_images": len(images),
        "reactions_total": reactions,
        "commentaires": commentaires,
        "partages": partages,
        "collecte_le": datetime.now().isoformat(timespec="seconds"),
    }


def scraper_page(driver, page: Page, seuil: datetime, deja_vus: set[str],
                 max_posts: int = 40, max_defilements_vides: int = 6) -> list[dict]:
    """Nouvelles publications de `page` : publiées à partir de `seuil` et absentes de `deja_vus`.

    Le fil est chronologique : dès que CONNUES_AVANT_ARRET publications de suite sont déjà
    connues ou plus anciennes que le seuil, la suite l'est aussi, on s'arrête.
    """
    log.info("[%s] %s — nouvelles publications depuis le %s", page.reseau, page.url, f"{seuil:%d/%m %H:%M}")
    fb = PageFacebook(driver).charger(page.url)
    if fb.est_deconnectee():
        raise NonConnecte("Session Facebook fermée : refaire « fbscraper login » et copier le fichier de cookies.")

    nouveaux: list[dict] = []
    positions_vues: set[str] = set()
    examinees = connues_de_suite = defilements_vides = 0

    def fin() -> list[dict]:
        log.info("[%s] %d nouvelle(s) publication(s)", page.reseau, len(nouveaux))
        return nouveaux

    while examinees < max_posts:
        trouvees = 0
        for pub in fb.publications():
            try:
                pos = pub.position
                if not pos or pos in positions_vues:
                    continue
                pub.afficher()
                pause(1.0, 1.8)
                if not pub.attendre_rendu():
                    continue  # pas encore chargée : nouvel essai au prochain tour

                # 1) La date d'abord : inutile d'extraire une publication déjà traitée.
                texte_date, href = pub.lire_date_et_lien()
                if not texte_date:
                    pub.afficher()
                    pause(0.8, 1.2)
                    texte_date, href = pub.lire_date_et_lien()
                positions_vues.add(pos)
                examinees += 1
                trouvees += 1

                dt, url_post = parse_fb_date(texte_date), nettoyer_url(href)
                if dt is None:
                    log.warning("[%s] publication %s : date illisible, ignorée", page.reseau, pos)
                    continue
                cle = cle_post({"reseau": page.reseau, "url_post": url_post}) if url_post else None
                if dt < seuil or (cle and cle in deja_vus):
                    connues_de_suite += 1
                    if connues_de_suite >= CONNUES_AVANT_ARRET:
                        return fin()
                    continue
                connues_de_suite = 0

                # 2) Nouvelle publication : extraction complète.
                record = _vers_record(page, pub, dt, url_post)
                cle = cle_post(record)
                if cle in deja_vus:  # sans lien permanent : reconnue par son contenu
                    connues_de_suite += 1
                    continue
                deja_vus.add(cle)
                nouveaux.append(record)
                log.info("[%s] + %s  %d image(s)  %r", page.reseau, f"{dt:%d/%m %H:%M}",
                         record["nb_images"], record["description"][:60])
            except StaleElementReferenceException:
                continue
            if examinees >= max_posts:
                break

        if trouvees == 0:
            defilements_vides += 1
            if defilements_vides >= max_defilements_vides:
                break
        else:
            defilements_vides = 0
        fb.defiler_le_fil()
        pause(2, 3.5)

    return fin()
