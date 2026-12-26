import gzip
import json
from contextlib import closing
from io import BytesIO
from types import SimpleNamespace

import duckdb
import pytest
from fastapi import HTTPException

from dbgpt import SystemApp
from dbgpt.core.interface.file import (
    FileStorageClient,
    FileStorageSystem,
    LocalFileStorage,
)
from dbgpt.core.interface.message import ViewMessage
from dbgpt.storage.chat_history.chat_history_db import ChatHistoryDao
from dbgpt_app.openapi.api_v1 import uploaded_dataset_registry
from dbgpt_app.scene import BaseChat, ChatParam, ChatScene
from dbgpt_app.scene.chat_data.chat_excel.excel_analyze.chat import ChatExcel
from dbgpt_app.scene.chat_data.chat_excel.excel_learning.out_parser import (
    LearningExcelOutputParser,
)
from dbgpt_app.scene.chat_data.chat_excel.excel_reader import (
    ExcelReader,
    TransformedExcelResponse,
)


@pytest.mark.parametrize("name", ["O'Brien.csv", "sales[1].csv"])
def test_direct_import_reads_the_literal_csv_name(tmp_path, name):
    source = tmp_path / name
    source.write_bytes(b"amount\n42\n")
    (tmp_path / "sales1.csv").write_bytes(b"amount\n99\n")

    with closing(ExcelReader("chat", str(source), read_type="direct")) as reader:
        assert reader.get_sample_data(reader.temp_table_name) == (["amount"], [(42,)])


@pytest.fixture
def excel_history():
    return []


@pytest.fixture
def excel_app(tmp_path, monkeypatch, excel_history):
    data = tmp_path / "data"
    monkeypatch.setattr(uploaded_dataset_registry, "upload_work_dir", lambda: tmp_path)
    monkeypatch.setattr(
        "dbgpt.configs.model_config.KNOWLEDGE_UPLOAD_ROOT_PATH", str(data)
    )
    monkeypatch.setattr("dbgpt.util.file_client.KNOWLEDGE_UPLOAD_ROOT_PATH", str(data))
    monkeypatch.setattr(
        "dbgpt_app.scene.chat_data.chat_excel.excel_analyze.chat.DATA_DIR", str(data)
    )
    monkeypatch.setattr(
        ChatHistoryDao,
        "get_by_uid",
        lambda self, uid: SimpleNamespace(user_name="alice"),
    )

    # File import happens before model and conversation services are initialized.
    def init_chat(self, **kwargs):
        self.history_messages = excel_history

    monkeypatch.setattr(BaseChat, "__init__", init_chat)
    app = SystemApp()
    storage = FileStorageSystem({"local": LocalFileStorage(str(tmp_path / "storage"))})
    app.register(FileStorageClient, storage_system=storage)
    return app


def open_excel(app, selection, user="alice", session="chat"):
    params = ChatParam(
        chat_session_id=session,
        current_user_input="Analyze",
        model_name="test",
        select_param=selection,
        chat_mode=ChatScene.ChatExcel,
        user_name=user,
    )
    return ChatExcel(params, app).excel_reader


@pytest.mark.parametrize(
    "selection",
    [str, lambda p: {"file_path": str(p)}, lambda p: json.dumps({"file_path": str(p)})],
    ids=["absolute", "object", "json"],
)
def test_excel_rejects_unowned_paths_before_import(excel_app, tmp_path, selection):
    source = tmp_path / "outside.csv"
    source.write_bytes(b"amount\n99\n")
    with pytest.raises(HTTPException) as error:
        open_excel(excel_app, selection(source))
    assert error.value.status_code == 404
    assert not list(tmp_path.rglob("*.duckdb"))


