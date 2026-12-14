import pytest

from clientperf.api.app import ValidationError, create_app, parse_payload


@pytest.fixture()
def client(bundle_path):
    return create_app(bundle_path).test_client()


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.get_json()["model_loaded"] is True


def test_health_degraded_without_model(tmp_path):
    r = create_app(tmp_path / "missing.joblib").test_client().get("/health")
    assert r.status_code == 503 and r.get_json()["status"] == "degraded"


def test_predict_with_legacy_field_names(client):
    r = client.post("/predict", json={"CA_TND": 500000, "Recouvrement_€": 200000})
    body = r.get_json()
    assert r.status_code == 200
    assert body["prediction"] in (0, 1) and body["label"] in ("performant", "non performant")
    assert set(body["thresholds"]) == {"CA_TND", "Recouvrement_€"}


def test_predict_with_snake_case_and_strings(client):
    r = client.post("/predict", json={"ca_tnd": "1 000,5", "recouvrement_eur": "10"})
    assert r.status_code == 200 and r.get_json()["prediction"] == 0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"CA_TND": 1},
        {"CA_TND": "abc", "Recouvrement_€": 1},
        {"CA_TND": -5, "Recouvrement_€": 1},
        {"CA_TND": True, "Recouvrement_€": 1},
        {"CA_TND": float("inf"), "Recouvrement_€": 1},
    ],
)
def test_predict_rejects_invalid_input(client, payload):
    r = client.post("/predict", json=payload)
    assert r.status_code == 400 and "error" in r.get_json()


def test_predict_rejects_non_json(client):
    assert client.post("/predict", data="x", content_type="text/plain").status_code == 400


def test_predict_get_not_allowed(client):
    assert client.get("/predict").status_code == 405


def test_model_info(client):
    info = client.get("/model/info").get_json()
    assert info["model_name"] == "decision_tree_depth2" and info["data_source"] == "synthetic"


def test_parse_payload_type_error():
    with pytest.raises(ValidationError):
        parse_payload([1, 2])
