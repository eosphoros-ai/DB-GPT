"""Full and incremental Git sync must preserve the last usable index on failure."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import event

from dbgpt.rag.knowledge.base import KnowledgeType
from dbgpt.storage.metadata import DatabaseManager
from dbgpt_ext.rag.knowledge.git_repo import GitRepoKnowledge

from ..config import ServeConfig
from ..models.chunk_db import DocumentChunkDao, DocumentChunkEntity
from ..models.document_db import KnowledgeDocumentDao, KnowledgeDocumentEntity
from ..models.models import KnowledgeSpaceEntity
from ..service.git_repo_sync_service import GitRepoSyncService
from ..service.service import Service


@pytest.fixture
def sync_case(tmp_path, monkeypatch):
    manager = DatabaseManager()
    manager.init_db(f"sqlite:///{tmp_path}/git.db")
    for entity in (KnowledgeDocumentEntity, DocumentChunkEntity):
        entity.__table__.create(manager.engine)
    space = KnowledgeSpaceEntity(
        id=1,
        name="manuals",
        domain_type="git_repo",
        vector_type="chroma",
        context=json.dumps({"last_sync_commit": "before"}),
    )
    spaces = Mock()
    spaces.get_knowledge_space.return_value = [space]
    storage = Mock()
    monkeypatch.setattr(Service, "storage_manager", property(lambda _: storage))
    service = Service(
        None,
        ServeConfig(),
        dao=spaces,
        document_dao=KnowledgeDocumentDao(manager),
        chunk_dao=DocumentChunkDao(manager),
    )
    changes = {
        "head_commit": "after",
        "added": [],
        "modified": [],
        "deleted": ["guide.md"],
    }
    monkeypatch.setattr(GitRepoKnowledge, "load_incremental", lambda *_: changes)
    try:
        yield service, space, changes, storage.get_storage_connector.return_value
    finally:
        manager.engine.dispose()


def add_guide(service, repo, branch, vector_id, path="guide.md"):
    meta = {"repo_url": repo, "branch": branch, "file_path": path}
    doc_id = service._document_dao.create_knowledge_document(
        KnowledgeDocumentEntity(
            space="manuals",
            doc_type=KnowledgeType.GIT_REPO.name,
            doc_name="guide",
            content=repo,
            summary=json.dumps(meta),
        )
    )
    service._chunk_dao.create_documents_chunks(
        [
            DocumentChunkEntity(
                document_id=doc_id,
                content="Guide",
                meta_info=json.dumps({"vector_id": vector_id}),
            )
        ]
    )
    return doc_id


@pytest.mark.parametrize("document_ids", [None, "first,second"])
def test_other_document_types_use_only_document_vector_ids(sync_case, document_ids):
    service, _, _, vectors = sync_case
    doc_id = service._document_dao.create_knowledge_document(
        KnowledgeDocumentEntity(
            space="manuals", doc_type="TXT", doc_name="guide", vector_ids=document_ids
        )
    )
    service._chunk_dao.create_documents_chunks(
        [
            DocumentChunkEntity(
                document_id=doc_id,
                content="Guide",
                meta_info=json.dumps({"vector_id": "unrelated"}),
            )
        ]
    )
    service.delete_document(str(doc_id))
    if document_ids:
        vectors.delete_by_ids.assert_called_once_with(document_ids)
    else:
        vectors.delete_by_ids.assert_not_called()


@pytest.mark.asyncio
async def test_git_cleanup_is_scoped_to_repo_and_branch(sync_case):
    service, space, _, vectors = sync_case
    removed = add_guide(service, "repo", "main", "old-guide")
    keep = [
        add_guide(service, "repo", "other", "other-branch"),
        add_guide(service, "other", "main", "other-repo"),
        add_guide(service, "repo", None, "unknown-branch"),
    ]
    result = await GitRepoSyncService(service)._async_incremental_sync(
        "1", space, "repo", last_commit="before"
    )
    assert result["status"] == "completed"
    assert result["deleted"] == 1
    assert service._document_dao.document_by_id(removed) is None
    assert not service._chunk_dao.get_document_chunk_identities(removed)
    for doc_id in keep:
        assert service._document_dao.document_by_id(doc_id)
        assert service._chunk_dao.get_document_chunk_identities(doc_id)
    vectors.delete_by_ids.assert_called_once_with("old-guide")
    assert json.loads(space.context)["last_sync_commit"] == "after"


@pytest.mark.asyncio
async def test_git_cleanup_checks_later_pages_without_guessing_vector_ids(
    sync_case, monkeypatch
):
    service, space, _, vectors = sync_case
    doc_id = add_guide(service, "repo", "main", None)
    service._chunk_dao.create_documents_chunks(
        [
            DocumentChunkEntity(
                document_id=doc_id,
                content="Partially indexed",
                meta_info=json.dumps({"chunk_id": "unconfirmed"}),
            )
        ]
    )
    dao = service._document_dao
    get_documents = dao.get_knowledge_documents

    def read_page(query, page, page_size):
        if page == 1:
            return [KnowledgeDocumentEntity(summary="{}")] * page_size
        return get_documents(query, page=page - 1, page_size=page_size)

    monkeypatch.setattr(dao, "get_knowledge_documents", read_page)
    result = await GitRepoSyncService(service)._async_incremental_sync(
        "1", space, "repo", last_commit="before"
    )
    assert result["deleted"] == 1
    assert dao.document_by_id(doc_id) is None
    assert not service._chunk_dao.get_document_chunk_identities(doc_id)
    vectors.delete_by_ids.assert_not_called()


@pytest.mark.asyncio
async def test_git_read_failure_keeps_data_and_checkpoint(sync_case):
    service, space, changes, vectors = sync_case
    doc_id = add_guide(service, "repo", "main", "old-guide")
    changes["unreadable"] = ["another.md"]
    result = await GitRepoSyncService(service)._async_incremental_sync(
        "1", space, "repo", last_commit="before"
    )
    assert result["status"] == "failed"
    assert json.loads(space.context)["last_sync_commit"] == "before"
    assert service._document_dao.document_by_id(doc_id)
    assert service._chunk_dao.get_document_chunk_identities(doc_id)
    vectors.delete_by_ids.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("fallback", [False, True])
async def test_full_sync_retires_only_excluded_links_and_confirmed_empty_files(
    sync_case, tmp_path, monkeypatch, fallback
):
    service, space, _, vectors = sync_case
    removed = add_guide(service, "repo", "main", "rejected")
    empty = add_guide(service, "repo", "main", "empty", "empty.md")
    other = add_guide(service, "repo", "other", "other-branch")
    keep = []
    for path in ("not-scanned.md", ".draft.md", "unreadable.md", "invalid.md"):
        keep.append(add_guide(service, "repo", "main", path, path))

    root = tmp_path / "checkout"
    (root / "build").mkdir(parents=True)
    (root / "build/generated.md").write_text("Excluded", encoding="utf-8")
    try:
        (root / "guide.md").symlink_to("build/generated.md")
    except (OSError, NotImplementedError):
        pytest.skip("File symlinks are unavailable")
    (root / ".draft.md").write_bytes(b"")
    (root / "empty.md").write_bytes(b" \t\n")
    (root / "invalid.md").write_bytes(b"\xff")
    (root / "unreadable.md").write_text("Retry later", encoding="utf-8")

    def checkout(knowledge, shallow):
        knowledge._clone_dir = str(root)
        knowledge._head_commit = "after"

    original_open = Path.open

    def open_file(path, *args, **kwargs):
        if path.name == "unreadable.md":
            raise PermissionError("Temporary read failure")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)
    monkeypatch.setattr(GitRepoKnowledge, "_clone_repo", checkout)
    monkeypatch.setattr(GitRepoKnowledge, "load_incremental", lambda *_: None)
    sync = GitRepoSyncService(service)
    if fallback:
        result = await sync._async_incremental_sync(
            "1", space, "repo", last_commit="before"
        )
    else:
        result = await sync._async_sync_repo("1", space, "repo")
    assert result["status"] == "completed"
    assert service._document_dao.document_by_id(removed) is None
    assert service._document_dao.document_by_id(empty) is None
    assert all(service._document_dao.document_by_id(i) for i in [other, *keep])
    assert sorted(call.args[0] for call in vectors.delete_by_ids.call_args_list) == [
        "empty",
        "rejected",
    ]


@pytest.mark.asyncio
async def test_incremental_uses_only_matching_full_sync_filters(sync_case, monkeypatch):
    service, space, changes, _ = sync_case
    sync = GitRepoSyncService(service)
    monkeypatch.setattr(GitRepoKnowledge, "load", lambda _: [])
    result = await sync._async_sync_repo(
        "1", space, "repo", exclude_dirs=["drafts"], exclude_extensions=[".py"]
    )
    assert result["status"] == "completed"
    decisions = []

    def load_changes(knowledge, last_commit):
        decisions.append(
            [knowledge.should_index_file(p) for p in ("drafts/x.md", "x.py", "x.md")]
        )
        return changes

    monkeypatch.setattr(GitRepoKnowledge, "load_incremental", load_changes)
    for branch in ("main", "other"):
        result = await sync._async_incremental_sync(
            "1", space, "repo", branch=branch, last_commit="before"
        )
        assert result["status"] == "completed"
    assert decisions == [[False, False, True], [True, True, True]]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["rename", "modify", "full"])
async def test_git_write_failure_preserves_previous_index_until_retry(
    sync_case, monkeypatch, mode
):
    service, space, changes, vectors = sync_case
    sync = GitRepoSyncService(service)
    old_id = add_guide(service, "repo", "main", "old-guide")
    path = "renamed.md" if mode == "rename" else "guide.md"
    doc = GitRepoKnowledge(repo_url="repo").build_document_from_content(
        path, "# Updated\n\nNew content"
    )
    if mode != "rename":
        changes["deleted"] = []
    changes["modified"] = [doc]

    def scan(knowledge):
        knowledge._head_commit = "after"
        return [doc]

    monkeypatch.setattr(GitRepoKnowledge, "load", scan)

    async def run():
        if mode == "full":
            return await sync._async_sync_repo("1", space, "repo")
        return await sync._async_incremental_sync(
            "1",
            space,
            "repo",
            last_commit=json.loads(space.context)["last_sync_commit"],
        )

    vectors.aload_document_with_limit = AsyncMock(
        side_effect=RuntimeError("index unavailable")
    )
    result = await run()
    assert result["status"] == "failed"
    assert sync.get_index_status("1")["status"] == "FAILED"
    assert json.loads(space.context)["last_sync_commit"] == "before"
    assert service._document_dao.document_by_id(old_id)
    assert service._chunk_dao.get_document_chunk_identities(old_id)
    vectors.delete_by_ids.assert_not_called()

    vectors.aload_document_with_limit = AsyncMock(return_value=["new-guide"])
    result = await run()
    assert result["status"] == "completed"
    assert result["indexed"] == 1
    assert json.loads(space.context)["last_sync_commit"] == "after"
    assert sync.get_index_status("1")["status"] == "FINISHED"
    assert not service._chunk_dao.get_document_chunk_identities(old_id)
    vectors.delete_by_ids.assert_called_once_with("old-guide")
    docs = service._document_dao.get_knowledge_documents(
        KnowledgeDocumentEntity(space="manuals")
    )
    assert len(docs) == 1
    assert json.loads(docs[0].summary)["file_path"] == path
    chunks = service._chunk_dao.get_document_chunk_identities(docs[0].id)
    assert [json.loads(c.meta_info)["vector_id"] for c in chunks] == ["new-guide"]


@pytest.mark.asyncio
async def test_partial_index_write_only_rolls_back_confirmed_new_vectors(sync_case):
    service, space, changes, vectors = sync_case
    old_id = add_guide(service, "repo", "main", "old-guide")
    doc = GitRepoKnowledge(repo_url="repo").build_document_from_content(
        "renamed.md", "# First\n\nOne\n\n# Second\n\nTwo"
    )
    changes["modified"] = [doc]
    vectors.aload_document_with_limit = AsyncMock(return_value=["partial-id"])

    result = await GitRepoSyncService(service)._async_incremental_sync(
        "1", space, "repo", last_commit="before"
    )

    assert len(vectors.aload_document_with_limit.call_args.args[0]) == 2
    assert result["status"] == "failed"
    assert json.loads(space.context)["last_sync_commit"] == "before"
    assert service._document_dao.document_by_id(old_id)
    assert service._chunk_dao.get_document_chunk_identities(old_id)
    vectors.delete_by_ids.assert_called_once_with("partial-id")


@pytest.mark.asyncio
async def test_heading_only_markdown_does_not_block_a_normal_update(sync_case):
    service, space, changes, vectors = sync_case
    knowledge = GitRepoKnowledge(repo_url="repo")
    changes["deleted"] = []
    changes["added"] = [
        knowledge.build_document_from_content("chapter.md", "# Heading"),
        knowledge.build_document_from_content("page.md", "Index this page"),
    ]

    async def write(chunks, *args):
        return [c.chunk_id for c in chunks]

    vectors.aload_document_with_limit = write
    sync = GitRepoSyncService(service)
    result = await sync._async_incremental_sync(
        "1", space, "repo", last_commit="before"
    )
    assert result["status"] == "completed"
    assert sync.get_index_status("1")["finished"] == 2
    assert json.loads(space.context)["last_sync_commit"] == "after"


@pytest.mark.asyncio
async def test_chunk_insert_failure_rolls_back_document_and_allows_retry(sync_case):
    service, space, changes, vectors = sync_case
    old_id = add_guide(service, "repo", "main", "old-guide")
    changes["deleted"] = []
    changes["modified"] = [
        GitRepoKnowledge(repo_url="repo").build_document_from_content(
            "guide.md", "Replacement"
        )
    ]
    vectors.aload_document_with_limit = AsyncMock(
        side_effect=[["new-vector"], ["retry-vector"]]
    )
    sync = GitRepoSyncService(service)

    def fail_insert(mapper, connection, target):
        raise RuntimeError("Chunk insert failed")

    event.listen(DocumentChunkEntity, "before_insert", fail_insert)
    try:
        result = await sync._async_incremental_sync(
            "1", space, "repo", last_commit="before"
        )
    finally:
        event.remove(DocumentChunkEntity, "before_insert", fail_insert)

    assert result["status"] == "failed"
    assert sync.get_index_status("1")["total_files"] == 1
    assert json.loads(space.context)["last_sync_commit"] == "before"
    assert service._chunk_dao.get_document_chunk_identities(old_id)
    vectors.delete_by_ids.assert_called_once_with("new-vector")
    result = await sync._async_incremental_sync(
        "1", space, "repo", last_commit="before"
    )
    assert result["status"] == "completed"
    assert sync.get_index_status("1")["finished"] == 1
    assert not service._chunk_dao.get_document_chunk_identities(old_id)
    vectors.delete_by_ids.assert_called_with("old-guide")


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["RUNNING", "FAILED", "FINISHED"])
async def test_full_sync_only_skips_completed_versions(sync_case, monkeypatch, status):
    service, space, _, vectors = sync_case
    doc = GitRepoKnowledge(repo_url="repo").build_document_from_content(
        "guide.md", "Guide"
    )
    service._document_dao.create_knowledge_document(
        KnowledgeDocumentEntity(
            space=space.name,
            doc_type=KnowledgeType.GIT_REPO.name,
            status=status,
            summary=json.dumps(doc.metadata),
        )
    )
    monkeypatch.setattr(GitRepoKnowledge, "load", lambda _: [doc])
    vectors.aload_document_with_limit = AsyncMock(return_value=["indexed-guide"])
    sync = GitRepoSyncService(service)
    result = await sync._async_sync_repo("1", space, "repo")

    assert result["status"] == "completed"
    assert result["indexed"] == int(status != "FINISHED")
    assert result["skipped"] == int(status == "FINISHED")
    assert sync.get_index_status("1")["finished"] == 1