@pytest.mark.parametrize("legacy", [False, True])
def test_excel_reopens_local_upload_for_its_owner(excel_app, tmp_path, legacy):
    if legacy:
        source = tmp_path / "data" / "chat" / "chat_sales.csv"
        selection = json.dumps({"file_path": str(source)})
    else:
        source = tmp_path / "python_uploads" / "alice" / "O'Brien.csv"
        selection = str(source)
    source.parent.mkdir(parents=True)
    source.write_bytes(b"amount\n42\n")

    with closing(open_excel(excel_app, selection)) as reader:
        reader.transform_table(
            reader.temp_table_name,
            reader.table_name,
            TransformedExcelResponse(
                description="Sales",
                columns=[{"old_column_name": "amount", "new_column_name": "total"}],
                plans=[],
            ),
        )
    with closing(open_excel(excel_app, selection)) as reader:
        assert reader.get_sample_data(reader.table_name) == (["total"], [(42,)])
    with pytest.raises(HTTPException) as error:
        open_excel(excel_app, selection, user="bob")
    assert error.value.status_code == 404


def test_excel_isolates_local_files_and_detects_replacement(excel_app, tmp_path):
    root = tmp_path / "python_uploads"
    sales = root / "alice" / "sales.csv"
    sources = [
        (sales, "alice", 18),
        (root / "bob" / "sales.csv", "bob", 24),
        (root / "alice" / "reports" / "sales.csv", "alice", 32),
        (sales, "alice", 19),
    ]
    for path, user, value in sources:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"amount\n{value}\n", encoding="utf-8")
        with closing(open_excel(excel_app, str(path), user)) as reader:
            assert reader.get_sample_data(reader.temp_table_name) == (
                ["amount"],
                [(value,)],
            )


def test_excel_restores_legacy_chats_from_their_own_uploads(
    excel_app, excel_history, tmp_path
):
    data = tmp_path / "data"
    old_cache = data / "_chat_excel_tmp" / "_chat_excel_sales.csv.duckdb"
    old_cache.parent.mkdir(parents=True)
    with duckdb.connect(str(old_cache)) as db:
        db.execute("CREATE TABLE data_analysis_table AS SELECT 99 AS total")

    excel_history.append(
        ViewMessage(content="### **Data Structure**\n- **1. total(amount)**: _Sales_\n")
    )
    for session, amount in [("first", 18), ("second", 9)]:
        source = data / session / f"{session}_sales.csv"
        source.parent.mkdir()
        source.write_text(f"amount\n{amount}\n", encoding="utf-8")
        selection = json.dumps({"file_path": str(source)})
        for _ in range(2):
            with closing(open_excel(excel_app, selection, session=session)) as reader:
                assert reader.get_sample_data(reader.table_name) == (
                    ["total"],
                    [(amount,)],
                )
    assert old_cache.is_file()


def test_excel_restores_learned_identifiers_on_cache_miss(
    excel_app, excel_history, tmp_path
):
    source = tmp_path / "python_uploads" / "alice" / "sales.csv"
    source.parent.mkdir(parents=True)
    source.write_text("金额(元),类别\n18,books\n", encoding="utf-8")
    learned = TransformedExcelResponse(
        description="Sales",
        columns=[
            {"old_column_name": "金额(元)", "new_column_name": "total$"},
            {"old_column_name": "类别", "new_column_name": '"item (type)"'},
        ],
        plans=[],
    )
    rendered = LearningExcelOutputParser().parse_view_response(None, learned, None)
    excel_history.append(ViewMessage(content=rendered))
    with closing(open_excel(excel_app, str(source))) as reader:
        assert reader.get_sample_data(reader.table_name) == (
            ["total$", "item (type)"],
            [(18, "books")],
        )


def test_excel_rebuilds_changed_schema_without_replaying_learning(
    excel_app, excel_history, tmp_path
):
    source = tmp_path / "python_uploads" / "alice" / "sales.csv"
    source.parent.mkdir(parents=True)
    source.write_text("amount\n18\n", encoding="utf-8")
    excel_history.append(
        ViewMessage(content="### **Data Structure**\n- **1. total(amount)**: _Sales_\n")
    )
    with closing(open_excel(excel_app, str(source))) as reader:
        assert reader.get_sample_data(reader.table_name) == (["total"], [(18,)])
    source.write_text("units,price\n3,7\n", encoding="utf-8")
    with closing(open_excel(excel_app, str(source))) as reader:
        assert reader.get_sample_data(reader.table_name) == (
            ["units", "price"],
            [(3, 7)],
        )
    assert len(excel_history) == 1


