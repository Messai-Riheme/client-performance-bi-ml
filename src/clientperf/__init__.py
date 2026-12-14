"""clientperf - BI and machine-learning toolkit for client financial performance.

The package covers the full chain of the internship project:

* ``clientperf.data``  - loading, cleaning and validating invoice extracts,
  plus a synthetic data generator (the real data is confidential);
* ``clientperf.bi``    - star-schema (data warehouse) build, KPIs and the
  static KPI dashboard;
* ``clientperf.ml``    - client-performance classifier (target definition,
  leakage-free cross-validation, model persistence) and an exploratory
  recovery-risk model;
* ``clientperf.api``   - Flask prediction micro-service used by the Symfony
  web application.
"""

__version__ = "1.0.0"
