"""Tests for evaluation metric metadata."""

import json

from dbgpt.core.interface.evaluation import ExactMatchMetric, MetricManage


def test_metric_info_is_json_serializable():
    registry = MetricManage()
    registry.register_metric(ExactMatchMetric)

    info = json.loads(json.dumps(registry.all_metric_infos()))

    assert info[0]["name"] == "ExactMatchMetric"
    assert info[0]["describe"].endswith("ExactMatchMetric")


def test_metric_info_preserves_text_description():
    class CustomMetric(ExactMatchMetric):
        describe = "Custom description"

    registry = MetricManage()
    registry.register_metric(CustomMetric)

    assert registry.all_metric_infos() == [
        {"name": "CustomMetric", "describe": "Custom description"}
    ]
