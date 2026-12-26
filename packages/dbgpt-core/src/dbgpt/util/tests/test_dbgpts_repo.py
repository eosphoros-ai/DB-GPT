import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from dbgpt.util.dbgpts import repo as repo_module


@pytest.fixture
def package_path(tmp_path):
    """A source package directory, as copied from a dbgpts repo."""
    src = tmp_path / "src" / "hello_world"
    src.mkdir(parents=True)
    (src / "pyproject.toml").write_text("[project]\nname = 'hello-world'\n")
    return src


@pytest.fixture
def install_root(tmp_path, monkeypatch):
    """Point the installer at a temporary DBGPTS_HOME."""
    root = tmp_path / "packages"
    root.mkdir()
    monkeypatch.setattr(repo_module, "INSTALL_DIR", root)
    return root


@pytest.fixture
def repo_home(tmp_path, monkeypatch):
    root = tmp_path / "repos"
    root.mkdir()
    monkeypatch.setattr(repo_module, "DBGPTS_REPO_HOME", root)
    return root


@pytest.mark.parametrize("local_link", [False, True])
def test_resolve_install_source_custom_repo(repo_home, tmp_path, local_link):
    repo = "team/custom"
    assert repo not in repo_module.list_repos()
    root = tmp_path / "local" if local_link else repo_home / repo
    source = root / "agents" / "Sales-agent_v1.2"
    source.mkdir(parents=True)
    (source / "dbgpts.toml").touch()
    if local_link:
        repo_module.add_repo(repo, str(root))

    resolved = repo_module.resolve_install_source(repo, "agents", source.name)
    assert resolved == source.resolve()


@pytest.mark.parametrize(
    "repo, package_type, name, reason",
    [
        ("../other", "agents", "demo", "repository"),
        ("eosphoros/dbgpts", "../agents", "demo", "package type"),
        ("eosphoros/dbgpts", "agents", "../demo", "package name"),
        ("eosphoros/dbgpts", "agents", r"group\demo", "package name"),
        ("eosphoros/dbgpts", "agents", None, "package name"),
        ("eosphoros/dbgpts", "agents", "demo", "metadata"),
    ],
)
def test_resolve_install_source_rejects_invalid_selection(
    repo_home, repo, package_type, name, reason
):
    (repo_home / "eosphoros/dbgpts/agents/demo").mkdir(parents=True)
    with pytest.raises(ValueError, match=reason):
        repo_module.resolve_install_source(repo, package_type, name)


@pytest.mark.parametrize(
    "linked",
    [
        "team",
        "team/custom/agents",
        "team/custom/agents/demo",
        "team/custom/agents/demo/dbgpts.toml",
        "team/custom/agents/demo/lib/data",
    ],
)
def test_resolve_install_source_rejects_symlinks(repo_home, tmp_path, linked):
    source = repo_home / "team/custom/agents/demo"
    (source / "lib").mkdir(parents=True)
    (source / "dbgpts.toml").touch()
    (source / "lib/data").touch()
    link = repo_home / linked
    target = link.rename(tmp_path / "outside")
    link.symlink_to(target, target_is_directory=target.is_dir())

    with pytest.raises(ValueError):
        repo_module.resolve_install_source("team/custom", "agents", "demo")


def test_inner_copy_and_install_rejects_linked_target(install_root, package_path):
    (install_root / "demo").symlink_to(package_path, target_is_directory=True)
    with pytest.raises(ValueError, match="Invalid install directory"):
        repo_module.inner_copy_and_install("team/custom", "demo", package_path)


def test_install_rejects_link_added_after_resolution(
    repo_home, install_root, tmp_path, monkeypatch
):
    source = repo_home / "team/custom/agents/demo"
    source.mkdir(parents=True)
    (source / "dbgpts.toml").touch()
    resolved = repo_module.resolve_install_source("team/custom", "agents", "demo")
    outside = tmp_path / "outside"
    outside.write_text("data")
    (source / "data").symlink_to(outside)
    build = Mock()
    monkeypatch.setattr(repo_module, "_build_package", build)

    with pytest.raises(ValueError, match="Symlinks"):
        repo_module.inner_copy_and_install("team/custom", "demo", resolved)

    build.assert_not_called()
    assert not (install_root / "demo").exists()
    assert outside.read_text() == "data"


