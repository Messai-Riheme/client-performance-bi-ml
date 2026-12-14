# Machine Learning - audit et refonte

## 1. Problème

Le stage voulait « anticiper la performance des clients ». La variable cible a été construite ainsi :

> **performant** = `CA TND ≥ Q3(CA TND)` **et** `Recouvrement € ≥ Q3(Recouvrement €)`

Les entrées du modèle sont exactement ces deux variables (factures EXPORT, 58 lignes, 9 ou 10 positives selon la
version du fichier).

## 2. Constats de l'audit (pipeline initial)

| # | Constat | Conséquence |
|---|---|---|
| 1 | La cible est une **règle déterministe** sur les deux entrées | un modèle peut au mieux retrouver la règle ; il n'apprend rien de neuf |
| 2 | Les quantiles sont calculés sur **toutes** les données, avant le découpage train/test | fuite d'information du test vers les étiquettes |
| 3 | Un seul découpage 80/20 : 12 lignes de test, 3 positives | une ligne de plus ou de moins fait varier l'accuracy de 8 points |
| 4 | Seule l'**accuracy** est rapportée, sur des classes déséquilibrées (17 % de positifs) | prédire toujours « non performant » donne déjà 83 % |
| 5 | SVM sur des montants non standardisés (`kernel='sigmoid'`) | le modèle ne prédit jamais la classe positive |
| 6 | Un `GradientBoostingRegressor` évalué au R² sur une cible binaire | métrique inadaptée |
| 7 | Modèle sérialisé avec scikit-learn **1.4.2**, servi avec scikit-learn **1.3.2** (environnement Flask) ; aucune version figée | chargement non garanti, non reproductible |
| 8 | Le modèle déployé **contredit la règle** qui définit sa propre cible (voir §3) | prédictions fausses en production |

## 3. Audit du modèle déployé (`prediction.pkl`, données réelles)

`scripts/audit_legacy_model.py` (résultat : `reports/legacy_model_audit_real.json`) :

| Entrée (CA TND, Recouvrement €) | Règle | Modèle déployé |
|---|---|---|
| 120 000 ; 95 000 | performant | **non performant** |
| 80 000 ; 17 000 | performant | **non performant** |
| 200 000 ; 20 000 | performant | **non performant** |
| 50 000 ; 50 000 | non performant | **performant** |

* accord avec la règle sur les 58 lignes d'entraînement : 96,6 % ;
* sur une grille de 3 600 points couvrant 0-150 % des valeurs observées : **50 % de désaccord** avec la règle et
  **45 violations de monotonie** (augmenter le CA fait passer de « performant » à « non performant »).

Le gradient boosting interpole correctement entre les points vus, mais son comportement est arbitraire en dehors,
c'est-à-dire précisément sur les gros clients.

## 4. Nouveau protocole

* Seuils de la règle **appris sur le pli d'entraînement uniquement** (`PerformanceRule.fit`).
* `RepeatedStratifiedKFold` 5 plis × 10 répétitions ; métriques calculées sur les prédictions hors-pli regroupées
  de chaque répétition, puis moyenne ± écart-type.
* Métriques : F1, précision, rappel, balanced accuracy, ROC-AUC (accuracy conservée pour comparaison).
* Références : classe majoritaire et **règle métier** (borne haute).
* Candidats : régression logistique, arbre de profondeur 2, gradient boosting (configuration d'origine),
  SVM sigmoïde (configuration d'origine), **HistGradientBoosting à contraintes monotones**.
* Sélection : meilleur F1 moyen ; à moins de 0,01 d'écart, le modèle le plus simple.
* Contrôle sur grille : violations de monotonie et taux de désaccord avec la règle.

## 5. Résultats

### Données réelles (58 factures EXPORT, 10 positives) - `reports/metrics_real.json`

| Modèle | F1 | ROC-AUC | Balanced acc. | Précision | Rappel | Désaccord règle (grille) |
|---|---|---|---|---|---|---|
| Règle métier (référence) | 1,000 ± 0,000 | 1,000 | 1,000 | 1,000 | 1,000 | - |
| HistGB monotone | 0,949 ± 0,041 | 0,995 | 0,985 | 0,916 | 0,989 | 1,0 % |
| **Arbre profondeur 2 (retenu)** | 0,944 ± 0,052 | 0,958 | 0,958 | 0,969 | 0,923 | **0,0 %** |
| Gradient boosting (config. stage) | 0,885 ± 0,071 | 0,950 | 0,930 | 0,894 | 0,880 | 24,7 % |
| Régression logistique | 0,655 ± 0,058 | 0,994 | 0,901 | 0,490 | 1,000 | 35,4 % |
| SVM sigmoïde (config. stage) | 0,000 ± 0,000 | 0,946 | 0,500 | 0,000 | 0,000 | 41,0 % |
| Classe majoritaire | 0,000 | 0,500 | 0,500 | 0,000 | 0,000 | - |

Reproduction du protocole d'origine (seuils sur tout le jeu, split 80/20, `random_state=42`) : accuracy du
gradient boosting = **0,917**, identique au notebook. Le SVM donne 0,75 au lieu de 1,00 : le notebook utilisait
une autre version du fichier (`EXPORT_2022_2023 1.xlsx`, 9 positives). XGBoost n'a pas été repris (même cible,
aucun apport attendu).

### Données synthétiques (120 factures EXPORT, 25 positives) - `reports/metrics_synthetic.json`

Mêmes conclusions : HistGB monotone 0,990 ± 0,010, arbre 0,987 ± 0,013, logistique 0,903 ± 0,013, SVM sigmoïde 0.
Le modèle de l'image Docker est l'arbre de profondeur 2 entraîné sur ces données.

### Interprétation

* Le meilleur « modèle » est la règle elle-même : un classifieur ne fait que l'approcher. Le livrable ML a de la
  valeur comme **démonstration de méthode** (évaluation sans fuite, choix de métriques, contrôle de monotonie,
  service en production), pas comme source d'information nouvelle.
* L'API renvoie la prédiction du modèle **et** celle de la règle ; l'interface signale les cas limites où elles
  diffèrent (seuil appris entre deux observations d'entraînement).

## 6. Étude complémentaire : risque de non-recouvrement

Question décisionnelle plus utile : *au moment de la facturation*, la facture risque-t-elle de rester
partiellement impayée (> 1 % restant) ? Variables : segment, client, département, pays, mois, log(montant).
Les montants recouvré et restant ne sont **pas** utilisés (ils contiennent la réponse).

| Données réelles (115 factures, 53 % à risque) | ROC-AUC (CV) | F1 (CV) | ROC-AUC (train 2022 → test 2023) |
|---|---|---|---|
| Classe majoritaire | 0,500 | 0,693 | 0,500 |
| Régression logistique | 0,488 ± 0,085 | 0,515 | 0,461 |
| HistGradientBoosting | 0,432 ± 0,100 | 0,462 | 0,381 |

**Conclusion honnête : aucun signal exploitable** dans les données réelles disponibles (ROC-AUC ≤ 0,5).
Il faudrait l'historique de paiement (dates d'encaissement, retards) et davantage de factures.
Sur les données synthétiques, un signal faible apparaît (ROC-AUC 0,68 en CV), uniquement parce que le
générateur attribue un comportement de paiement à chaque client.
