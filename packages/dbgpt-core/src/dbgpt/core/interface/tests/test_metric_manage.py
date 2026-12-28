"""Tests for evaluation metric metadata."""

import json

from dbgpt.core.interface.evaluation import (
    ExactMatchMetric,
    FunctionMetric,
    MetricManage,
)


def test_function_metric_class_description():
    assert FunctionMetric.describe() == "Evaluation metric: FunctionMetric"


def test_function_metric_instance_description():
    metric = FunctionMetric(name="custom", func=lambda *_: None)

    assert metric.describe() == "Evaluation metric: FunctionMetric"
    assert metric.name == "custom"


def test_function_metric_description_uses_registered_name():
    class NamedMetric(FunctionMetric):
        @classmethod
        def name(cls) -> str:
            return "custom-score"

    registry = MetricManage()
    registry.register_metric(NamedMetric)

    assert registry.all_metric_infos() == [
        {"name": "custom-score", "describe": "Evaluation metric: custom-score"}
    ]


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