def test_excel_reads_stored_upload(excel_app):
    fs = FileStorageClient.get_instance(excel_app)
    uri = fs.save_file(
        "dbgpt_app_file",
        "sales.csv",
        BytesIO(b"amount\n42\n"),
        custom_metadata={"user_name": "alice", "conv_uid": "chat"},
    )
    with closing(open_excel(excel_app, {"file_path": uri})) as reader:
        assert reader.get_sample_data(reader.temp_table_name) == (["amount"], [(42,)])


def test_excel_limits_external_access_after_import_and_on_reopen(excel_app, tmp_path):
    source = tmp_path / "python_uploads" / "alice" / "sales.csv"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"amount\n42\n")
    for _ in range(2):
        with closing(open_excel(excel_app, str(source))) as reader:
            _, rows = reader.run(
                "SELECT current_setting('enable_external_access'), sum(amount) "
                "FROM temp_table",
                reader.temp_table_name,
                transform=False,
            )
            assert rows == [(False, 42)]


def test_excel_keeps_encoding_fallback_for_local_uploads(excel_app, tmp_path):
    source = tmp_path / "python_uploads" / "alice" / "cities.csv"
    source.parent.mkdir(parents=True)
    source.write_bytes("region\nMünchen\n".encode("latin-1"))
    with closing(open_excel(excel_app, str(source))) as reader:
        assert reader.get_sample_data(reader.temp_table_name) == (
            ["region"],
            [("München",)],
        )


@pytest.mark.parametrize("ext", ["xlsx", "json", "parquet"])
def test_excel_reads_supported_upload_formats(excel_app, tmp_path, ext):
    source = tmp_path / "python_uploads" / "alice" / f"O'Brien[1].{ext}"
    source.parent.mkdir(parents=True)
    if ext == "xlsx":
        from openpyxl import Workbook

        workbook = Workbook()
        workbook.active.append(["amount"])
        workbook.active.append([42])
        workbook.save(source)
    elif ext == "parquet":
        with duckdb.connect(":memory:") as db:
            db.sql("SELECT 42 AS amount").to_parquet(str(source))
    else:
        source.write_bytes(b'[{"amount":42}]')

    with closing(open_excel(excel_app, {"file_path": str(source)})) as reader:
        assert reader.get_sample_data(reader.temp_table_name) == (["amount"], [(42,)])


@pytest.mark.parametrize(
    "extension, content",
    [
        ("tsv", b"item\tamount\nbook\t18\npen\t9\n"),
        ("jsonl", b'{"item":"book","amount":18}\n{"item":"pen","amount":9}\n'),
        ("csv.gz", gzip.compress(b"item,amount\nbook,18\npen,9\n")),
    ],
    ids=["tsv", "jsonl", "csv.gz"],
)
def test_excel_imports_local_tabular_formats(excel_app, tmp_path, extension, content):
    source = tmp_path / "python_uploads" / "alice" / f"O'Brien[1].{extension}"
    source.parent.mkdir(parents=True)
    source.write_bytes(content)
    with closing(open_excel(excel_app, str(source))) as reader:
        columns, rows = reader.get_sample_data(reader.temp_table_name)
        assert columns == ["item", "amount"]
        assert sorted(rows) == [("book", 18), ("pen", 9)]


@pytest.mark.parametrize("link_root", [False, True])
def test_excel_rejects_symlinks_outside_legacy_uploads(excel_app, tmp_path, link_root):
    outside = tmp_path / "other"
    outside.mkdir()
    source = outside / "sales.csv"
    source.write_bytes(b"amount\n99\n")
    legacy = tmp_path / "data" / "chat"
    legacy.parent.mkdir()
    if link_root:
        legacy.symlink_to(outside, target_is_directory=True)
    else:
        legacy.mkdir()
        (legacy / source.name).symlink_to(source)
    with pytest.raises(HTTPException) as error:
        open_excel(excel_app, str(legacy / source.name))
    assert error.value.status_code == 404
