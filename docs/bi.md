# Business Intelligence

## 1. Données sources

Deux extraits consolidés 2022-2023 (58 factures chacun dans les données réelles) :

| Segment | Devise | Colonnes clés |
|---|---|---|
| EXPORT (clients étrangers : France, Belgique) | EUR, converti en TND avec le taux du fichier | `CA €`, `tx conv`, `CA TND`, `Recouvrement €`, `Restant €`, `Banque` |
| LOCAL (clients tunisiens) | TND | `HT`, `tva 19%`, `TTC`, `RECOUVREMENT`, `RESTANT`, `Banque` |

## 2. Qualité des données - constats sur les données réelles

Contrôles exécutés par `clientperf.data` (comptes agrégés, `reports/data_quality_real.json`) :

| Contrôle | Lignes concernées | Traitement |
|---|---|---|
| Dates en formats mélangés (objets date, `AAAA-MM-JJ`, `JJ/MM/AAAA`) | 29 lignes EXPORT | parsing explicite par format |
| Date hors période 2022-2023 (2020) | 1 | conservée, signalée `dq_date_out_of_period`, exclue des KPI annuels |
| Département avec retour à la ligne (`ELECTRICITE\n`) | plusieurs | normalisation du texte |
| Montant recouvré > montant facturé | 5 | conservé, signalé `dq_overpaid` |
| Facturé ≠ recouvré + restant | 2 | conservé, signalé `dq_balance_mismatch` |
| `CA TND` ≠ `CA €` × taux | 1 | CA TND recalculé, écart signalé `dq_fx_mismatch` |
| `TTC` ≠ `HT` + TVA | 2 | signalé `dq_vat_mismatch` |
| Valeurs manquantes | 0 dans les extraits consolidés | voir ci-dessous |

**Changement de méthode.** Les notebooks d'origine remplaçaient les montants recouvrés manquants par la
**médiane** : on créait ainsi de l'encaissement fictif. Le pipeline ne remplit plus un montant que lorsqu'il
est déterminé (`recouvré = facturé - restant`) et laisse sinon la valeur manquante, signalée.

## 3. Modèle de données (Kimball)

L'ancienne table de faits `fact_exp_loc` associait la facture LOCAL n° *i* à la facture EXPORT n° *i* :
ces deux factures n'ont aucun lien, la table n'avait donc pas de sens métier. Le nouveau modèle est une
**étoile au grain facture** :

```mermaid
erDiagram
    fact_invoice }o--|| dim_date : date_key
    fact_invoice }o--|| dim_client : client_key
    fact_invoice }o--|| dim_country : country_key
    fact_invoice }o--|| dim_department : department_key
    fact_invoice }o--|| dim_bank : bank_key
    fact_invoice }o--|| dim_segment : segment_key
    fact_invoice {
        int invoice_key PK
        int invoice_id
        char currency
        decimal fx_rate_tnd
        decimal invoice_amount
        decimal recovered_amount
        decimal outstanding_amount
        decimal invoice_amount_tnd
        decimal recovered_amount_tnd
        decimal outstanding_amount_tnd
        bool dq_flags
    }
```

DDL : [`sql/schema_mariadb.sql`](../sql/schema_mariadb.sql). Les montants sont stockés en devise d'origine
**et** en TND pour pouvoir additionner LOCAL et EXPORT.

## 4. KPIs - définitions uniques

| KPI | Définition | Python | SQL |
|---|---|---|---|
| CA total (TND) | `SUM(invoice_amount_tnd)` | `headline_kpis` | `headline_kpis` |
| Montant recouvré | `SUM(recovered_amount_tnd)` | idem | idem |
| Reste à recouvrer | `SUM(outstanding_amount_tnd)` | idem | idem |
| Taux de recouvrement | `SUM(recouvré) / SUM(facturé)` (ratio des sommes) | idem | idem |
| Nombre de ventes | nombre de factures | idem | idem |
| Croissance annuelle | `CA(N)/CA(N-1) - 1` | `yearly_growth` | `revenue_by_year_and_segment` |

Les tests vérifient que les résultats SQL et pandas sont identiques (`tests/test_bi.py`).

Mesures DAX équivalentes pour Power BI :

```DAX
CA total TND        = SUM ( fact_invoice[invoice_amount_tnd] )
Recouvré TND        = SUM ( fact_invoice[recovered_amount_tnd] )
Reste à recouvrer   = SUM ( fact_invoice[outstanding_amount_tnd] )
Taux recouvrement   = DIVIDE ( [Recouvré TND], [CA total TND] )
Nombre de ventes    = COUNTROWS ( fact_invoice )
CA N-1              = CALCULATE ( [CA total TND], SAMEPERIODLASTYEAR ( dim_date[date] ) )
Croissance CA       = DIVIDE ( [CA total TND] - [CA N-1], [CA N-1] )
```

> Un taux calculé comme **moyenne des taux par facture** donne autant de poids à une facture de 1 000 TND
> qu'à une facture de 100 000 TND. Le ratio des sommes est la définition à retenir.

## 5. Tableaux de bord

* **Power BI** (rapport réalisé pendant le stage) : intégré dans la page `/dashboard` de l'application web
  via `POWERBI_EMBED_URL` (pages Accueil, Export, Local).
* **Tableau de bord reproductible** (`clientperf pipeline`) : `reports/figures/kpi_dashboard_synthetic.png`,
  régénéré à chaque exécution à partir des mêmes définitions de KPI.

![KPI dashboard](../reports/figures/kpi_dashboard_synthetic.png)
