"""Tests for the TuGraph connector."""

from unittest.mock import MagicMock, Mock

import pytest

from dbgpt_ext.datasource.conn_tugraph import TuGraphConnector


def test_create_graph_propagates_deferred_error():
    driver = MagicMock()
    session = driver.session.return_value.__enter__.return_value
    listing = Mock()
    listing.data.return_value = []
    creation = Mock()
    error = RuntimeError("graph allocation failed")
    creation.consume.side_effect = error
    session.run.side_effect = [listing, creation]

    connector = TuGraphConnector(driver, "default")
    with pytest.raises(Exception, match="Failed to create graph 'demo'") as exc:
        connector.create_graph("demo")

    assert exc.value.__cause__ is error
