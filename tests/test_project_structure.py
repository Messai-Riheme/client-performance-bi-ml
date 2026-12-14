"""Structure, imports, dependency and deployment-configuration checks."""

import importlib
import pkgutil
import re

import pytest
import tomllib
import yaml

import clientperf
from clientperf import config

ROOT = config.PROJECT_ROOT


def test_all_modules_import():
    for mod in pkgutil.walk_packages(clientperf.__path__, "clientperf."):
        importlib.import_module(mod.name)


def test_requirements_match_pyproject():
    req = {re.split(r"[<>=\s]", line)[0].lower() for line in (ROOT / "requirements.txt").read_text().splitlines()
           if line and not line.startswith("#")}  # fmt: skip
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    assert req == {re.split(r"[<>=]", d)[0].lower() for d in deps}


@pytest.mark.parametrize("path", ["README.md", "LICENSE", ".gitignore", ".env.example", "docker-compose.yml",
                                  "deployment/api/Dockerfile", "web/Dockerfile", "sql/schema_mariadb.sql"])  # fmt: skip
def test_expected_files_exist(path):
    assert (ROOT / path).exists()


def test_compose_services_have_healthchecks():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    services = compose["services"]
    assert {"db", "api", "web"} <= set(services)
    for name in ("db", "api", "web"):
        assert "healthcheck" in services[name], name
    assert services["web"]["depends_on"]["api"]["condition"] == "service_healthy"
    assert services["web"]["depends_on"]["db"]["condition"] == "service_healthy"


def test_api_dockerfile_is_hardened():
    text = (ROOT / "deployment/api/Dockerfile").read_text()
    assert "HEALTHCHECK" in text and "USER " in text and "gunicorn" in text


SECRET_PATTERNS = [
    re.compile(r"APP_SECRET=[0-9a-f]{32}"),
    # a DSN with an inline password other than the documented dev placeholder "app"
    re.compile(r"mysql://\w+:(?!app@|\$\{)[^@\s]{3,}@"),
    re.compile(r"(?i)(api[_-]?key|token|password)\s*[:=]\s*['\"][^'\"\s]{8,}['\"]"),
]


def test_no_secrets_in_text_files():
    skip = {".venv", ".git", "vendor", "var", "node_modules", "__pycache__", "assets"}
    for path in ROOT.rglob("*"):
        if path.is_dir() or skip & set(path.parts) or path.suffix in {".png", ".jpg", ".joblib", ".sqlite", ".svg"}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, PermissionError):
            continue
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(text), f"possible secret in {path.relative_to(ROOT)}"
