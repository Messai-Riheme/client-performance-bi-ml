# Déploiement

## Docker Compose (recommandé)

```bash
cp .env.example .env          # puis remplacer chaque valeur change_me
docker compose up --build -d --wait
```

| Service | Image | Port hôte | Health check |
|---|---|---|---|
| `db` | `mariadb:10.11` | - | `healthcheck.sh --connect --innodb_initialized` |
| `api` | `deployment/api/Dockerfile` (Python 3.12, gunicorn, utilisateur non root) | `5000` | `GET /health` |
| `web` | `web/Dockerfile` (PHP 8.2 + Apache, `APP_ENV=prod`) | `8080` | `GET /health` (base de données + API) |

* `web` ne démarre qu'une fois `db` et `api` **healthy** (`depends_on: condition: service_healthy`).
* Le point d'entrée du conteneur web vide le cache, le préchauffe et applique les migrations Doctrine.
* Le modèle est entraîné **au build** de l'image API sur l'échantillon synthétique (même données + même graine
  = même modèle), l'image n'a donc besoin d'aucun fichier externe.
* Les variables obligatoires (`DB_PASSWORD`, `DB_ROOT_PASSWORD`, `APP_SECRET`) font échouer `docker compose`
  avec un message clair si elles manquent.

Créer un premier compte : http://localhost:8080/register, puis se connecter sur http://localhost:8080.

## Sans Docker (développement)

```bash
# API
python -m venv .venv && .venv/Scripts/activate      # Linux/macOS : source .venv/bin/activate
pip install -r requirements-dev.txt && pip install -e . --no-deps
clientperf all                                      # données -> entrepôt -> KPI -> modèle
clientperf serve                                    # http://127.0.0.1:5000/health

# Web (PHP 8.2, Composer, MariaDB/MySQL locale, ex. XAMPP)
cd web
composer install
# .env.local : DATABASE_URL, APP_SECRET
php bin/console doctrine:database:create
php bin/console doctrine:migrations:migrate
php -S 127.0.0.1:8000 -t public
```

## Sécurité

* Aucun secret versionné : `web/.env` ne contient que des valeurs de développement, les secrets réels vont dans
  `.env` (Compose) ou `web/.env.local`, ignorés par Git. Un test (`test_no_secrets_in_text_files`) le vérifie.
* Toutes les pages métier exigent une authentification (`ROLE_USER`), les formulaires sont protégés par CSRF.
* Symfony est passé de 6.0 (fin de vie, 70 avis de sécurité signalés par `composer audit`) à **6.4 LTS**
  (0 avis au moment de la mise à jour).
* L'API refuse les entrées non numériques, négatives ou infinies (HTTP 400), n'utilise pas le mode debug et tourne
  sous un utilisateur non root.
* Seuls des bundles de modèle produits par ce projet doivent être chargés (joblib/pickle peut exécuter du code).

## Intégration continue

`.github/workflows/ci.yml` : ruff + pytest (avec couverture), lints Symfony + PHPUnit + `composer audit`, puis build
et démarrage complet de la stack Docker avec vérification des health checks.
