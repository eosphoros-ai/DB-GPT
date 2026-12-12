"""Regression tests: benchmark-result reads are scoped to the owning user.

Issue #3396: ``GET /benchmark/result/{evaluate_code}`` used the conditional
``check_api_key`` guard, which allows all callers through when the deployment
configures no API keys, and the read path never checked ownership. An
anonymous caller could read another user's evaluation record by code.

This replaces closed PR #3433 per maintainer chenliang15405's spec: anonymous
reads stay blocked, the caller identity is derived on the server from the
``user-id`` header the stock web client sends on every request, and the
result query is scoped to that owner. The three cases from the spec:

* the owner can view the result in the web UI (the default deployment
  configures no API keys; the web client sends the header),
* another authenticated user gets 404,
* an anonymous caller gets 401.

Owner identity is recorded at task creation time (``user_id``/``user_name``
on the benchmark record) and read back on the result path; records created
before owner tracking belong to the shared default owner ``"001"``. These
tests drive the real router with a test client.
"""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ..api import endpoints
from ..api.endpoints import get_benchmark_service, get_service
from ..service.benchmark.benchmark_service import BenchmarkService
from ..service.benchmark.models import BenchmarkExecuteConfig

EVALUATE_CODE = "POC_EVAL_2026"
LEGACY_CODE = "LEGACY_EVAL_2026"
API_KEY = "test-api-key"


class _FakeSummary:
    """Minimal stand-in for BenchmarkSummaryEntity."""

    def __init__(self):
        self.round_id = 1
        self.output_path = "/tmp/out.xlsx"
        self.llm_code = "qwen-plus"
        self.right = 8
        self.wrong = 2
        self.failed = 0
        self.exception = 0


class _FakeBenchmarkResultDao:
    """BenchmarkResultDao stand-in returning one summary for known codes."""

    def list_summaries_by_task(self, evaluate_code, limit=10000, offset=0):
        if evaluate_code in (EVALUATE_CODE, LEGACY_CODE):
            return [_FakeSummary()]
        return []


class _FakeBenchmarkService:
    """BenchmarkService stand-in.

    The POC record belongs to alice; the legacy record predates owner
    tracking and carries no owner.
    """

    def get_benchmark_by_evaluate_code(self, evaluate_code):
        if evaluate_code == EVALUATE_CODE:
            return SimpleNamespace(scene_value="simple", user_name="alice")
        if evaluate_code == LEGACY_CODE:
            return SimpleNamespace(scene_value="simple", user_name=None)
        return None


def _make_service(api_keys):
    """Fake evaluate Service carrying only the configured API keys."""
    return SimpleNamespace(config=SimpleNamespace(api_keys=api_keys))


@pytest.fixture
def make_client(monkeypatch):
    monkeypatch.setattr(endpoints, "BenchmarkResultDao", _FakeBenchmarkResultDao)

    def _make_client(api_keys):
        app = FastAPI()
        app.include_router(endpoints.router)
        app.dependency_overrides[get_service] = lambda: _make_service(api_keys)
        app.dependency_overrides[get_benchmark_service] = _FakeBenchmarkService
        return TestClient(app)

    return _make_client


def test_owner_can_read_record_in_web_ui(make_client):
    # The default deployment configures no API keys; the stock web client
    # sends the user-id header on every request, so the owner reads 200.
    client = make_client(None)
    res = client.get(
        f"/benchmark/result/{EVALUATE_CODE}",
        headers={"user-id": "alice"},
    )
    assert res.status_code == 200
    assert res.json()["data"]["evaluate_code"] == EVALUATE_CODE
    assert res.json()["data"]["summaries"]


def test_owner_can_read_record_with_valid_key(make_client):
    client = make_client(API_KEY)
    res = client.get(
        f"/benchmark/result/{EVALUATE_CODE}",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "user-id": "alice",
        },
    )
    assert res.status_code == 200
    assert res.json()["data"]["evaluate_code"] == EVALUATE_CODE


def test_other_authenticated_user_gets_404(make_client):
    client = make_client(API_KEY)
    res = client.get(
        f"/benchmark/result/{EVALUATE_CODE}",
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "user-id": "bob",
        },
    )
    assert res.status_code == 404


def test_anonymous_caller_gets_401(make_client):
    client = make_client(API_KEY)
    res = client.get(f"/benchmark/result/{EVALUATE_CODE}")
    assert res.status_code == 401


def test_wrong_api_key_cannot_read_record(make_client):
    client = make_client(API_KEY)
    res = client.get(
        f"/benchmark/result/{EVALUATE_CODE}",
        headers={
            "Authorization": "Bearer wrong-key",
            "user-id": "alice",
        },
    )
    assert res.status_code == 401


def test_valid_key_without_owner_header_gets_401(make_client):
    # With keys configured, the caller identity must be derivable; a
    # shared service key alone does not identify the owner.
    client = make_client(API_KEY)
    res = client.get(
        f"/benchmark/result/{EVALUATE_CODE}",
        headers={"Authorization": f"Bearer {API_KEY}"},
    )
    assert res.status_code == 401


def test_no_keys_no_header_cannot_read_other_users_record(make_client):
    # Without keys and without a header, the caller is the shared owner
    # "001", which does not own alice's record, so the read fails closed.
    client = make_client(None)
    res = client.get(f"/benchmark/result/{EVALUATE_CODE}")
    assert res.status_code == 404


def test_shared_owner_can_read_legacy_record(make_client):
    # Records created before owner tracking belong to the shared owner.
    client = make_client(None)
    res = client.get(f"/benchmark/result/{LEGACY_CODE}")
    assert res.status_code == 200
    assert res.json()["data"]["evaluate_code"] == LEGACY_CODE


def test_unknown_code_still_returns_empty_200_for_owner(make_client):
    client = make_client(None)
    res = client.get(
        "/benchmark/result/UNKNOWN_CODE",
        headers={"user-id": "alice"},
    )
    assert res.status_code == 200
    assert res.json()["data"]["summaries"] == []


def test_conditional_guard_still_allows_all_on_other_routes(make_client):
    # The shared check_api_key guard is unchanged: routes that keep it
    # still allow all callers through when no keys are configured.
    client = make_client(None)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_create_benchmark_task_records_owner(monkeypatch):
    # The owner resolved at submission time is stored on the record so
    # the result read can be scoped to it.
    captured = {}
    service = object.__new__(BenchmarkService)
    monkeypatch.setattr(
        service, "create", lambda req: captured.setdefault("request", req)
    )
    assert service.create_benchmark_task(
        BenchmarkExecuteConfig(),
        EVALUATE_CODE,
        "dataset",
        "simple",
        "/tmp/in.xlsx",
        "/tmp/out.xlsx",
        user_name="alice",
    )
    request = captured["request"]
    assert request.user_id == "alice"
    assert request.user_name == "alice"
    assert request.evaluate_code == EVALUATE_CODE
