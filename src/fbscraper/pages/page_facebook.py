"""Page Object : une Page Facebook (fil de publications)."""

from __future__ import annotations

from selenium.common.exceptions import WebDriverException

from .base_page import BasePage, pause
from .locators import PageLocators as L
from .publication import Publication


class PageFacebook(BasePage):
    def charger(self, url: str) -> "PageFacebook":
        self.ouvrir(url)
        pause(3, 5)
        self.refuser_cookies()
        return self

    def refuser_cookies(self) -> None:
        for bouton in self.trouver(L.BOUTON_REFUS_COOKIES):
            try:
                bouton.click()
                pause(1, 2)
                return
            except WebDriverException:
                pass

    def est_deconnectee(self) -> bool:
        if any(m in self.url_courante for m in L.URL_DECONNEXION):
            return True
        return bool(self.trouver(L.FORMULAIRE_CONNEXION))

    def publications(self) -> list[Publication]:
        """Publications présentes dans le DOM (rendues ou non : voir Publication.est_rendue)."""
        return [Publication(self, el) for el in self.trouver(L.PUBLICATION)]

    def defiler_le_fil(self) -> None:
        self.defiler(0.9)

    # -- infobulles (utilisées par Publication pour lire la date) --------------
    def textes_infobulles(self) -> list[str]:
        return [t for t in (el.text.strip() for el in self.trouver(L.INFOBULLE)) if t]

    def fermer_infobulles(self) -> None:
        barre = self.trouver(L.BARRE_NAVIGATION)
        if barre:
            self.survoler(barre[0])
        self.attendre(lambda: not self.trouver(L.INFOBULLE), essais=10)
