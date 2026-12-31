"""Git Repository Sync Service - Server-side clone mode.

Handles cloning a git repository, scanning files, indexing them
through the DomainIndex ETL pipeline, and supporting incremental sync.

Sync operations run asynchronously in the background via asyncio.create_task,
returning immediately so the HTTP request does not block. Clients poll
GET /{space_id}/git/sync-status for progress.

Adapted to DB-GPT's data model:
- KnowledgeSpaceEntity: id, name, vector_type, domain_type
- KnowledgeDocumentEntity: id, doc_name, doc_type, space (name), content, meta_info
- DocumentChunkEntity: id, document_id, content, meta_info
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import TYPE_CHECKING, Dict, List, NamedTuple, Optional, Set

from dbgpt.core import Chunk, Document
from dbgpt.rag.knowledge.base import KnowledgeType

from ..domain.factory import DomainKnowledgeIndexFactory

if TYPE_CHECKING:
    from ..models.models import KnowledgeSpaceEntity

logger = logging.getLogger(__name__)


class _IndexedDocument(NamedTuple):
    id: int
    content_hash: str
    status: str


class GitRepoSyncService:
    """Service for syncing git repository content into a knowledge space.

    Supports:
    - Full sync: clone repo → scan files → index all
    - Incremental sync: git diff → index only changed files
    - File filtering: include/exclude dirs, skip patterns
    - Content hash deduplication
    - Async background execution with status polling
    """

    def __init__(self, service):
        """Initialize with reference to the RAG service.

        Args:
            service: The RAG Service instance for document/chunk operations.
        """
        self.service = service

    def _resolve_space(self, knowledge_id: str):
        """Resolve knowledge space by id or name.

        Returns the KnowledgeSpaceEntity or None.
        """
        from ..models.models import KnowledgeSpaceEntity

        # Try by id first if numeric
        if str(knowledge_id).isdigit():
            spaces = self.service._dao.get_knowledge_space(
                KnowledgeSpaceEntity(id=int(knowledge_id))
            )
            if spaces:
                return spaces[0]
        # Try by name
        spaces = self.service._dao.get_knowledge_space(
            KnowledgeSpaceEntity(name=str(knowledge_id))
        )
        return spaces[0] if spaces else None

    def _build_git_knowledge(
        self,
        knowledge_id: str,
        repo_url: str,
        branch: str = "main",
        exclude_dirs: Optional[List[str]] = None,
        exclude_extensions: Optional[List[str]] = None,
        include_dirs: Optional[List[str]] = None,
        metadata: Optional[Dict] = None,
    ):
        """Build a GitRepoKnowledge instance."""
        from dbgpt_ext.rag.knowledge.git_repo import GitRepoKnowledge

        return GitRepoKnowledge(
            repo_url=repo_url,
            branch=branch,
            extra_skip_dirs=set(exclude_dirs) if exclude_dirs else None,
            extra_skip_extensions=set(exclude_extensions)
            if exclude_extensions
            else None,
            include_dirs=set(include_dirs) if include_dirs else None,
            metadata=metadata or {"knowledge_id": knowledge_id},
        )

    def _get_space_context(self, space) -> Dict:
        """Parse the knowledge space context JSON."""
        return json.loads(space.context) if space.context else {}

    def _set_sync_status(self, space, status: str, error: str = ""):
        """Update the sync_status in the knowledge space context."""
        context = self._get_space_context(space)
        context["sync_status"] = status
        if status == "RUNNING":
            context["sync_started_at"] = datetime.now().isoformat()
            context.pop("sync_error", None)
        elif status in ("FINISHED", "FAILED"):
            context["sync_finished_at"] = datetime.now().isoformat()
            if error:
                context["sync_error"] = error
            else:
                context.pop("sync_error", None)
        space.context = json.dumps(context, ensure_ascii=False)
        space.gmt_modified = datetime.now()
        self.service._dao.update_knowledge_space(space)

    # -------------------------------------------------------------------------
    # Public API — sync_repo (returns immediately, runs in background)
    # -------------------------------------------------------------------------

    async def sync_repo(
        self,
        knowledge_id: str,
        repo_url: str,
        branch: str = "main",
        exclude_dirs: Optional[List[str]] = None,
        exclude_extensions: Optional[List[str]] = None,
        include_dirs: Optional[List[str]] = None,
        build_graph: bool = False,
    ) -> Dict:
        """Start a full sync in the background.

        Validates the space, checks for concurrent syncs, then launches
        the actual sync as an asyncio background task.

        Returns:
            Dict with status="RUNNING" and message.
        """
        space = self._resolve_space(knowledge_id)
        if space is None:
            raise ValueError(f"Knowledge space {knowledge_id} not found")

        # Guard against concurrent syncs
        context = self._get_space_context(space)
        if context.get("sync_status") == "RUNNING":
            raise ValueError(
                f"Sync already in progress for {knowledge_id}. "
                f"Started at {context.get('sync_started_at', 'unknown')}"
            )

        # Mark as running
        self._set_sync_status(space, "RUNNING")

        # Re-resolve space after update (context changed)
        space = self._resolve_space(knowledge_id)

        # Launch background task
        asyncio.create_task(
            self._async_sync_repo(
                knowledge_id=knowledge_id,
                space=space,
                repo_url=repo_url,
                branch=branch,
                exclude_dirs=exclude_dirs,
                exclude_extensions=exclude_extensions,
                include_dirs=include_dirs,
                build_graph=build_graph,
            )
        )

        logger.info(f"Sync started in background for {repo_url} branch={branch}")
        return {
            "status": "RUNNING",
            "message": (
                "Sync started. Poll GET /{space_id}/git/sync-status for progress."
            ),
        }

    async def _async_sync_repo(
        self,
        knowledge_id: str,
        space,
        repo_url: str,
        branch: str = "main",
        exclude_dirs: Optional[List[str]] = None,
        exclude_extensions: Optional[List[str]] = None,
        include_dirs: Optional[List[str]] = None,
        build_graph: bool = False,
    ) -> Dict:
        """Background task: clone repo, scan files, index all.

        This is the actual sync logic, running as an asyncio task.
        """
        try:
            filters = {
                "exclude_dirs": exclude_dirs or [],
                "exclude_extensions": exclude_extensions or [],
                "include_dirs": include_dirs or [],
            }
            git_knowledge = self._build_git_knowledge(
                knowledge_id=knowledge_id,
                repo_url=repo_url,
                branch=branch,
                **filters,
            )

            # Clone and load documents
            logger.info(f"Starting full sync for {repo_url} branch={branch}")
            try:
                documents = git_knowledge.load()
            except Exception as e:
                logger.error(f"Failed to clone/load repo: {e}")
                raise

            head_commit = git_knowledge._head_commit
            md_count = sum(
                1 for d in documents if d.metadata.get("file_type") == "markdown"
            )
            code_count = sum(
                1 for d in documents if d.metadata.get("file_type") == "code"
            )
            logger.info(
                f"Loaded {len(documents)} files ({md_count} md, {code_count} code) "
                f"from {repo_url}, HEAD={head_commit}"
            )

            indexed_count, _ = await self._index_documents(
                space,
                repo_url,
                branch,
                documents,
                git_knowledge.excluded_links | git_knowledge.empty_paths,
            )
            stats = {
                "total_files": len(documents),
                "indexed": indexed_count,
                "skipped": len(documents) - indexed_count,
                "failed": 0,
            }

            # Build code graph if requested
            if build_graph and stats["indexed"] > 0:
                try:
                    await self._build_code_graph(
                        knowledge_id, documents, repo_url, space.name, branch=branch
                    )
                except Exception as e:
                    logger.warning(f"Code graph build failed: {e}")

            # Update space context with sync info
            self._update_space_context(
                space, repo_url, branch, head_commit, "full", filters
            )

            # Mark sync as finished
            self._set_sync_status(space, "FINISHED")

            logger.info(f"Full sync completed: {stats}")
            return {"status": "completed", "head_commit": head_commit, **stats}

        except Exception as e:
            # Mark sync as failed
            logger.error(f"Full sync failed: {e}")
            try:
                # Re-resolve space (may have stale reference)
                space = self._resolve_space(knowledge_id)
                if space:
                    self._set_sync_status(space, "FAILED", error=str(e))
            except Exception:
                logger.error(f"Failed to update sync status to FAILED: {e}")
            return {"status": "failed", "error": str(e)}

    async def _build_code_graph(
        self, knowledge_id, documents, repo_url, space_name, branch="main"
    ):
        """Build code graph from indexed documents."""
        try:
            from ..service.codegraph_build_service import build_code_graph_from_files

            files = []
            for doc in documents:
                file_type = doc.metadata.get("file_type", "")
                if file_type not in ("code", "markdown"):
                    continue
                files.append(
                    {
                        "path": doc.metadata.get("file_path", ""),
                        "content": doc.content,
                    }
                )
            if files:
                result = await build_code_graph_from_files(
                    knowledge_id=str(knowledge_id),
                    files=files,
                    repo_url=repo_url,
                    repo_name=space_name,
                    branch=branch,
                )
                if result:
                    logger.info(f"Code graph built: {result}")
        except Exception as e:
            logger.warning(f"Code graph build failed: {e}")

    # -------------------------------------------------------------------------
    # Public API — incremental_sync (returns immediately, runs in background)
    # -------------------------------------------------------------------------

    async def incremental_sync(
        self,
        knowledge_id: str,
        repo_url: str,
        branch: str = "main",
        last_commit: Optional[str] = None,
    ) -> Dict:
        """Start an incremental sync in the background.

        Returns:
            Dict with status="RUNNING" and message.
        """
        space = self._resolve_space(knowledge_id)
        if space is None:
            raise ValueError(f"Knowledge space {knowledge_id} not found")

        # Guard against concurrent syncs
        context = self._get_space_context(space)
        if context.get("sync_status") == "RUNNING":
            raise ValueError(
                f"Sync already in progress for {knowledge_id}. "
                f"Started at {context.get('sync_started_at', 'unknown')}"
            )

        # If no last_commit, fall back to full sync
        if not last_commit:
            last_commit = context.get("last_sync_commit")
        if not last_commit:
            logger.info("No last_commit found, falling back to full sync")
            return await self.sync_repo(
                knowledge_id=knowledge_id, repo_url=repo_url, branch=branch
            )

        # Mark as running
        self._set_sync_status(space, "RUNNING")

        # Re-resolve space after update
        space = self._resolve_space(knowledge_id)

        # Launch background task
        asyncio.create_task(
            self._async_incremental_sync(
                knowledge_id=knowledge_id,
                space=space,
                repo_url=repo_url,
                branch=branch,
                last_commit=last_commit,
            )
        )

        logger.info(
            f"Incremental sync started in background for {repo_url} "
            f"from {last_commit[:8]} to HEAD"
        )
        return {
            "status": "RUNNING",
            "message": (
                "Incremental sync started. Poll GET /{space_id}/git/sync-status "
                "for progress."
            ),
        }

    async def _async_incremental_sync(
        self,
        knowledge_id: str,
        space,
        repo_url: str,
        branch: str = "main",
        last_commit: Optional[str] = None,
    ) -> Dict:
        """Background task: incremental sync."""
        try:
            context = self._get_space_context(space)
            filters = {}
            if (
                context.get("git_repo_url") == repo_url
                and context.get("git_branch") == branch
            ):
                saved = context.get("git_index_filters") or {}
                for key in ("exclude_dirs", "exclude_extensions", "include_dirs"):
                    if saved.get(key):
                        filters[key] = saved[key]
            git_knowledge = self._build_git_knowledge(
                knowledge_id=knowledge_id, repo_url=repo_url, branch=branch, **filters
            )
            logger.info(
                f"Starting incremental sync for {repo_url} "
                f"from {last_commit[:8]} to HEAD"
            )
            try:
                diff_result = git_knowledge.load_incremental(last_commit)
            except Exception as e:
                logger.error(f"Incremental sync failed, falling back to full sync: {e}")
                diff_result = None

            if diff_result is None:
                return await self._async_sync_repo(
                    knowledge_id=knowledge_id,
                    space=space,
                    repo_url=repo_url,
                    branch=branch,
                    **filters,
                )

            # Abort before any deletion or checkpoint update. A full sync would
            # also skip unreadable files and lose the opportunity to retry them.
            if diff_result.get("unreadable"):
                raise RuntimeError(
                    f"Could not read {len(diff_result['unreadable'])} changed Git "
                    "file(s). Retry the incremental sync."
                )
            head_commit = diff_result["head_commit"]
            added = diff_result["added"]
            modified = diff_result["modified"]
            deleted = diff_result["deleted"]

            logger.info(
                f"Incremental diff: {len(added)} added, "
                f"{len(modified)} modified, {len(deleted)} deleted"
            )

            indexed_count, deleted_count = await self._index_documents(
                space, repo_url, branch, added + modified, set(deleted)
            )

            self._update_space_context(
                space, repo_url, branch, head_commit, "incremental", filters
            )

            # Mark sync as finished
            self._set_sync_status(space, "FINISHED")

            return {
                "status": "completed",
                "head_commit": head_commit,
                "added": len(added),
                "modified": len(modified),
                "deleted": deleted_count,
                "indexed": indexed_count,
            }

        except Exception as e:
            logger.error(f"Incremental sync failed: {e}")
            try:
                space = self._resolve_space(knowledge_id)
                if space:
                    self._set_sync_status(space, "FAILED", error=str(e))
            except Exception:
                logger.error(f"Failed to update sync status to FAILED: {e}")
            return {"status": "failed", "error": str(e)}

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    async def _index_documents(
        self,
        space: "KnowledgeSpaceEntity",
        repo_url: str,
        branch: str,
        documents: List[Document],
        removed: Set[str],
    ) -> tuple[int, int]:
        """Write replacements first and retire only confirmed, owned paths."""
        from dbgpt_ext.rag import ChunkParameters
        from dbgpt_ext.rag.knowledge.git_repo import GitRepoKnowledge

        connector = self.service.storage_manager.get_storage_connector(
            space.name, space.vector_type
        )
        domain = (space.domain_type or "git_repo").lower()
        index = DomainKnowledgeIndexFactory.create(
            "git_repo" if domain == "gitrepo" else domain
        )
        params = ChunkParameters(chunk_strategy="CHUNK_BY_MARKDOWN_HEADER")
        paths = {doc.metadata["file_path"] for doc in documents}
        indexed = self._indexed_documents(space.name, repo_url, branch, paths | removed)
        written = 0
        failures = 0
        for doc in documents:
            path = doc.metadata["file_path"]
            existing = indexed.get(path)
            # A retry can include both successful files and interrupted rows
            # from an earlier sync. Only completed versions are reusable.
            if (
                existing
                and existing.status == "FINISHED"
                and existing.content_hash
                and existing.content_hash == doc.metadata.get("content_hash")
            ):
                continue

            vector_ids: List[str] = []
            try:
                knowledge = GitRepoKnowledge(
                    repo_url=repo_url, branch=branch, metadata=doc.metadata
                )
                knowledge._load = lambda d=doc: [d]
                chunks = await index.extract(knowledge, params)
                chunks = await index.transform(chunks)
                await index.load(
                    chunks,
                    vector_store=connector,
                    max_chunks_once_load=self.service.config.max_chunks_once_load,
                    max_threads=self.service.config.max_threads,
                    written_vector_ids=vector_ids,
                )
                # A heading-only page can legitimately yield zero chunks.
                # A store can also skip failed chunks without raising.
                if (
                    len(vector_ids) != len(chunks)
                    or len(set(vector_ids)) != len(chunks)
                    or not all(vector_ids)
                ):
                    raise RuntimeError(
                        f"Indexed {len(vector_ids)} of {len(chunks)} chunks"
                    )
                self._save_document(space.name, repo_url, doc, chunks)
            except Exception:
                logger.exception("Failed to index Git document %s", path)
                failures += 1
                # Only undo IDs returned by this write, never infer IDs from
                # chunk positions or the previous version of the document.
                confirmed = [
                    value
                    for value in vector_ids
                    if isinstance(value, str) and value and "," not in value
                ]
                if confirmed:
                    connector.delete_by_ids(",".join(dict.fromkeys(confirmed)))
                continue

            if existing:
                self.service.delete_document(str(existing.id))
            written += 1

        if failures:
            raise RuntimeError(f"Failed to index {failures} Git file(s). Retry sync.")

        # Defer removals until all successors are durable. This also covers a
        # rename reported by Git as a separate deletion and addition.
        deleted = 0
        for path in sorted(removed - paths):
            if path in indexed:
                self.service.delete_document(str(indexed[path].id))
                deleted += 1
        return written, deleted

    def _save_document(
        self, space_name: str, repo_url: str, doc: Document, chunks: List[Chunk]
    ) -> None:
        """Persist the new version without disturbing the current document."""
        from ..models.chunk_db import DocumentChunkEntity
        from ..models.document_db import KnowledgeDocumentEntity

        name = doc.metadata.get("doc_name") or doc.metadata["file_path"]
        now = datetime.now()
        document = KnowledgeDocumentEntity(
            doc_name=name,
            doc_type=KnowledgeType.GIT_REPO.name,
            space=space_name,
            content=repo_url,
            status="FINISHED",
            summary=json.dumps(doc.metadata, ensure_ascii=False),
            chunk_size=len(chunks),
            result="success",
            gmt_created=now,
            gmt_modified=now,
        )
        rows = [
            DocumentChunkEntity(
                doc_name=name,
                doc_type=KnowledgeType.GIT_REPO.name,
                content=chunk.content,
                meta_info=json.dumps(chunk.metadata, ensure_ascii=False),
                gmt_created=now,
                gmt_modified=now,
            )
            for chunk in chunks
        ]
        self.service._document_dao.create_document_with_chunks(document, rows)

    def _indexed_documents(
        self, space_name: str, repo_url: str, branch: str, paths: Set[str]
    ) -> Dict[str, _IndexedDocument]:
        """Look up this batch once, matching ownership before replacing any rows."""
        from ..models.document_db import KnowledgeDocumentEntity

        query = KnowledgeDocumentEntity(
            space=space_name, doc_type=KnowledgeType.GIT_REPO.name
        )
        remaining = paths - {""}
        indexed = {}
        page, page_size = 1, 1000
        while remaining:
            docs = self.service._document_dao.get_knowledge_documents(
                query, page=page, page_size=page_size
            )
            for doc in docs:
                try:
                    meta = json.loads(doc.summary or "{}")
                except (json.JSONDecodeError, TypeError):
                    continue
                if not isinstance(meta, dict):
                    continue
                path = meta.get("file_path")
                if (
                    isinstance(path, str)
                    and path in remaining
                    and meta.get("repo_url") == repo_url
                    and meta.get("branch") == branch
                ):
                    indexed[path] = _IndexedDocument(
                        doc.id, meta.get("content_hash", ""), doc.status
                    )
                    remaining.remove(path)
            if len(docs) < page_size:
                break
            page += 1
        return indexed

    def _update_space_context(
        self,
        space,
        repo_url,
        branch,
        head_commit,
        sync_mode,
        filters: Dict[str, List[str]],
    ):
        """Update knowledge space context with sync information."""
        context = self._get_space_context(space)
        context["git_repo_url"] = repo_url
        context["git_branch"] = branch
        if any(filters.values()):
            context["git_index_filters"] = filters
        else:
            context.pop("git_index_filters", None)
        if head_commit:
            context["last_sync_commit"] = head_commit
            context["last_sync_time"] = datetime.now().isoformat()
        context["last_sync_mode"] = sync_mode
        space.context = json.dumps(context, ensure_ascii=False)
        space.gmt_modified = datetime.now()
        self.service._dao.update_knowledge_space(space)

    def get_index_status(self, knowledge_id: str) -> Dict:
        """Get the indexing status for a git repo knowledge space."""
        from ..models.document_db import KnowledgeDocumentEntity

        space = self._resolve_space(knowledge_id)
        if space is None:
            return {"status": "NOT_FOUND", "total_files": 0}

        docs = self.service._document_dao.get_knowledge_documents(
            KnowledgeDocumentEntity(
                space=space.name, doc_type=KnowledgeType.GIT_REPO.name
            ),
            page=1,
            page_size=100000,
        )
        status_counts = {"finished": 0, "running": 0, "failed": 0, "todo": 0}
        for doc in docs or []:
            status = (doc.status or "").upper()
            if status == "FINISHED":
                status_counts["finished"] += 1
            elif status == "RUNNING":
                status_counts["running"] += 1
            elif status == "FAILED":
                status_counts["failed"] += 1
            else:
                status_counts["todo"] += 1

        context = self._get_space_context(space)
        sync_status = context.get("sync_status", "")

        # Determine display status: space-level sync_status takes priority
        if sync_status == "RUNNING":
            display_status = "RUNNING"
        elif sync_status == "FAILED":
            display_status = "FAILED"
        elif status_counts["running"] > 0:
            display_status = "RUNNING"
        elif status_counts["failed"] > 0 and status_counts["finished"] == 0:
            display_status = "FAILED"
        elif docs:
            display_status = "FINISHED"
        else:
            display_status = "PENDING"

        return {
            "status": display_status,
            "total_files": len(docs or []),
            **status_counts,
            "last_sync_commit": context.get("last_sync_commit"),
            "last_sync_time": context.get("last_sync_time"),
            "last_sync_mode": context.get("last_sync_mode"),
            "repo_url": context.get("git_repo_url"),
            "branch": context.get("git_branch"),
            "sync_started_at": context.get("sync_started_at"),
            "sync_error": context.get("sync_error"),
        }
