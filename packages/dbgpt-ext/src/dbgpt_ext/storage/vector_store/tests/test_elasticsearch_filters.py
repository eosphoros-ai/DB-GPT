"""Tests for the Elasticsearch metadata filter translation."""

from unittest.mock import MagicMock

import pytest

from dbgpt.storage.vector_store.filters import (
    FilterCondition,
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)
from dbgpt_ext.storage.full_text.elasticsearch import ElasticDocumentStore
from dbgpt_ext.storage.vector_store.elastic_store import (
    ElasticStore,
    build_metadata_filter,
    read_metadata_mapping,
)

# The mapping dynamic mapping gives the metadata of the tests below
_MAPPING = {
    "t": {"type": "text", "fields": {"keyword": {"type": "keyword"}}},
    "day": {"type": "date"},
    "n": {"type": "long"},
}


def _client_with_mapping(index_name, mapping=_MAPPING):
    client = MagicMock()
    client.indices.get_mapping.return_value = {
        index_name: {"mappings": {"properties": {"metadata": {"properties": mapping}}}}
    }
    return client


def _filters(*filters, condition=FilterCondition.AND):
    return MetadataFilters(condition=condition, filters=list(filters))


def test_no_filters_build_no_clause():
    assert build_metadata_filter(None) is None
    assert build_metadata_filter(_filters()) is None


def test_strings_match_the_keyword_subfield_exactly():
    # metadata.table_name is an analyzed text field: a term query on it never
    # matches "Orders" (indexed as "orders") or "Users Table" (two tokens)
    clause = build_metadata_filter(
        _filters(
            MetadataFilter(key="table_name", value="Orders"),
            MetadataFilter(key="part", operator=FilterOperator.NE, value="field"),
        )
    )
    assert clause == {
        "bool": {
            "must": [
                {"term": {"metadata.table_name.keyword": "Orders"}},
                {"bool": {"must_not": [{"term": {"metadata.part.keyword": "field"}}]}},
            ]
        }
    }


def test_numbers_use_the_field_and_ranges_are_translated():
    clause = build_metadata_filter(
        _filters(
            MetadataFilter(key="separated", value=0),
            MetadataFilter(key="n", operator=FilterOperator.GT, value=1),
            MetadataFilter(key="n", operator=FilterOperator.GTE, value=2),
            MetadataFilter(key="n", operator=FilterOperator.LT, value=5.5),
            MetadataFilter(key="n", operator=FilterOperator.LTE, value=4),
        )
    )
    assert clause == {
        "bool": {
            "must": [
                {"term": {"metadata.separated": 0}},
                {"range": {"metadata.n": {"gt": 1}}},
                {"range": {"metadata.n": {"gte": 2}}},
                {"range": {"metadata.n": {"lt": 5.5}}},
                {"range": {"metadata.n": {"lte": 4}}},
            ]
        }
    }


@pytest.mark.parametrize(
    "values,field",
    [(["Orders", "users"], "metadata.key.keyword"), ([1, 3], "metadata.key")],
)
def test_in_and_nin_match_on_the_field_of_the_values(values, field):
    assert build_metadata_filter(
        _filters(MetadataFilter(key="key", operator=FilterOperator.IN, value=values))
    ) == {"bool": {"must": [{"terms": {field: values}}]}}
    assert build_metadata_filter(
        _filters(MetadataFilter(key="key", operator=FilterOperator.NIN, value=values))
    ) == {"bool": {"must": [{"bool": {"must_not": [{"terms": {field: values}}]}}]}}


def test_the_mapping_decides_the_field_of_a_string():
    # A date-like string is mapped as a date, which has no keyword subfield
    mapping = {
        **_MAPPING,
        "code": {"type": "keyword"},
        "title": {"type": "text", "fields": {"raw": {"type": "keyword"}}},
    }
    clause = build_metadata_filter(
        _filters(
            MetadataFilter(key="t", value="Orders"),
            MetadataFilter(key="day", value="2026-12-01"),
            MetadataFilter(key="code", value="A-1"),
            MetadataFilter(key="title", value="Users Table"),
            MetadataFilter(key="unknown", value="x"),
        ),
        mapping,
    )
    assert clause == {
        "bool": {
            "must": [
                {"term": {"metadata.t.keyword": "Orders"}},
                {"term": {"metadata.day": "2026-12-01"}},
                {"term": {"metadata.code": "A-1"}},
                {"term": {"metadata.title.raw": "Users Table"}},
                {"term": {"metadata.unknown.keyword": "x"}},
            ]
        }
    }


def test_read_metadata_mapping():
    assert read_metadata_mapping(_client_with_mapping("idx"), "idx") == _MAPPING
    failing = MagicMock()
    failing.indices.get_mapping.side_effect = RuntimeError("no permission")
    assert read_metadata_mapping(failing, "idx") is None


def test_or_condition_needs_one_clause():
    clause = build_metadata_filter(
        _filters(
            MetadataFilter(key="table_name", value="Orders"),
            MetadataFilter(key="table_name", value="users"),
            condition=FilterCondition.OR,
        )
    )
    assert clause == {
        "bool": {
            "should": [
                {"term": {"metadata.table_name.keyword": "Orders"}},
                {"term": {"metadata.table_name.keyword": "users"}},
            ],
            "minimum_should_match": 1,
        }
    }


def test_an_operator_it_cannot_express_raises_instead_of_being_ignored():
    # Ignoring the filter would return documents it excludes
    with pytest.raises(ValueError, match="does not support the filter operator"):
        build_metadata_filter(
            _filters(
                MetadataFilter(key="k", operator=FilterOperator.EXISTS, value=True)
            )
        )


def test_vector_store_search_applies_the_filters():
    store = ElasticStore.__new__(ElasticStore)
    store.index_name = "tables"
    store.es_client_python = _client_with_mapping("tables")
    store.es_client_python.search.return_value = {"hits": {"hits": []}}

    store._search(
        "orders", topk=3, filters=_filters(MetadataFilter(key="t", value="Orders"))
    )

    body = store.es_client_python.search.call_args.kwargs["body"]
    assert body == {
        "query": {
            "bool": {
                "must": [{"match": {"context": "orders"}}],
                "filter": [
                    {"bool": {"must": [{"term": {"metadata.t.keyword": "Orders"}}]}}
                ],
            }
        }
    }


def test_full_text_store_filters_without_changing_the_match():
    store = ElasticDocumentStore.__new__(ElasticDocumentStore)
    store._index_name = "docs"
    store._es_client = _client_with_mapping("docs")
    query = store._build_query(
        "orders", _filters(MetadataFilter(key="n", operator=FilterOperator.GT, value=1))
    )
    assert query == {
        "query": {
            "bool": {
                "must": [{"match": {"content": "orders"}}],
                "filter": [{"bool": {"must": [{"range": {"metadata.n": {"gt": 1}}}]}}],
            }
        }
    }
    assert store._build_query("orders", None) == {
        "query": {"bool": {"must": [{"match": {"content": "orders"}}]}}
    }