def test_inner_copy_and_install_raises_when_build_fails(
    package_path, install_root, monkeypatch
):
    """A failed build must abort the install, not be reported as success.

    _build_package returns (ok, error); assigning the whole tuple made the
    guard test a non-empty tuple, which is always truthy.
    """
    monkeypatch.setattr(
        repo_module, "_build_package", lambda *a, **kw: (False, "build blew up")
    )

    with pytest.raises(ValueError, match="build blew up"):
        repo_module.inner_copy_and_install(
            "eosphoros/dbgpts", "hello_world", package_path
        )

    assert not (install_root / "hello_world" / "install_metadata.toml").exists()


def test_inner_copy_and_install_raises_when_wheel_install_fails(
    package_path, install_root, monkeypatch
):
    """Same for a failed wheel install."""

    def fake_build(install_path: Path, *a, **kw):
        dist = install_path / "dist"
        dist.mkdir(parents=True, exist_ok=True)
        (dist / "hello_world-0.1.0-py3-none-any.whl").write_bytes(b"")
        return True, ""

    monkeypatch.setattr(repo_module, "_build_package", fake_build)
    monkeypatch.setattr(
        repo_module, "_install_wheel", lambda *a, **kw: (False, "not a zip file")
    )

    with pytest.raises(ValueError, match="not a zip file"):
        repo_module.inner_copy_and_install(
            "eosphoros/dbgpts", "hello_world", package_path
        )

    assert not (install_root / "hello_world" / "install_metadata.toml").exists()


def test_build_uses_package_directory_without_changing_server_cwd(
    package_path, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(repo_module, "_is_module_installed", lambda name: False)
    (package_path / "setup.py").write_text(
        "from pathlib import Path\nPath('built').touch()\n"
    )

    assert repo_module._build_package(package_path, is_poetry=False) == (True, "")
    assert (package_path / "built").is_file()
    assert Path.cwd() == tmp_path.resolve()


@pytest.fixture
def run_pip(monkeypatch):
    run = Mock()
    monkeypatch.setattr(repo_module.subprocess, "run", run)
    return run


def test_inner_uninstall_removes_only_named_package(install_root, run_pip):
    name = "Sales-agent_v1.2"
    target = install_root / name
    target.mkdir()
    (target / "data").write_text("package data")
    sibling = install_root / "other-agent"
    sibling.mkdir()
    (sibling / "data").write_text("keep")
    cwd = Path.cwd()

    repo_module.inner_uninstall(name)

    run_pip.assert_called_once_with(
        ["pip", "uninstall", name, "-y"], cwd=target.resolve(), check=True
    )
    assert Path.cwd() == cwd
    assert not target.exists()
    assert (sibling / "data").read_text() == "keep"


@pytest.mark.parametrize(
    "name", ["", ".", "..", "/pkg", "group/pkg", r"group\pkg", "-pkg"]
)
def test_inner_uninstall_rejects_invalid_name(install_root, name, run_pip, monkeypatch):
    remove_tree = Mock()
    monkeypatch.setattr(repo_module.shutil, "rmtree", remove_tree)

    with pytest.raises(ValueError, match="Invalid dbgpts package name"):
        repo_module.inner_uninstall(name)

    run_pip.assert_not_called()
    remove_tree.assert_not_called()


@pytest.mark.parametrize("in_install_root", [True, False])
def test_inner_uninstall_rejects_linked_directory(
    install_root, tmp_path, run_pip, in_install_root
):
    real_dir = (install_root if in_install_root else tmp_path) / "real-package"
    real_dir.mkdir()
    link = install_root / "linked-package"
    link.symlink_to(real_dir, target_is_directory=True)

    with pytest.raises(ValueError, match="Invalid install directory"):
        repo_module.inner_uninstall(link.name)

    run_pip.assert_not_called()
    assert link.is_symlink()
    assert real_dir.is_dir()


def test_inner_uninstall_missing_directory_skips_pip(install_root, run_pip):
    repo_module.inner_uninstall("missing-package")
    run_pip.assert_not_called()


def test_inner_uninstall_can_retry_after_pip_fails(install_root, run_pip):
    target = install_root / "demo"
    target.mkdir()
    (target / "data").write_text("package data")
    run_pip.side_effect = subprocess.CalledProcessError(1, "pip")

    with pytest.raises(subprocess.CalledProcessError):
        repo_module.inner_uninstall(target.name)
    assert (target / "data").read_text() == "package data"

    run_pip.side_effect = None
    repo_module.inner_uninstall(target.name)
    assert not target.exists()
