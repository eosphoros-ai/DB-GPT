"""Regression tests for Git knowledge imports using local repositories."""

import errno
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from ..git_repo import GitRepoKnowledge


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path) -> None:
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "Update documentation")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    if not shutil.which("git"):
        pytest.skip("Git is required for repository imports")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "user.email", "test@example.org")
    (root / "README.md").write_text("Guide", encoding="utf-8")
    (root / "docs").mkdir()
    try:
        (root / "docs/guide.md").symlink_to("../README.md")
    except (OSError, NotImplementedError):
        pytest.skip("File symlinks are unavailable")
    return root


def test_full_sync_keeps_internal_aliases_and_skips_external_links(repo, tmp_path):
    outside = tmp_path / "outside.md"
    outside.write_text("Not repository content", encoding="utf-8")
    (repo / "outside.md").symlink_to(outside)
    (repo / "docs/indirect.md").symlink_to("../outside.md")
    (repo / "docs/copy.md").symlink_to("guide.md")
    (repo / "broken.md").symlink_to("missing.md")
    (repo / "loop.md").symlink_to("loop.md")
    (repo / "folder.md").symlink_to("docs", target_is_directory=True)
    _commit(repo)

    knowledge = GitRepoKnowledge(repo_url=repo.as_uri())
    documents = knowledge.load()

    assert knowledge.excluded_links == {
        "outside.md",
        os.path.join("docs", "indirect.md"),
        "broken.md",
        "loop.md",
        "folder.md",
    }
    assert {Path(d.metadata["file_path"]).as_posix(): d.content for d in documents} == {
        "README.md": "Guide",
        "docs/guide.md": "Guide",
        "docs/copy.md": "Guide",
    }


def test_sync_skips_a_file_replaced_between_validation_and_open(
    repo, tmp_path, monkeypatch
):
    (repo / "keep.py").write_text("value = 1", encoding="utf-8")
    _commit(repo)
    replacement = tmp_path / "replacement.md"
    replacement.write_text("Not repository content", encoding="utf-8")
    original_open = Path.open

    def open_replacement(path, *args, **kwargs):
        # Simulate opening a different file after checking the resolved target.
        if path.name == "README.md":
            path = replacement
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_replacement)
    documents = GitRepoKnowledge(repo_url=repo.as_uri()).load()

    assert [d.metadata["file_path"] for d in documents] == ["keep.py"]


def test_incremental_sync_checks_new_and_retargeted_links(repo, tmp_path):
    (repo / "old.py").write_text("old = True", encoding="utf-8")
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")

    outside = tmp_path / "outside.md"
    outside.write_text("Not repository content", encoding="utf-8")
    (repo / "docs/guide.md").unlink()
    (repo / "docs/guide.md").symlink_to(outside)
    (repo / "docs/other.md").symlink_to("guide.md")
    (repo / "old.py").unlink()
    (repo / "README.md").write_text("Updated", encoding="utf-8")
    (repo / "new.md").symlink_to("README.md")
    _commit(repo)

    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    assert changes["head_commit"] == _git(repo, "rev-parse", "HEAD")
    assert [(d.metadata["file_path"], d.content) for d in changes["added"]] == [
        ("new.md", "Updated")
    ]
    assert [d.metadata["file_path"] for d in changes["modified"]] == ["README.md"]
    assert set(changes["deleted"]) == {os.path.join("docs", "guide.md"), "old.py"}


@pytest.mark.parametrize("action", ["update", "delete", "empty", "restore", "rename"])
def test_incremental_revisits_only_aliases_of_changed_targets(repo, action):
    (repo / "docs/副本.md").symlink_to("guide.md")
    (repo / "other.md").write_text("Other", encoding="utf-8")
    (repo / "unrelated.md").symlink_to("other.md")
    target = repo / "README.md"
    if action == "restore":
        target.unlink()
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    if action == "delete":
        target.unlink()
    elif action == "rename":
        target.rename(repo / "renamed.md")
    else:
        target.write_text(" \n" if action == "empty" else "New", encoding="utf-8")
    _commit(repo)

    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    paths = {
        "README.md",
        os.path.join("docs", "guide.md"),
        os.path.join("docs", "副本.md"),
    }
    updated = changes["added"] + changes["modified"]
    assert not changes["unreadable"]
    if action in ("delete", "empty", "rename"):
        expected = ["renamed.md"] if action == "rename" else []
        assert [d.metadata["file_path"] for d in updated] == expected
        assert set(changes["deleted"]) == paths
    else:
        assert not changes["deleted"]
        assert len(updated) == len(paths)
        assert {d.metadata["file_path"]: d.content for d in updated} == {
            path: "New" for path in paths
        }


