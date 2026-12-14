# Client Performance BI & ML

**Entrepôt de données, KPIs Power BI et modèle de prédiction de la performance client, servis par une application web Symfony et une API Flask**

[![CI](https://github.com/Messai-Riheme/client-performance-bi-ml/actions/workflows/ci.yml/badge.svg)](https://github.com/Messai-Riheme/client-performance-bi-ml/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.6-F7931E?logo=scikitlearn&logoColor=white)
![Symfony](https://img.shields.io/badge/Symfony-6.4_LTS-000000?logo=symfony&logoColor=white)
![Power BI](https://img.shields.io/badge/Power_BI-dashboard-F2C811?logo=powerbi&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

Projet réalisé pendant mon **stage de fin d'études de Licence chez Bee Coders** (Tunisie, été 2024), pour le
compte d'une société de services en études techniques, puis repris et industrialisé : code modulaire, données
synthétiques publiables, ré-évaluation du modèle sans fuite de données, tests automatisés et déploiement Docker.

---

## Sommaire

1. [Contexte et problème](#1-contexte-et-problème)
2. [Objectifs](#2-objectifs)
3. [Technologies](#3-technologies)
4. [Architecture](#4-architecture)
5. [Pipeline de données](#5-pipeline-de-données)
6. [Business Intelligence](#6-business-intelligence)
7. [Machine Learning](#7-machine-learning)
8. [Résultats](#8-résultats)
9. [Application web et déploiement](#9-application-web-et-déploiement)
10. [Installation et exécution](#10-installation-et-exécution)
11. [Tests](#11-tests)
12. [Données et confidentialité](#12-données-et-confidentialité)
13. [Perspectives](#13-perspectives)

---

## 1. Contexte et problème

L'entreprise suivait sa facturation dans des classeurs Excel séparés : un pour les **clients tunisiens (LOCAL, en
TND)** et un pour les **clients étrangers (EXPORT, en EUR)**, par année. Deux difficultés en découlaient :

* **Peu de visibilité** : chiffre d'affaires, recouvrement et créances ne pouvaient pas être consolidés ni comparés
  d'une année à l'autre ;
* **Aucune anticipation** : impossible de repérer rapidement les clients les plus performants ou les plus à risque.

## 2. Objectifs

* Nettoyer et fiabiliser les extraits (formats de dates, libellés, incohérences de montants).
* Modéliser un **entrepôt de données** (méthode Kimball) et définir des **KPIs** cohérents.
* Construire un **tableau de bord Power BI** (accueil, export, local).
* Entraîner et évaluer un **modèle de classification** de la performance client.
* Mettre le modèle à disposition dans une **application web** avec authentification.

## 3. Technologies

| Domaine | Outils |
|---|---|
| Préparation des données | Python, pandas, Jupyter ; Talend Open Studio pendant le stage (tMap, tDBInput, tDBOutput) |
| Entrepôt et SQL | modèle en étoile, MariaDB (DDL), SQLite (tests), SQL portable |
| BI | Power BI (rapport publié), matplotlib (tableau de bord reproductible) |
| Machine Learning | scikit-learn (arbre de décision, gradient boosting, HistGradientBoosting monotone, régression logistique, SVM) |
| API | Flask, gunicorn |
| Web | Symfony 6.4 LTS, Doctrine ORM, Twig, Symfony HttpClient |
| Qualité | pytest (53 tests), PHPUnit (10 tests), ruff, GitHub Actions |
| Déploiement | Docker, Docker Compose, health checks |

## 4. Architecture

```mermaid
flowchart LR
    X[Extraits Excel/CSV<br/>LOCAL + EXPORT] --> C[Nettoyage<br/>+ contrôles qualité]
    C --> W[(Entrepôt<br/>modèle en étoile)]
    W --> K[KPIs SQL / pandas]
    W --> PBI[Power BI]
    C --> M[Entraînement<br/>CV répétée]
    M --> B[(Modèle<br/>joblib)]
    B --> API[API Flask<br/>/predict /health]
    U((Utilisateur)) --> WEB[Symfony<br/>login · dashboard · prédiction]
    WEB -->|iframe| PBI
    WEB -->|HTTP JSON| API
    WEB --> DB[(MariaDB<br/>utilisateurs)]
```

```
client-performance-bi-ml/
├── src/clientperf/          # package Python
│   ├── data/                # lecture, nettoyage, validation, générateur synthétique
│   ├── bi/                  # modèle en étoile, KPIs, requêtes SQL, tableau de bord
│   ├── ml/                  # cible, modèles, évaluation, persistance, risque de recouvrement
│   ├── api/                 # API Flask
│   └── cli.py               # commande `clientperf`
├── sql/                     # DDL de l'entrepôt + requêtes KPI nommées
├── data/sample/             # extraits SYNTHÉTIQUES (mêmes colonnes que les vrais)
├── notebooks/               # walkthrough exécuté sur les données synthétiques
├── reports/                 # métriques, rapports qualité, figures (générés)
├── scripts/                 # audit du modèle d'origine
├── web/                     # application Symfony (+ Dockerfile, tests PHPUnit)
├── deployment/api/          # Dockerfile de l'API
├── tests/                   # tests pytest
├── docs/                    # architecture, BI, ML, déploiement
└── docker-compose.yml
```

Détails : [docs/architecture.md](docs/architecture.md).

## 5. Pipeline de données

`clientperf pipeline` enchaîne les étapes suivantes :

1. **Lecture** des deux extraits, avec leurs colonnes françaises, puis renommage vers un schéma canonique unique.
2. **Nettoyage** :
   * normalisation des libellés (`ELECTRICITE\n` devient `ELECTRICITE`, `france` devient `France`) ;
   * lecture explicite des trois formats de date rencontrés ;
   * suppression des doublons exacts ;
   * conversion en TND.
3. **Contrôles qualité.** Chaque incohérence est **signalée** par une colonne `dq_*`, sans que les valeurs soient
   modifiées : montant recouvré supérieur au montant facturé, solde qui ne tombe pas juste, date hors période, erreur
   de conversion de devise, erreur de TVA.
4. **Valeurs manquantes.** Un montant n'est déduit que s'il est arithmétiquement déterminé
   (`recouvré = facturé - restant`). Les notebooks d'origine remplaçaient les montants manquants par la médiane, ce
   qui revenait à inventer de l'encaissement.
5. **Entrepôt** : écriture des dimensions et de la table de faits en CSV et en SQLite.
6. **KPIs et tableau de bord** générés automatiquement.

Sur les données réelles, les contrôles ont mis en évidence 5 factures « sur-payées », 2 soldes incohérents,
1 date hors période, 1 erreur de conversion et 2 erreurs de TVA ([docs/bi.md](docs/bi.md#2-qualité-des-données---constats-sur-les-données-réelles)).

## 6. Business Intelligence

**Modèle en étoile au grain facture.** Une table de faits `fact_invoice` est reliée à six dimensions : date,
client, pays, département, banque et segment. L'ancienne table de faits du stage associait la facture LOCAL n° *i* à
la facture EXPORT n° *i*, deux factures sans aucun rapport ; elle a été remplacée.

**KPIs à définition unique**, identiques en Python, en SQL et en DAX :

* CA total (TND) ;
* montant recouvré ;
* reste à recouvrer ;
* taux de recouvrement, calculé comme le **ratio des sommes** et non comme la moyenne des taux ;
* nombre de ventes ;
* panier moyen ;
* croissance annuelle.

Les tests vérifient que les résultats SQL et pandas sont identiques.

**Tableaux de bord.**
* Le rapport **Power BI** du stage est intégré à la page `/dashboard` de l'application web.
* Un tableau de bord **reproductible** est régénéré à chaque exécution du pipeline. Ci-dessous, sa version calculée
  sur les données synthétiques : les chiffres sont illustratifs.

![Tableau de bord KPI (données synthétiques)](reports/figures/kpi_dashboard_synthetic.png)

## 7. Machine Learning

**Tâche.** Classer une facture client comme *performante* lorsque `CA TND ≥ Q3` **et** `Recouvrement € ≥ Q3`. Le
modèle prend en entrée ces deux mêmes montants.

**Problèmes relevés à l'audit du pipeline d'origine** (détail dans [docs/ml.md](docs/ml.md)) :

* la cible est une règle déterministe appliquée aux entrées : un modèle ne peut que la réapprendre ;
* les quantiles étaient calculés avant le découpage train/test, ce qui crée une fuite de données ;
* l'évaluation reposait sur un unique test de 12 lignes et sur la seule accuracy, alors que les classes sont
  déséquilibrées ;
* le modèle déployé **contredit sa propre règle**. Il prédit « non performant » pour (120 000 TND ; 95 000 €) et
  « performant » pour (50 000 ; 50 000). Sur une grille de 3 600 points, il est en désaccord avec la règle dans 50 %
  des cas et présente 45 violations de monotonie.

**Refonte** :

* seuils calculés **dans chaque pli d'entraînement** ;
* `RepeatedStratifiedKFold` (5 plis × 10 répétitions) ;
* métriques F1, ROC-AUC, balanced accuracy, précision et rappel ;
* comparaison avec deux références : la classe majoritaire et la règle elle-même ;
* contrôle de monotonie ;
* sélection du modèle le plus simple à performance égale ;
* versions des dépendances figées ;
* bundle de modèle versionné, qui contient les seuils, les métriques et la version de scikit-learn.

**Étude complémentaire, sans fuite de données.** Elle cherche à prédire, dès la facturation, le risque qu'une
facture reste partiellement impayée, à partir du client, du département, du pays, du mois et du montant. Elle est
évaluée en validation croisée et sur un **découpage temporel** (entraînement sur 2022, test sur 2023).

## 8. Résultats

Résultats mesurés sur les **données réelles**, exécutés en local. Seules les métriques agrégées sont publiées dans
`reports/`.

| Modèle (58 factures EXPORT, 10 positives) | F1 (moy. ± é.-t.) | ROC-AUC | Désaccord avec la règle |
|---|---|---|---|
| Règle métier (borne haute) | 1,000 ± 0,000 | 1,000 | - |
| HistGradientBoosting monotone | 0,949 ± 0,041 | 0,995 | 1,0 % |
| **Arbre de décision, profondeur 2 (retenu)** | **0,944 ± 0,052** | 0,958 | **0,0 %** |
| Gradient boosting (configuration du stage) | 0,885 ± 0,071 | 0,950 | 24,7 % |
| Régression logistique | 0,655 ± 0,058 | 0,994 | 35,4 % |
| SVM sigmoïde (configuration du stage) | 0,000 | 0,946 | 41,0 % |
| Classe majoritaire | 0,000 | 0,500 | - |

* **Résultat d'origine reproduit** : avec le protocole initial, l'accuracy du gradient boosting est de 0,917,
  identique au notebook du stage.
* **Ce que montrent ces résultats.** La règle métier suffit : le modèle sert à démontrer une méthode d'évaluation et
  de mise en production rigoureuse, pas à révéler une information nouvelle. L'API renvoie donc à la fois la
  prédiction du modèle et celle de la règle.
* **Risque de non-recouvrement** (115 factures) : ROC-AUC de 0,49 pour la régression logistique et de 0,43 pour le
  gradient boosting, soit **aucun signal exploitable** dans ces données. C'est un résultat négatif, publié tel quel.

Métriques complètes : [`reports/metrics_real.json`](reports/metrics_real.json),
[`reports/metrics_synthetic.json`](reports/metrics_synthetic.json),
[`reports/legacy_model_audit_real.json`](reports/legacy_model_audit_real.json).

## 9. Application web et déploiement

| Connexion | Formulaire de prédiction | Résultat |
|---|---|---|
| ![login](docs/images/app_login.png) | ![form](docs/images/app_prediction_form.png) | ![result](docs/images/app_prediction_result.png) |

**Ce que propose l'application** :

* inscription et connexion (mots de passe hachés, CSRF) ; toutes les pages métier exigent une authentification ;
* une page tableau de bord, qui affiche le rapport Power BI (URL configurable par `POWERBI_EMBED_URL`) ;
* une page de prédiction avec validation des montants. Elle appelle l'API via Symfony HttpClient, avec un timeout et
  des messages d'erreur lisibles ;
* des points `/health` côté web (base de données + API) et côté API.

**Corrections apportées à la version d'origine** :

* **Inscription** : elle échouait, faute de setter `username` sur l'entité `User` ;
* **Migrations Doctrine** : elles étaient inversées, si bien qu'une installation neuve était impossible ;
* **Contrôle d'accès** : `/dashboard` exigeait un rôle qu'aucun utilisateur ne pouvait obtenir, et `/prediction`
  était publique ;
* **Configuration** : l'URL de l'API était codée en dur ;
* **Symfony** : passage de la version 6.0, en fin de vie (70 alertes `composer audit`), à la version 6.4 LTS
  (0 alerte).

**Docker Compose** lance trois services, chacun avec un health check :

* `db` (MariaDB 10.11) ;
* `api` (gunicorn, utilisateur non root ; le modèle est entraîné au build) ;
* `web` (Apache + PHP 8.2 ; les migrations sont appliquées au démarrage).

Le service `web` attend que `db` et `api` soient *healthy* avant de démarrer. Détails : [docs/deployment.md](docs/deployment.md).

## 10. Installation et exécution

### Option A : Docker (stack complète)

```bash
git clone https://github.com/Messai-Riheme/client-performance-bi-ml.git
cd client-performance-bi-ml
cp .env.example .env            # remplacer les valeurs change_me
docker compose up --build -d --wait
```

* Application web : http://localhost:8080 (commencer par créer un compte sur `/register`).
* API : http://localhost:5000/health.

### Option B : Python seul (pipeline BI + ML + API)

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/macOS : source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e . --no-deps

clientperf all                     # données synthétiques -> entrepôt -> KPI -> modèle
clientperf serve                   # API sur http://127.0.0.1:5000
```

```bash
curl -X POST http://127.0.0.1:5000/predict -H "Content-Type: application/json" \
     -d '{"ca_tnd": 120000, "recouvrement_eur": 95000}'
```

### Option C : application web sans Docker

Voir [docs/deployment.md](docs/deployment.md#sans-docker-développement) : PHP 8.2, Composer, MariaDB/MySQL.

### Reproduire les résultats sur les vraies données (en local uniquement)

```bash
python -m clientperf.ml.train --raw-dir <dossier_des_extraits> --data-source real \
       --metrics-out reports/metrics_real.json --no-save-model
```

## 11. Tests

```bash
pytest --cov=clientperf            # 53 tests : données, BI/SQL, ML, API, structure, config Docker, secrets
ruff check src tests scripts
cd web && php vendor/bin/phpunit   # 10 tests : client API (mock HTTP), contrôle d'accès, pages publiques
```

La CI GitHub Actions exécute ces deux suites, les lints Symfony et `composer audit`, puis construit et démarre la
stack Docker et vérifie les health checks.

## 12. Données et confidentialité

Les extraits réels appartiennent au client de l'entreprise d'accueil : noms de clients, numéros de facture, banques.
**Ils ne sont pas publiés.**

* `data/sample/` contient des données **entièrement fictives**, produites par `clientperf.data.synthetic`. Elles
  reprennent les mêmes colonnes et les mêmes types de défauts que les vraies, ce qui permet d'exécuter tout le projet.
* `.gitignore` exclut les fichiers Excel, Power BI (`.pbix`) et pickle.
* Seuls des indicateurs agrégés issus des vraies données sont publiés : nombres de lignes signalées et métriques des
  modèles.

## 13. Perspectives

* Recueillir des **dates d'encaissement** pour modéliser les retards de paiement (DSO, délai moyen de recouvrement)
  et rendre l'étude de risque exploitable.
* Remplacer la règle de quartiles par une **segmentation non supervisée** (RFM, k-means) pour définir la
  performance client.
* Charger l'entrepôt dans MariaDB avec un orchestrateur (Airflow ou dbt) et brancher Power BI directement dessus.
* Suivre la dérive du modèle et journaliser les prédictions (monitoring).

---

**Auteure :** Rihem Messai · Licence MIT (code). Les composants d'interface tiers conservent leur licence (voir [LICENSE](LICENSE)).
