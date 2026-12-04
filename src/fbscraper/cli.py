"""Ligne de commande : fbscraper {login, run, boucle, envoyer}."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from .browser import connexion_manuelle
from .config import Config
from .collecte import NonConnecte
from .run import envoyer_en_attente, executer
from .storage import Stockage

log = logging.getLogger("fbscraper")


@contextmanager
def verrou(chemin: Path):
    """Empêche deux passages de tourner en même temps (cron, timer systemd, boucle…)."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    f = open(chemin, "a+")
    try:
        try:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:  # Windows
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        raise SystemExit(f"Un autre passage est déjà en cours (verrou {chemin}).") from None
    try:
        yield
    finally:
        f.close()


def _passage(cfg: Config, args) -> int:
    depuis = datetime.fromisoformat(args.depuis) if getattr(args, "depuis", None) else None
    try:
        with verrou(cfg.data_dir / ".verrou"):
            executer(cfg, reseaux=args.reseaux, sans_api=args.sans_api, depuis=depuis)
        return 0
    except NonConnecte as e:
        log.error("%s", e)
        return 2


def cmd_run(cfg, args) -> int:
    return _passage(cfg, args)


def cmd_boucle(cfg, args) -> int:
    """Un passage toutes les INTERVALLE_MINUTES (59 par défaut), compté de début à début."""
    arret = {"demande": False}

    def _stop(signum, _frame):
        log.info("Signal %s reçu : arrêt après le passage en cours.", signum)
        arret["demande"] = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    intervalle = timedelta(minutes=cfg.intervalle_minutes)
    log.info("Mode boucle : un passage toutes les %s minutes.", f"{cfg.intervalle_minutes:g}")
    while not arret["demande"]:
        debut = datetime.now()
        try:
            _passage(cfg, args)
        except SystemExit as e:  # verrou occupé
            log.warning("%s", e)
        except Exception:  # noqa: BLE001 — la boucle ne doit jamais mourir
            log.exception("Passage en échec.")
        prochain = debut + intervalle
        log.info("Prochain passage à %s.", f"{prochain:%H:%M}")
        while not arret["demande"] and datetime.now() < prochain:
            time.sleep(1)
    return 0


def cmd_envoyer(cfg, args) -> int:
    with verrou(cfg.data_dir / ".verrou"):
        fin = date.today()
        envoyer_en_attente(cfg, Stockage(cfg.data_dir), fin - timedelta(days=args.jours - 1), fin)
    return 0


def cmd_login(cfg, args) -> int:
    connexion_manuelle(cfg)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fbscraper",
                                 description="Collecte des publications Facebook DDD / BRT / TER et envoi à l'API.")
    ap.add_argument("--env", help="Fichier .env à charger (défaut : .env du dossier courant)")
    sous = ap.add_subparsers(dest="commande", required=True)

    sous.add_parser("login", help="Se connecter à Facebook à la main et exporter les cookies")

    for nom, aide in (("run", "Un seul passage"), ("boucle", "Un passage toutes les INTERVALLE_MINUTES")):
        p = sous.add_parser(nom, help=aide)
        p.add_argument("--reseaux", nargs="+", choices=["DDD", "AFTU", "BRT", "TER"],
                       help="Limiter à certains réseaux")
        p.add_argument("--sans-api", action="store_true", help="Ne rien envoyer à l'API")
        if nom == "run":
            p.add_argument("--depuis", metavar="AAAA-MM-JJTHH:MM",
                           help="Forcer le seuil de date (tests) au lieu du dernier passage")

    p = sous.add_parser("envoyer", help="Envoyer à l'API les publications en attente, sans scraper")
    p.add_argument("--jours", type=int, default=2, help="Nombre de jours de fichiers à parcourir (défaut 2)")

    args = ap.parse_args(argv)
    cfg = Config.depuis_env(args.env)
    logging.basicConfig(level=cfg.log_level, stream=sys.stdout,
                        format="%(asctime)s %(levelname)-7s %(name)s — %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    logging.getLogger("selenium").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    return {"login": cmd_login, "run": cmd_run, "boucle": cmd_boucle, "envoyer": cmd_envoyer}[args.commande](cfg, args)


if __name__ == "__main__":
    sys.exit(main())