def test_incremental_revisits_aliases_when_intermediate_link_changes(repo):
    (repo / "copy.md").symlink_to("docs/guide.md")
    (repo / "other.md").write_text("Other", encoding="utf-8")
    (repo / "unrelated.md").symlink_to("other.md")
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    (repo / "docs/guide.md").unlink()
    (repo / "docs/guide.md").symlink_to("../other.md")
    _commit(repo)

    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    assert {d.metadata["file_path"]: d.content for d in changes["modified"]} == {
        os.path.join("docs", "guide.md"): "Other",
        "copy.md": "Other",
    }
    assert not changes["deleted"]


def test_incremental_link_through_directory_respects_filters_and_cycles(repo):
    (repo / "pages").mkdir()
    (repo / "jump").symlink_to("pages", target_is_directory=True)
    (repo / "alias.md").symlink_to("jump/page.md")
    (repo / "repeat.md").symlink_to("jump/../jump/page.md")
    (repo / "docs/filtered.md").symlink_to("../jump/page.md")
    (repo / "loop.md").symlink_to("loop.md")
    target = repo / "pages/page.md"
    target.write_text("Before", encoding="utf-8")
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    target.write_text("After", encoding="utf-8")
    _commit(repo)

    changes = GitRepoKnowledge(
        repo_url=repo.as_uri(), extra_skip_dirs={"docs"}
    ).load_incremental(previous)

    assert not changes["deleted"] and not changes["unreadable"]
    assert {d.metadata["file_path"]: d.content for d in changes["modified"]} == {
        os.path.join("pages", "page.md"): "After",
        "alias.md": "After",
        "repeat.md": "After",
    }


def test_incremental_retries_diff_if_link_inspection_fails(repo, monkeypatch):
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    (repo / "README.md").unlink()
    _commit(repo)

    def fail_readlink(path):
        raise PermissionError("Temporary read failure")

    monkeypatch.setattr(Path, "readlink", fail_readlink)
    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    assert changes["unreadable"] == ["README.md"]
    assert not changes["deleted"]


def test_incremental_retires_only_previous_paths_rejected_by_policy(repo):
    (repo / "keep.md").write_text("Keep me", encoding="utf-8")
    (repo / "旧文档.md").write_text("Previous content", encoding="utf-8")
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")

    (repo / "build").mkdir()
    (repo / "build/generated.md").write_text("Generated", encoding="utf-8")
    for name in ("docs/guide.md", "旧文档.md", "new.md"):
        link = repo / name
        link.unlink(missing_ok=True)
        link.symlink_to(os.path.relpath(repo / "build/generated.md", link.parent))
    _commit(repo)

    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    assert set(changes["deleted"]) == {os.path.join("docs", "guide.md"), "旧文档.md"}
    assert not changes["added"] and not changes["modified"]


def test_incremental_does_not_delete_on_read_error(repo, monkeypatch):
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    (repo / "README.md").write_text("Updated", encoding="utf-8")
    _commit(repo)
    original_open = Path.open

    def fail_read(path, *args, **kwargs):
        if path.name == "README.md":
            raise PermissionError("Temporary read failure")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_read)
    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)
    assert changes["deleted"] == []
    assert set(changes["unreadable"]) == {"README.md", os.path.join("docs", "guide.md")}


