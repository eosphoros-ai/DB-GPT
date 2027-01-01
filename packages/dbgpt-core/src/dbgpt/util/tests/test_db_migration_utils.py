"""Tests for DB-GPT's Alembic configuration and generated migrations."""

import shutil
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


def test_create_alembic_config_creates_versions_dir(tmp_path):
    """create_alembic_config must create script_location and versions/ directories."""
    from dbgpt.util._db_migration_utils import create_alembic_config

    mock_engine = MagicMock()
    mock_engine.url = "sqlite:///test.db"
    mock_base = MagicMock()
    mock_base.metadata = MagicMock()
    mock_session = MagicMock()

    alembic_root = str(tmp_path)

    with patch("dbgpt.util._db_migration_utils.AlembicConfig") as mock_alembic_cfg_cls:
        mock_cfg = MagicMock()
        mock_alembic_cfg_cls.return_value = mock_cfg

        result = create_alembic_config(
            alembic_root, mock_engine, mock_base, mock_session
        )

    alembic_dir = tmp_path / "alembic"
    versions_dir = alembic_dir / "versions"
    assert alembic_dir.exists(), "script_location directory must be created"
    assert versions_dir.exists(), "versions directory must be created"
    assert result is mock_cfg


@pytest.mark.parametrize("add_column", [False, True])
def test_migration_preserves_registry_provider_info(tmp_path, monkeypatch, add_column):
    """Existing registries may already contain display data from an older release."""
    from sqlalchemy import (
        Column,
        Integer,
        MetaData,
        Table,
        create_engine,
        inspect,
        text,
    )

    from dbgpt.storage.metadata import db_manager
    from dbgpt.util._db_migration_utils import (
        create_alembic_config,
        create_migration_script,
        upgrade_database,
    )

    template = Path(__file__).resolve().parents[6] / "pilot/meta_data/alembic"
    scripts = tmp_path / "alembic"
    scripts.mkdir()
    for name in ("env.py", "script.py.mako"):
        shutil.copy(template / name, scripts)
    engine = create_engine("sqlite://")
    metadata = MetaData()
    table = Table("dbgpt_cluster_registry_instance", metadata, Column("id", Integer))
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN provider_info JSON"))
        conn.execute(text(f"INSERT INTO {table.name} VALUES (1, '{{}}')"))
    if add_column:
        table.append_column(Column("another_column", Integer))
    db = MagicMock(engine=engine, metadata=metadata)
    monkeypatch.setattr(db_manager, "db", db)
    config = create_alembic_config(str(tmp_path), engine, db, db.session)
    revision = create_migration_script(config, engine)
    assert "provider_info" not in Path(revision).read_text()
    upgrade_database(config, engine)
    with engine.connect() as conn:
        assert conn.scalar(text(f"SELECT provider_info FROM {table.name}")) == "{}"
    columns = {c["name"] for c in inspect(engine).get_columns(table.name)}
    assert ("another_column" in columns) is add_column
    engine.dispose()
