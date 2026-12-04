"""Page Object Model de Facebook.

    locators.py      tous les sélecteurs et repères du DOM (seul fichier à modifier si le HTML change)
    scripts.py       JavaScript exécuté dans la page, paramétré par les locators
    base_page.py     actions Selenium génériques (ouvrir, survoler, défiler, attendre)
    page_facebook.py PageFacebook : la page et son fil
    publication.py   Publication : une publication du fil (date, texte, images, compteurs)
"""

from .base_page import pause
from .page_facebook import PageFacebook
from .publication import ContenuBrut, Publication

__all__ = ["PageFacebook", "Publication", "ContenuBrut", "pause"]
