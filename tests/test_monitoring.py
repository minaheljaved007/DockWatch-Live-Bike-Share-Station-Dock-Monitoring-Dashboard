"""Static Phase 5 monitoring configuration checks (no running containers required)."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROMETHEUS_DIR = ROOT / "monitoring" / "prometheus"
GRAFANA_DIR = ROOT / "monitoring" / "grafana"


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_prometheus_scrapes_workers_rabbitmq_and_pushgateway() -> None:
    config = _load_yaml(PROMETHEUS_DIR / "prometheus.yml")
    assert config["rule_files"] == ["/etc/prometheus/alerts.yml"]

    jobs = {job["job_name"]: job for job in config["scrape_configs"]}
    worker_dns = jobs["worker"]["dns_sd_configs"][0]
    assert worker_dns["names"] == ["worker"]
    assert worker_dns["type"] == "A"
    assert worker_dns["port"] == 8000
    assert jobs["rabbitmq"]["static_configs"][0]["targets"] == ["rabbitmq:15692"]
    assert jobs["pushgateway"]["honor_labels"] is True
    assert jobs["pushgateway"]["static_configs"][0]["targets"] == ["pushgateway:9091"]


def test_alert_rules_cover_required_conditions_and_absent_series() -> None:
    config = _load_yaml(PROMETHEUS_DIR / "alerts.yml")
    rules = {rule["alert"]: rule for rule in config["groups"][0]["rules"]}

    assert "count(up{job=\"worker\"} == 1) or vector(0)" in rules["DockWatchWorkersDown"]["expr"]
    assert "< 2" in rules["DockWatchWorkersDown"]["expr"]
    assert 'rabbitmq_queue_messages_ready{queue="ingest.files"}' in rules["DockWatchIngestQueueBacklog"]["expr"]
    assert "dockwatch_worker_dead_letters_total" in rules["DockWatchFailedBatches"]["expr"]
    stale_expr = rules["DockWatchIngestStale"]["expr"]
    assert "time() - dockwatch_ingestor_last_success_timestamp_seconds > 900" in stale_expr
    assert "absent(dockwatch_ingestor_last_success_timestamp_seconds)" in stale_expr


def test_grafana_datasource_has_fixed_uid() -> None:
    config = _load_yaml(GRAFANA_DIR / "provisioning" / "datasources" / "prometheus.yml")
    datasource = config["datasources"][0]
    assert datasource["uid"] == "prometheus"
    assert datasource["type"] == "prometheus"
    assert datasource["url"] == "http://prometheus:9090"
    assert datasource["isDefault"] is True


def test_grafana_dashboard_uses_fixed_uid_for_every_panel_and_target() -> None:
    dashboard = json.loads((GRAFANA_DIR / "dashboards" / "system_health.json").read_text(encoding="utf-8"))
    assert dashboard["uid"] == "dockwatch-system-health"
    assert dashboard["style"] == "dark"

    required_titles = [
        "workers up",
        "queue size",
        "batches per minute",
        "failed batches",
        "last successful ingestion",
        "alert states",
    ]
    titles = " ".join(panel["title"].lower() for panel in dashboard["panels"])
    for title in required_titles:
        assert title in titles

    datasource = {"type": "prometheus", "uid": "prometheus"}
    for panel in dashboard["panels"]:
        assert panel["datasource"] == datasource
        for target in panel["targets"]:
            assert target["datasource"] == datasource


def test_compose_monitoring_services_are_pinned_loopback_and_read_only() -> None:
    compose = _load_yaml(ROOT / "docker-compose.yml")
    services = compose["services"]

    expected_images = {
        "pushgateway": "prom/pushgateway:v1.11.5",
        "prometheus": "prom/prometheus:v3.13.7",
        "grafana": "grafana/grafana:13.3.3",
    }
    expected_ports = {
        "pushgateway": "127.0.0.1:9091:9091",
        "prometheus": "127.0.0.1:9090:9090",
        "grafana": "127.0.0.1:3000:3000",
    }

    for name, image in expected_images.items():
        service = services[name]
        assert service["image"] == image
        assert service["image"].endswith(":latest") is False
        assert service["restart"] == "unless-stopped"
        assert expected_ports[name] in service["ports"]
        assert service["logging"]["driver"] == "json-file"
        assert service["logging"]["options"]["max-size"] == "10m"
        assert service["logging"]["options"]["max-file"] == "3"

    for volume in services["prometheus"]["volumes"]:
        if volume.startswith("./monitoring/"):
            assert volume.endswith(":ro")
    for volume in services["grafana"]["volumes"]:
        if volume.startswith("./monitoring/"):
            assert volume.endswith(":ro")

    assert "prometheus_data" in compose["volumes"]
    assert "grafana_data" in compose["volumes"]
    assert any("retention.time=7d" in item for item in services["prometheus"]["command"])
    assert "pushgateway" in services["ingestor"]["depends_on"]
    assert "prometheus" in services["grafana"]["depends_on"]

    grafana_env = services["grafana"]["environment"]
    assert "${GRAFANA_ADMIN_USER" in grafana_env["GF_SECURITY_ADMIN_USER"]
    assert "${GRAFANA_ADMIN_PASSWORD" in grafana_env["GF_SECURITY_ADMIN_PASSWORD"]
    assert grafana_env["GF_USERS_DEFAULT_THEME"] == "dark"
