"""Prediction API consumed by the Symfony web application.

Endpoints
---------
``GET  /health``      liveness/readiness probe (used by Docker health checks)
``GET  /model/info``  model name, training data source, thresholds, CV metrics
``POST /predict``     JSON body ``{"CA_TND": 85000, "Recouvrement_€": 20000}``
                      (snake_case ``ca_tnd`` / ``recouvrement_eur`` also accepted)

Changes compared with the internship version (``test.py``):

* application factory + model path from ``MODEL_PATH`` (no relative path that
  only worked when started from ``src/Controller``);
* input validation with explicit ``400`` errors instead of a ``500`` on a
  missing or non-numeric field;
* ``/predict`` accepts ``POST`` only (``GET`` crashed on ``request.get_json()``);
* debug mode off, structured logging, health check and model metadata.
"""

from __future__ import annotations

import logging
import math
import os
from pathlib import Path

from flask import Flask, jsonify, request

from clientperf import __version__, config
from clientperf.ml.persistence import load_bundle, predict_one

logger = logging.getLogger("clientperf.api")

#: Upper bound accepted for an amount (guards against typos such as an extra 0s).
MAX_AMOUNT = 1e9


class ValidationError(ValueError):
    pass


def parse_payload(payload: object) -> dict[str, float]:
    """Extract and validate the two features from a JSON payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Le corps de la requête doit être un objet JSON.")
    values: dict[str, float] = {}
    for feature, aliases in config.API_FIELD_ALIASES.items():
        raw = next((payload[a] for a in aliases if a in payload), None)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            raise ValidationError(f"Champ manquant : {aliases[1]}.")
        if isinstance(raw, bool):
            raise ValidationError(f"Valeur non numérique pour {aliases[1]}.")
        try:
            value = float(str(raw).replace(" ", "").replace(",", ".")) if isinstance(raw, str) else float(raw)
        except (TypeError, ValueError):
            raise ValidationError(f"Valeur non numérique pour {aliases[1]} : {raw!r}.") from None
        if not math.isfinite(value) or value < 0 or value > MAX_AMOUNT:
            raise ValidationError(f"{aliases[1]} doit être un montant positif inférieur à {MAX_AMOUNT:.0e}.")
        values[feature] = value
    return values


def create_app(model_path: str | Path | None = None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    path = Path(model_path or os.getenv("MODEL_PATH", config.MODEL_PATH))
    try:
        app.config["MODEL_BUNDLE"] = load_bundle(path)
        logger.info("model %s loaded from %s", app.config["MODEL_BUNDLE"]["model_name"], path)
    except (FileNotFoundError, ValueError) as exc:
        app.config["MODEL_BUNDLE"] = None
        logger.error("model not loaded from %s: %s", path, exc)

    def bundle() -> dict | None:
        return app.config["MODEL_BUNDLE"]

    @app.get("/health")
    def health():
        ok = bundle() is not None
        return jsonify(status="ok" if ok else "degraded", model_loaded=ok, version=__version__), (200 if ok else 503)

    @app.get("/model/info")
    def model_info():
        b = bundle()
        if b is None:
            return jsonify(error="Modèle non chargé."), 503
        keys = ("model_name", "features", "rule", "metrics", "data_source", "sklearn_version", "created_at")
        return jsonify({k: b[k] for k in keys})

    @app.post("/predict")
    def predict():
        b = bundle()
        if b is None:
            return jsonify(error="Modèle non chargé."), 503
        try:
            values = parse_payload(request.get_json(silent=True))
        except ValidationError as exc:
            return jsonify(error=str(exc)), 400
        result = predict_one(b, values["ca_tnd"], values["recouvrement_eur"])
        logger.info("prediction=%s inputs=%s", result["prediction"], values)
        return jsonify(result)

    @app.errorhandler(404)
    def not_found(_):
        return jsonify(error="Ressource introuvable."), 404

    @app.errorhandler(405)
    def method_not_allowed(_):
        return jsonify(error="Méthode non autorisée."), 405

    return app


def main() -> None:  # development server only; Docker uses gunicorn
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    create_app().run(host=os.getenv("API_HOST", "127.0.0.1"), port=int(os.getenv("API_PORT", "5000")), debug=False)


if __name__ == "__main__":
    main()
