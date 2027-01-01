"""Renaming a document must rename all of its chunks."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from dbgpt.storage.metadata import db

from ..api.schemas import DocumentServeRequest
from ..models.chunk_db import DocumentChunkDao
from ..models.document_db import KnowledgeDocumentDao, KnowledgeDocumentEntity
from ..service.service import Service


@pytest.fixture(autouse=True)
def setup_db():
    db.init_db("sqlite:///:memory:")
    db.create_all()
    yield


def _create_document(document_dao, chunk_dao, doc_name, num_chunks):
    doc_id = document_dao.create_knowledge_document(
        KnowledgeDocumentEntity(
            doc_name=doc_name,
            doc_type="TEXT",
            space="space",
            chunk_size=num_chunks,
            status="FINISHED",
            content="",
            result="",
        )
    )
    chunk_dao.create_documents_chunks(
        [
            SimpleNamespace(
                doc_name=doc_name,
                doc_type="TEXT",
                document_id=doc_id,
                content=f"chunk {i}",
                meta_info="",
            )
            for i in range(num_chunks)
        ]
    )
    return doc_id


def test_update_document_renames_every_chunk():
    document_dao, chunk_dao = KnowledgeDocumentDao(), DocumentChunkDao()
    doc_id = _create_document(document_dao, chunk_dao, "old.txt", 3)
    other_id = _create_document(document_dao, chunk_dao, "other.txt", 2)
    service = Service(
        system_app=Mock(),
        config=Mock(),
        dao=Mock(),
        document_dao=document_dao,
        chunk_dao=chunk_dao,
    )

    service.update_document(DocumentServeRequest(id=doc_id, doc_name="new.txt"))

    assert document_dao.get_one({"id": doc_id}).doc_name == "new.txt"
    chunks = chunk_dao.get_list({"document_id": doc_id})
    assert [c.doc_name for c in chunks] == ["new.txt"] * 3
    assert chunk_dao.get_list({"doc_name": "old.txt"}) == []
    others = chunk_dao.get_list({"document_id": other_id})
    assert [c.doc_name for c in others] == ["other.txt"] * 2
