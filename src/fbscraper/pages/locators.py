"""Sélecteurs et repères du DOM Facebook — LE SEUL FICHIER À MODIFIER si Facebook change son HTML.

Les Page Objects (page_facebook.py, publication.py) et la logique de collecte n'écrivent
aucun sélecteur eux-mêmes : ils lisent tout ici. Les scripts JavaScript exécutés dans la
page reçoivent aussi ces valeurs en paramètre (voir PublicationLocators.pour_js()).

Repères vérifiés en décembre 2026 sur demdikkofficiel, sunubrtofficiel et terdedakar.
On s'appuie sur des attributs d'accessibilité (aria-*, role) plutôt que sur les classes
CSS, que Facebook régénère à chaque déploiement.
"""

from __future__ import annotations

from selenium.webdriver.common.by import By


class PageLocators:
    """Éléments au niveau de la page (fil, barre du haut, session, cookies)."""

    # Chaque publication du fil est un conteneur numéroté par aria-posinset.
    PUBLICATION = (By.CSS_SELECTOR, "[aria-posinset]")
    ATTRIBUT_POSITION = "aria-posinset"

    # Barre de navigation fixe en haut : on y déplace la souris pour fermer les infobulles,
    # et on décale le défilement de sa hauteur pour ne pas masquer l'en-tête des publications.
    BARRE_NAVIGATION = (By.CSS_SELECTOR, "div[role='banner']")
    DECALAGE_BARRE_PX = 160

    # Infobulle affichée au survol du lien de date.
    INFOBULLE = (By.CSS_SELECTOR, "[role='tooltip']")

    # Session fermée : redirection ou formulaire de connexion.
    URL_DECONNEXION = ("/login", "checkpoint")
    FORMULAIRE_CONNEXION = (By.CSS_SELECTOR, "form[action*='login'] input[name='email']")

    # Bannière cookies : on refuse les cookies optionnels.
    BOUTON_REFUS_COOKIES = (By.XPATH,
        "//div[@role='button' or self::button][.//span["
        "contains(., 'Refuser les cookies optionnels') or "
        "contains(., 'Autoriser uniquement les cookies essentiels') or "
        "contains(., 'Decline optional cookies') or "
        "contains(., 'Only allow essential cookies')]]")


class PublicationLocators:
    """Éléments à l'intérieur d'une publication."""

    # Texte de la publication.
    MESSAGE = '[data-ad-preview="message"], [data-ad-comet-preview="message"]'
    BOUTON = 'div[role="button"]'
    TEXTE_VOIR_PLUS = r"^(En voir plus|Voir plus|See more)$"
    SUFFIXE_A_RETIRER = r"\s*…?\s*(En voir plus|Voir moins|See more|See less)\s*$"

    # Photos (liens vers /photo) ; à défaut, la plus grande image du CDN (vidéo, lien).
    PHOTOS = 'a[href*="/photo"] img, a[href*="/photos/"] img'
    MOTIF_CDN_IMAGES = r"fbcdn|scontent"
    LARGEUR_MIN_IMAGE_PX = 200

    # Compteurs : lus dans les aria-label (« J’aime : 12 personnes », « …, 3 partages »).
    LIBELLES = "[aria-label]"
    MOTIF_PUBLICATION_RENDUE = r"publication|post"

    # Lien de date : petit lien de l'en-tête, sans texte lisible (texte brouillé par Facebook),
    # qui n'est ni un nom d'auteur ni un lien de story.
    LIENS = "a[href]"
    HAUTEUR_ENTETE_PX = 120
    LARGEUR_MAX_LIEN_DATE_PX = 220
    MOTIF_LIEN_EXCLU = r"/stories/"
    CARACTERES_INVISIBLES = r"[͏​-‍﻿]"

    @classmethod
    def pour_js(cls) -> dict:
        """Valeurs transmises aux scripts JavaScript (arguments[1])."""
        return {
            "message": cls.MESSAGE, "bouton": cls.BOUTON,
            "voirPlus": cls.TEXTE_VOIR_PLUS, "suffixe": cls.SUFFIXE_A_RETIRER,
            "photos": cls.PHOTOS, "cdn": cls.MOTIF_CDN_IMAGES, "largeurMin": cls.LARGEUR_MIN_IMAGE_PX,
            "libelles": cls.LIBELLES, "rendue": cls.MOTIF_PUBLICATION_RENDUE,
            "liens": cls.LIENS, "hauteurEntete": cls.HAUTEUR_ENTETE_PX,
            "largeurMaxDate": cls.LARGEUR_MAX_LIEN_DATE_PX, "exclu": cls.MOTIF_LIEN_EXCLU,
            "invisibles": cls.CARACTERES_INVISIBLES,
        }
