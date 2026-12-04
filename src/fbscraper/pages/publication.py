"""Page Object (composant) : une publication du fil."""

from __future__ import annotations

import base64
import logging
import time
import urllib.request
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from selenium.common.exceptions import JavascriptException, TimeoutException

from . import scripts
from .base_page import pause
from .locators import PageLocators, PublicationLocators

if TYPE_CHECKING:
    from .page_facebook import PageFacebook

log = logging.getLogger(__name__)


@dataclass
class ContenuBrut:
    texte: str
    libelles: list[str] = field(default_factory=list)
    images: list[str] = field(default_factory=list)  # URLs


class Publication:
    def __init__(self, page: "PageFacebook", element):
        self.page = page
        self.element = element
        self._L = PublicationLocators.pour_js()

    @property
    def position(self) -> str | None:
        return self.element.get_attribute(PageLocators.ATTRIBUT_POSITION)

    def afficher(self) -> None:
        self.page.afficher_en_haut(self.element, PageLocators.DECALAGE_BARRE_PX)

    def est_rendue(self) -> bool:
        """Faux si le conteneur est encore vide (chargement, ou vidé par la virtualisation du fil)."""
        return bool(self.page.js(scripts.EST_RENDUE, self.element, self._L))

    def attendre_rendu(self) -> bool:
        if self.est_rendue():
            return True
        pause(1.5, 2.5)
        return self.est_rendue()

    def lire_date_et_lien(self) -> tuple[str | None, str | None]:
        """Survole le lien de date : Facebook affiche la date complète en infobulle
        et remplace son href par le lien permanent de la publication."""
        try:
            candidats = self.page.js(scripts.LIENS_DATE_CANDIDATS, self.element, self._L) or []
        except JavascriptException:
            return None, None
        for lien in candidats[:4]:
            if not self.page.survoler(lien):
                continue
            bulles = self.page.attendre(self.page.textes_infobulles)
            if bulles:
                href = lien.get_attribute("href")
                self.page.fermer_infobulles()
                return bulles[-1], href
        self.page.fermer_infobulles()
        return None, None

    def deplier_texte(self) -> None:
        if self.page.js(scripts.DEPLIER_TEXTE, self.element, self._L):
            time.sleep(0.8)

    def lire_contenu(self) -> ContenuBrut:
        brut = self.page.js(scripts.LIRE_CONTENU, self.element, self._L) or {}
        return ContenuBrut(brut.get("texte", ""), brut.get("libelles", []), brut.get("images", []))

    def image_en_base64(self, src: str) -> tuple[str | None, str | None]:
        """Base64 SANS préfixe « data:...;base64, ». Dans le navigateur d'abord, sinon en Python."""
        try:
            res = self.page.js_async(scripts.IMAGE_EN_BASE64, src) or {}
            if res.get("b64"):
                return res["b64"], res.get("type")
        except (TimeoutException, JavascriptException):
            pass
        try:
            ua = self.page.js("return navigator.userAgent")
            with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": ua}), timeout=30) as r:
                return base64.b64encode(r.read()).decode("ascii"), r.headers.get_content_type()
        except Exception as e:  # noqa: BLE001
            log.warning("Image non récupérée (%s) : %s", src[:80], e)
            return None, None
