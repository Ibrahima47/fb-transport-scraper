"""Démarrage de Chrome et gestion de la session Facebook (cookies)."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

from .config import Config

log = logging.getLogger(__name__)
FB_ACCUEIL = "https://www.facebook.com/"


def creer_driver(cfg: Config, headless: bool | None = None) -> webdriver.Chrome:
    opts = Options()
    if cfg.chrome_bin:
        opts.binary_location = cfg.chrome_bin
    cfg.profile_dir.mkdir(parents=True, exist_ok=True)
    opts.add_argument(f"--user-data-dir={cfg.profile_dir.resolve()}")
    opts.add_argument("--window-size=1280,1000")
    opts.add_argument("--lang=fr-FR")
    opts.add_argument("--disable-notifications")
    # Cookies du profil chiffrés avec une clé fixe : profil utilisable sur un serveur sans trousseau.
    opts.add_argument("--password-store=basic")
    if cfg.no_sandbox:  # nécessaire dans un conteneur Docker
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
    if cfg.headless if headless is None else headless:
        opts.add_argument("--headless=new")
    service = Service(executable_path=cfg.chromedriver) if cfg.chromedriver else Service()
    driver = webdriver.Chrome(options=opts, service=service)
    driver.set_page_load_timeout(60)
    driver.set_script_timeout(30)
    return driver


# --------------------------------------------------------------------------- #
#  Cookies : la session Facebook ouverte une fois sur un poste est exportée dans
#  un fichier JSON, puis rechargée sur le serveur (portable entre Windows/Mac/Linux).
# --------------------------------------------------------------------------- #

def sauver_cookies(driver, chemin: Path) -> int:
    cookies = [c for c in driver.get_cookies() if "facebook.com" in c.get("domain", "")]
    if not cookies:
        return 0
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(json.dumps(cookies, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, chemin)
    return len(cookies)


def charger_cookies(driver, chemin: Path) -> int:
    if not chemin.exists():
        return 0
    cookies = json.loads(chemin.read_text(encoding="utf-8"))
    driver.get(FB_ACCUEIL)
    n = 0
    for c in cookies:
        c = {k: v for k, v in c.items() if k in {"name", "value", "domain", "path", "secure",
                                                  "httpOnly", "expiry", "sameSite"}}
        if c.get("sameSite") not in {"Strict", "Lax", "None"}:
            c.pop("sameSite", None)
        if "expiry" in c:
            c["expiry"] = int(c["expiry"])
        try:
            driver.add_cookie(c)
            n += 1
        except WebDriverException as e:
            log.debug("Cookie %s refusé : %s", c.get("name"), e)
    driver.refresh()
    return n


def connexion_manuelle(cfg: Config) -> None:
    """Ouvre Chrome (avec fenêtre), l'utilisateur se connecte, la session est exportée."""
    driver = creer_driver(cfg, headless=False)
    try:
        driver.get(FB_ACCUEIL)
        input("Connecte-toi à Facebook dans la fenêtre Chrome, puis appuie sur Entrée ici… ")
        n = sauver_cookies(driver, cfg.cookies_file)
        if not any(c["name"] == "c_user" for c in driver.get_cookies()):
            print("Attention : la session ne semble pas ouverte (cookie c_user absent).")
        print(f"{n} cookies enregistrés dans {cfg.cookies_file} (à copier sur le serveur, à garder secret).")
    finally:
        driver.quit()
