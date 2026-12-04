"""Configuration, lue dans les variables d'environnement (et le fichier .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

# Pages suivies : "URL=RESEAU" séparés par des virgules.
PAGES_DEFAUT = ",".join([
    "https://www.facebook.com/demdikkofficiel=DDD",
    "https://www.facebook.com/sunubrtofficiel=BRT",
    "https://www.facebook.com/terdedakar=TER",
])
API_URL_DEFAUT = "https://backend-joj2026-staging.apps.origins.l1.heritage.africa/api"
RESEAUX_API = {"DDD", "AFTU", "BRT", "TER"}


@dataclass(frozen=True)
class Page:
    url: str
    reseau: str

    @property
    def slug(self) -> str:
        return urlparse(self.url).path.strip("/").split("/")[-1] or self.url


def parse_pages(valeur: str) -> list[Page]:
    pages = []
    for item in filter(None, (x.strip() for x in valeur.split(","))):
        url, _, reseau = item.rpartition("=")
        if not url or not reseau:
            raise ValueError(f"Page mal formée (attendu URL=RESEAU) : {item!r}")
        reseau = reseau.strip().upper()
        if reseau not in RESEAUX_API:
            raise ValueError(f"Réseau inconnu {reseau!r} (attendu : {', '.join(sorted(RESEAUX_API))})")
        pages.append(Page(url.strip(), reseau))
    return pages


def _bool(valeur: str | None, defaut: bool = False) -> bool:
    if valeur is None or valeur == "":
        return defaut
    return valeur.strip().lower() in {"1", "true", "oui", "yes", "on"}


@dataclass
class Config:
    pages: list[Page]
    data_dir: Path
    profile_dir: Path
    cookies_file: Path
    intervalle_minutes: float
    max_posts: int
    headless: bool
    chrome_bin: str | None
    chromedriver: str | None
    no_sandbox: bool
    api_url: str
    api_identifiant: str | None
    api_mot_de_passe: str | None
    log_level: str

    @classmethod
    def depuis_env(cls, env_file: str | os.PathLike | None = None) -> "Config":
        load_dotenv(env_file or ".env", override=False)
        g = os.environ.get
        data_dir = Path(g("DATA_DIR", "data"))
        return cls(
            pages=parse_pages(g("PAGES", PAGES_DEFAUT)),
            data_dir=data_dir,
            profile_dir=Path(g("CHROME_PROFILE_DIR", str(data_dir / "chrome-profile"))),
            cookies_file=Path(g("FB_COOKIES_FILE", "secrets/fb_cookies.json")),
            intervalle_minutes=float(g("INTERVALLE_MINUTES", "59")),
            max_posts=int(g("MAX_POSTS_PAR_PAGE", "40")),
            headless=_bool(g("HEADLESS"), False),
            chrome_bin=g("CHROME_BIN") or None,
            chromedriver=g("CHROMEDRIVER") or None,
            no_sandbox=_bool(g("CHROME_NO_SANDBOX"), False),
            api_url=g("API_URL", API_URL_DEFAUT).rstrip("/"),
            api_identifiant=g("API_IDENTIFIANT") or None,
            api_mot_de_passe=g("API_MOT_DE_PASSE") or None,
            log_level=g("LOG_LEVEL", "INFO").upper(),
        )
