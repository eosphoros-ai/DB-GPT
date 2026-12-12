"""Tests for cosine similarity with zero embeddings."""

from unittest.mock import Mock

import numpy as np
import pytest

from dbgpt.util.similarity_util import calculate_cosine_similarity, cosine_similarity


@pytest.mark.parametrize(
    "left, right, expected",
    [
        ([0, 0], [1, 0], 0.0),
        ([1, 0], [0, 0], 0.0),
        ([1, 0], [-2, 0], -1.0),
    ],
)
def test_cosine_similarity(left, right, expected):
    assert cosine_similarity(left, right) == expected


@pytest.mark.parametrize(
    "query, expected",
    [
        ([1, 0], [1.0, 0.0, -0.6]),
        ([0, 0], [0.0, 0.0, 0.0]),
    ],
)
def test_calculate_cosine_similarity(query, expected):
    embeddings = Mock()
    embeddings.embed_query.return_value = query
    embeddings.embed_documents.return_value = [[2, 0], [0, 0], [-3, 4]]

    scores = calculate_cosine_similarity(embeddings, "query", ["a", "b", "c"])

    np.testing.assert_allclose(scores, expected)
