"""Socle commun des Page Objects : actions Selenium génériques, sans connaissance du DOM Facebook."""

from __future__ import annotations

import random
import time

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.action_chains import ActionChains


def pause(a: float = 1.2, b: float = 2.5) -> None:
    """Pause aléatoire entre deux actions (rythme humain, moins de charge sur le site)."""
    time.sleep(random.uniform(a, b))


class BasePage:
    def __init__(self, driver):
        self.driver = driver

    def ouvrir(self, url: str) -> None:
        self.driver.get(url)

    @property
    def url_courante(self) -> str:
        return self.driver.current_url

    def trouver(self, locator):
        return self.driver.find_elements(*locator)

    def js(self, script: str, *args):
        return self.driver.execute_script(script, *args)

    def js_async(self, script: str, *args):
        return self.driver.execute_async_script(script, *args)

    def survoler(self, element) -> bool:
        try:
            ActionChains(self.driver).move_to_element(element).perform()
            return True
        except WebDriverException:
            return False

    def afficher_en_haut(self, element, decalage_px: int = 0) -> None:
        self.js("arguments[0].scrollIntoView({block:'start'}); window.scrollBy(0, -arguments[1]);",
                element, decalage_px)

    def defiler(self, fraction_ecran: float = 0.9) -> None:
        self.js("window.scrollBy(0, window.innerHeight * arguments[0]);", fraction_ecran)

    def attendre(self, condition, essais: int = 12, intervalle: float = 0.2):
        """Réessaie `condition()` jusqu'à obtenir une valeur vraie (sans exception)."""
        for _ in range(essais):
            valeur = condition()
            if valeur:
                return valeur
            time.sleep(intervalle)
        return None
