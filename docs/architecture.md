# Architecture

```mermaid
flowchart LR
    subgraph Sources
        X1[EXPORT 2022-2023<br/>Excel / CSV]
        X2[LOCAL 2022-2023<br/>Excel / CSV]
    end
    subgraph Python["Python - package clientperf"]
        L[loaders<br/>renommage colonnes] --> C[cleaning<br/>normalisation + flags dq_*]
        C --> V[validation<br/>rapport qualité]
        C --> W[star_schema<br/>dimensions + fact_invoice]
        W --> K[KPIs pandas = SQL]
        K --> P[dashboard PNG]
        C --> M[ml.train<br/>CV répétée + sélection]
        M --> B[(model bundle<br/>joblib)]
        B --> A[API Flask<br/>/predict /health]
    end
    subgraph BI
        DW[(MariaDB / SQLite<br/>entrepôt)] --> PBI[Power BI<br/>publish to web]
    end
    subgraph Web["Symfony 6.4"]
        S[Login / Register] --> D[Dashboard<br/>iframe Power BI]
        S --> F[Formulaire prédiction] -->|HTTP JSON| A
    end
    X1 & X2 --> L
    W --> DW
```

## Composants

| Dossier | Rôle | Technologie |
|---|---|---|
| `src/clientperf/data` | lecture des extraits, nettoyage, contrôles qualité, générateur synthétique | pandas |
| `src/clientperf/bi` | modèle en étoile, KPIs, export SQLite/CSV, tableau de bord statique | pandas, SQLite, matplotlib |
| `sql/` | DDL de l'entrepôt (MariaDB) et requêtes KPI nommées | SQL |
| `src/clientperf/ml` | cible, modèles candidats, validation croisée, persistance, étude du risque de recouvrement | scikit-learn |
| `src/clientperf/api` | micro-service de prédiction | Flask + gunicorn |
| `web/` | application web (authentification, tableau de bord Power BI, prédiction) | Symfony 6.4, Doctrine, Twig |
| `deployment/`, `docker-compose.yml` | conteneurs MariaDB + API + web avec health checks | Docker |
| `tests/`, `web/tests/` | tests automatisés | pytest, PHPUnit |

## Flux de prédiction

1. L'utilisateur authentifié saisit le CA (TND) et le recouvrement (€) dans `/prediction` (jeton CSRF).
2. `PredictionController` valide les montants puis appelle `PredictionApiClient` (Symfony HttpClient, timeout).
3. L'API Flask valide à nouveau l'entrée, applique le modèle et renvoie `prediction`, `label`,
   `probability`, la décision de la règle métier et les seuils.
4. Toute erreur (API arrêtée, entrée invalide) est convertie en message lisible, jamais en page 500.

## Configuration

Toute la configuration passe par des variables d'environnement (voir `.env.example`, `web/.env`) :
`DATABASE_URL`, `APP_SECRET`, `PREDICTION_API_URL`, `PREDICTION_API_TIMEOUT`, `POWERBI_EMBED_URL`,
`MODEL_PATH`, `CLIENTPERF_RAW_DIR`, `LOG_LEVEL`.