def test_incremental_retires_only_files_confirmed_empty(repo):
    for name in ("blank.md", "empty.py", "invalid.md", "mixed.md"):
        (repo / name).write_text("Original", encoding="utf-8")
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    (repo / "blank.md").write_bytes(b" \t\r\n")
    (repo / "empty.py").write_bytes(b"")
    (repo / "invalid.md").write_bytes(b"\xff\n")
    (repo / "mixed.md").write_bytes(b"Readable\xff")
    (repo / "new.md").write_bytes(b"")
    _commit(repo)

    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    assert set(changes["deleted"]) == {"blank.md", "empty.py"}
    assert changes["unreadable"] == ["invalid.md"]
    assert [doc.content for doc in changes["modified"]] == ["Readable"]
    assert changes["added"] == []


def test_incremental_keeps_valid_retarget_and_renamed_document(repo):
    (repo / "before.md").write_text("Other guide", encoding="utf-8")
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    (repo / "before.md").rename(repo / "after.md")
    (repo / "docs/guide.md").unlink()
    (repo / "docs/guide.md").symlink_to("../after.md")
    _commit(repo)

    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    assert changes["deleted"] == ["before.md"]
    updated = changes["added"] + changes["modified"]
    assert {d.metadata["file_path"]: d.content for d in updated} == {
        "after.md": "Other guide",
        os.path.join("docs", "guide.md"): "Other guide",
    }


def test_incremental_reports_removals_even_after_filters_change(repo):
    drafts = repo / "drafts"
    drafts.mkdir()
    for name in ("removed", "moved", "kept"):
        (drafts / f"{name}.md").write_text(name, encoding="utf-8")
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    (drafts / "removed.md").unlink()
    (drafts / "moved.md").rename(repo / "published.md")
    (drafts / "kept.md").write_text("Changed", encoding="utf-8")
    _commit(repo)

    changes = GitRepoKnowledge(
        repo_url=repo.as_uri(), extra_skip_dirs={"drafts"}
    ).load_incremental(previous)

    assert set(changes["deleted"]) == {
        os.path.join("drafts", "removed.md"),
        os.path.join("drafts", "moved.md"),
    }
    updated = changes["added"] + changes["modified"]
    assert [d.metadata["file_path"] for d in updated] == ["published.md"]


def test_incremental_cycle_does_not_block_other_updates(repo, monkeypatch):
    _commit(repo)
    previous = _git(repo, "rev-parse", "HEAD")
    (repo / "docs/guide.md").unlink()
    (repo / "docs/guide.md").symlink_to("guide.md")
    (repo / "README.md").write_text("Updated", encoding="utf-8")
    _commit(repo)
    resolve = Path.resolve

    def resolve_strict(path, strict=False):
        if strict and path.name == "guide.md":
            # Python 3.13+ reports ELOOP instead of RuntimeError.
            raise OSError(errno.ELOOP, "Too many levels of symbolic links")
        return resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve_strict)
    changes = GitRepoKnowledge(repo_url=repo.as_uri()).load_incremental(previous)

    assert changes["unreadable"] == []
    assert changes["deleted"] == [os.path.join("docs", "guide.md")]
    assert [doc.content for doc in changes["modified"]] == ["Updated"]


def test_internal_links_respect_index_filters(repo):
    for target in (
        ".hidden.md",
        ".hidden/config.json",
        "node_modules/library.js",
        "private/page.md",
        "excluded.py",
        "data.bin",
    ):
        path = repo / "docs" / target
        path.parent.mkdir(exist_ok=True)
        path.write_text("Excluded", encoding="utf-8")
        (repo / "docs" / f"alias-{path.name}.md").symlink_to(target)
    (repo / "docs/page.md").write_text("Visible", encoding="utf-8")
    (repo / "docs/alias.md").symlink_to("page.md")
    (repo / "docs/hidden.py").symlink_to("page.md")
    _commit(repo)

    documents = GitRepoKnowledge(
        repo_url=repo.as_uri(),
        include_dirs={"docs"},
        extra_skip_dirs={"private"},
        extra_skip_extensions={".py"},
    ).load()

    assert {d.metadata["file_path"] for d in documents} == {
        os.path.join("docs", "page.md"),
        os.path.join("docs", "alias.md"),
    }
