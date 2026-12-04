# fbscraper — publications Facebook DDD / BRT / TER → API « actualités scrapées »

Toutes les **59 minutes**, le scraper lit les Pages Facebook des réseaux de transport et
ne garde que les **nouvelles publications du jour**. Il les **ajoute** au fichier JSON du
jour, puis **envoie uniquement ces nouvelles publications** à l'API back-end.

| Page Facebook | Réseau |
|---|---|
| https://www.facebook.com/demdikkofficiel | DDD |
| https://www.facebook.com/sunubrtofficiel | BRT |
| https://www.facebook.com/terdedakar | TER |

## Sommaire
1. [Organisation du dépôt](#organisation-du-dépôt)
2. [Si Facebook change son HTML (Page Object Model)](#si-facebook-change-son-html-page-object-model)
3. [Installation locale avec uv](#installation-locale-avec-uv)
4. [Session Facebook (cookies)](#session-facebook-cookies)
5. [Utilisation](#utilisation)
6. [Collecte incrémentale](#collecte-incrémentale)
7. [Envoi à l'API](#envoi-à-lapi)
8. [Déploiement](#déploiement)
9. [Configuration](#configuration)
10. [Tests](#tests)
11. [Dépannage](#dépannage)

---

## Organisation du dépôt

```
fb-transport-scraper/
├── src/fbscraper/
│   ├── cli.py            commandes : login, run, boucle, envoyer
│   ├── run.py            un passage : collecte → JSON du jour → API
│   ├── collecte.py       règles métier (nouvelles publications, arrêt) — aucun sélecteur
│   ├── pages/            ★ Page Object Model de Facebook
│   │   ├── locators.py       tous les sélecteurs du DOM (seul fichier à modifier si le HTML change)
│   │   ├── scripts.py        JavaScript exécuté dans la page, paramétré par les locators
│   │   ├── base_page.py      actions Selenium génériques (ouvrir, survoler, défiler, attendre)
│   │   ├── page_facebook.py  PageFacebook : la page, son fil, ses infobulles, la session
│   │   └── publication.py    Publication : date, lien, texte, images, compteurs
│   ├── storage.py        JSON du jour (ajout sans écrasement), état des passages
│   ├── api.py            client de l'API (connexion, liste, insertion, règles de validation)
│   ├── browser.py        démarrage de Chrome, export/import des cookies Facebook
│   ├── parsing.py        dates FR/EN, nombres (« 5,7 K »), compteurs, nettoyage des liens
│   └── config.py         configuration (variables d'environnement / .env)
├── tests/                tests pytest (dont un faux Facebook et une fausse API)
├── deploy/systemd/       variante de déploiement sans Docker
├── Dockerfile · docker-compose.yml · .env.example
├── pyproject.toml · uv.lock
└── data/ · secrets/      (non versionnés) JSON produits, état, cookies
```

## Si Facebook change son HTML (Page Object Model)

Les couches sont séparées :

```
collecte.py  (que garder, quand s'arrêter)
     │  appelle
pages/page_facebook.py · pages/publication.py   (que sait-on faire sur la page)
     │  lisent
pages/locators.py   (où sont les éléments dans le DOM)
```

En cas de changement du HTML, on modifie **`pages/locators.py`** et rien d'autre :

| Symptôme dans les logs | À vérifier dans `locators.py` |
|---|---|
| « 0 nouvelle publication » alors qu'il y en a | `PageLocators.PUBLICATION`, `ATTRIBUT_POSITION` |
| « date illisible, ignorée » | `INFOBULLE`, `PublicationLocators.HAUTEUR_ENTETE_PX`, `LARGEUR_MAX_LIEN_DATE_PX` |
| description vide ou tronquée (« … En voir plus ») | `MESSAGE`, `TEXTE_VOIR_PLUS`, `SUFFIXE_A_RETIRER` |
| aucune image | `PHOTOS`, `MOTIF_CDN_IMAGES` |
| compteurs à 0 | `LIBELLES` (+ expressions de `parsing.parse_counters` si la langue change) |
| « Session Facebook fermée » à tort | `URL_DECONNEXION`, `FORMULAIRE_CONNEXION` |

Les scripts JavaScript (`pages/scripts.py`) ne contiennent aucun sélecteur : ils reçoivent
ceux de `locators.py` en paramètre. Pour tester un nouveau sélecteur, ouvre la page dans
Chrome, puis la console (F12), et lance par exemple :
`document.querySelectorAll('[aria-posinset]').length`.

## Installation locale avec uv

Prérequis : [uv](https://docs.astral.sh/uv/) et Google Chrome (ou Chromium).

```bash
uv sync                 # crée .venv et installe les dépendances figées dans uv.lock
cp .env.example .env    # puis renseigner API_MOT_DE_PASSE
```

Selenium télécharge automatiquement le ChromeDriver correspondant à ta version de Chrome.

## Session Facebook (cookies)

Facebook impose d'être connecté. On se connecte **une fois, à la main**, sur un poste avec
écran. La session est exportée dans `secrets/fb_cookies.json`, puis rechargée par le
scraper, y compris sur un serveur.

```bash
uv run fbscraper login
```

Une fenêtre Chrome s'ouvre. Connecte-toi, puis appuie sur Entrée dans le terminal.
Le fichier `secrets/fb_cookies.json` est créé. **C'est un secret** : il donne accès au
compte Facebook. Garde-le hors de Git (déjà dans `.gitignore`).

Utilise de préférence un compte dédié au scraper plutôt qu'un compte personnel.
Le scraper met à jour ce fichier après chaque passage, car Facebook renouvelle certains
cookies. Si les logs affichent « Session Facebook fermée », refais `login` et recopie le
fichier sur le serveur.

## Utilisation

```bash
uv run fbscraper run                     # un passage maintenant
uv run fbscraper boucle                  # un passage toutes les 59 minutes (Ctrl+C pour arrêter)
uv run fbscraper run --reseaux BRT TER   # seulement certaines pages
uv run fbscraper run --sans-api          # JSON seulement
uv run fbscraper envoyer                 # renvoyer à l'API ce qui n'a pas pu l'être, sans scraper
uv run fbscraper run --depuis 2026-12-03T08:00   # forcer le seuil de date (tests)
```

Un verrou (`data/.verrou`) empêche deux passages de tourner en même temps.

## Collecte incrémentale

```
data/
├── posts/
│   ├── posts_2026-12-03.json
│   └── posts_2026-12-04.json   ← un fichier par jour de publication, complété à chaque passage
├── etat.json                   ← heure du dernier passage réussi, par réseau
└── chrome-profile/
```

À chaque passage, pour chaque page :

1. Le scraper lit la **date** de chaque publication, du haut du fil vers le bas, sans
   l'extraire.
2. Il ignore une publication si elle est **déjà dans le JSON**, ou si elle est **plus
   ancienne que le seuil**.
3. Il s'**arrête** dès qu'il trouve 2 publications de suite déjà connues ou anciennes. Le
   fil est chronologique, donc la suite l'est aussi. Le seuil est à 2 et non à 1 pour
   qu'une publication épinglée en tête de page ne bloque pas la collecte.
4. Il extrait les nouvelles publications (texte complet, jusqu'à 5 images en base64,
   compteurs) et les **ajoute** au fichier du jour, sans écraser l'existant.

**Seuil :** c'est le début de la journée. Si le dernier passage date d'hier soir, le seuil
recule jusqu'à ce passage, moins 10 minutes. Ainsi, une publication de 23 h 40 n'est pas
perdue au passage de 00 h 30 ; elle est rangée dans le fichier de son jour.

**Clé d'unicité :** le réseau et le lien permanent de la publication. Les paramètres de
suivi `__cft__` et `__tn__` sont retirés du lien.

**Page en erreur :** si une page échoue, son seuil n'avance pas. Elle sera reprise au
passage suivant.

Chaque publication du JSON contient :
`reseau, page, date_publication, url_post, description, images_base64 (≤ 5, sans préfixe
data:), images_types, nb_images, reactions_total, commentaires, partages, collecte_le,
api_statut, api_id`.

## Envoi à l'API

Après chaque passage, le scraper envoie les publications **pas encore envoyées** : celles de
ce passage, plus celles d'un passage précédent dont l'envoi avait échoué. Les autres ne
sont jamais renvoyées.

- `POST {API_URL}/auth/login` : le jeton est lu dans `results.accessToken`. En cas de 401
  (jeton expiré), le scraper se reconnecte automatiquement.
- `GET {API_URL}/scraper/actualites-scrapees?reseau=…&page=…&taille=…` : liste ce qui est
  déjà en base, pour ne pas créer de doublon (même réseau, même description).
- `POST {API_URL}/scraper/actualites-scrapees` avec `{"description", "imagesBase64", "reseau"}`.

Le scraper respecte les règles de validation de l'API, lues dans `/v3/api-docs` :

- description de 5 à 5000 caractères : coupée au-delà, publication ignorée en dessous ;
- 5 images au plus, en JPEG, PNG, GIF ou WebP (format vérifié sur le contenu) ;
- 1 Mo au plus par image une fois décodée.

Le champ `api_statut` de chaque publication du JSON vaut `envoyée`, `déjà présente`,
`ignorée : …` ou `erreur … : …`. Une publication en erreur sera renvoyée au passage
suivant.

## Déploiement

### Docker (recommandé)

L'image contient Python 3.12, uv, Chromium, ChromeDriver et Xvfb. Chrome y tourne avec
une fenêtre dans un écran virtuel, car Facebook bloque plus souvent le mode headless.

```bash
# Sur le serveur
git clone <dépôt> fbscraper && cd fbscraper
cp .env.example .env && nano .env            # identifiants API
mkdir -p data secrets && sudo chown -R 1000:1000 data secrets   # l'image tourne avec l'UID 1000
# copier secrets/fb_cookies.json produit par « fbscraper login » sur ton poste
docker compose up -d --build
docker compose logs -f                       # suivre les passages
```

Le conteneur fait un passage au démarrage, puis toutes les 59 minutes, et redémarre tout
seul (`restart: unless-stopped`). Il est marqué en mauvaise santé (`unhealthy`) si aucun
passage n'a eu lieu depuis 2 h 10. Le fuseau `Africa/Dakar` fixe le « jour » et l'heure des
dates Facebook.

### Sans Docker (systemd)

Voir `deploy/systemd/fbscraper.service` : un service `fbscraper boucle` lancé sous
`xvfb-run`, qui redémarre tout seul.

## Configuration

Toutes les variables se règlent dans `.env` (voir `.env.example`).

| Variable | Défaut | Rôle |
|---|---|---|
| `API_URL` | staging | Base de l'API (`…/api`) |
| `API_IDENTIFIANT` / `API_MOT_DE_PASSE` | — | Compte de l'API. Sans eux, l'envoi est sauté. |
| `PAGES` | les 3 pages | `URL=RESEAU,URL=RESEAU…` (réseaux : DDD, AFTU, BRT, TER) |
| `INTERVALLE_MINUTES` | `59` | Intervalle du mode `boucle`, compté de début à début |
| `MAX_POSTS_PAR_PAGE` | `40` | Garde-fou : publications examinées au plus par page |
| `DATA_DIR` | `data` | JSON, état, profil Chrome |
| `FB_COOKIES_FILE` | `secrets/fb_cookies.json` | Session Facebook |
| `HEADLESS` | `false` | Chrome sans fenêtre (déconseillé avec Facebook) |
| `CHROME_BIN` / `CHROMEDRIVER` | auto | Chemins de Chromium et du pilote (fixés dans l'image) |
| `CHROME_NO_SANDBOX` | `false` | `true` dans un conteneur |
| `LOG_LEVEL` | `INFO` | `DEBUG` pour voir chaque publication examinée |

## Tests

```bash
uv run pytest -m "not selenium"   # rapides, sans navigateur
uv run pytest                     # + test de bout en bout avec un vrai Chrome
```

Le test de bout en bout lance Chrome sur un **faux Facebook local**, qui reproduit le DOM
lu par les Page Objects, et sur une **fausse API**. Il fait 3 passages successifs et vérifie
que seules les nouvelles publications sont ajoutées au JSON et envoyées. Il n'accède jamais
à facebook.com.

## Dépannage

| Message | Cause probable / solution |
|---|---|
| `Session Facebook fermée` | Cookies expirés : `uv run fbscraper login`, puis recopier `secrets/fb_cookies.json` |
| `Un autre passage est déjà en cours` | Un passage tourne encore, ou le processus a été tué : vérifier, puis relancer |
| `date illisible, ignorée` à chaque publication | Le DOM a changé : voir [Page Object Model](#si-facebook-change-son-html-page-object-model) |
| `Connexion à l'API refusée` | Identifiants `.env` ; les publications restent en attente et repartent au passage suivant |
| `This version of ChromeDriver only supports…` | Retirer le vieux `chromedriver` du PATH, ou fixer `CHROMEDRIVER` |

> Les conditions d'utilisation de Meta encadrent la collecte automatisée. Le scraper
> limite le volume : seulement les nouvelles publications, des pauses entre les actions et
> aucun commentaire d'internaute collecté. Pour un usage durable, un accès administrateur
> aux pages (API Graph) reste la voie officielle.
