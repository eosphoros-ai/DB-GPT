"""
基于 Floo 云沙箱的代码执行环境，支持多语言和状态保持，所有 Floo 操作均异步化。
"""

import asyncio
import base64
import os
import posixpath
import time
from dataclasses import replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Dict, List, Optional

try:
    import floo_sandbox
except ImportError:
    floo_sandbox = None

from ..config import LANGUAGE_IMAGES, get_command_by_language
from ..display_layer.display_layer import DisplayResult
from .base import (
    ExecutionResult,
    ExecutionStatus,
    SandboxRuntime,
    SandboxSession,
    SessionConfig,
)

# 所有 DB-GPT 会话沙箱归属同一个 Floo 应用，可用环境变量覆盖。
FLOO_APP_NAME = os.getenv("FLOO_APP_NAME", "dbgpt-sandbox")
# 沙箱最长存活时间（秒）。会话空闲清理仍由 cleanup_expired_sessions 负责。
SANDBOX_TIMEOUT_SECONDS = 3600


class FlooSandboxSession(SandboxSession):
    """异步 Floo 云沙箱会话实现"""

    def __init__(self, session_id: str, config: SessionConfig, app):
        # Floo 沙箱是 Linux 环境，无法使用 Windows 盘符路径。宿主机路径仅用于
        # 文件同步 IO，沙箱内路径与环境变量统一转换为 POSIX 形式。
        environment = {
            key: self._sandbox_path(value)
            for key, value in config.environment_vars.items()
        }
        config = replace(
            config,
            working_dir=self._sandbox_path(config.working_dir),
            environment_vars=environment,
        )
        super().__init__(session_id, config)
        self._app = app
        self.sandbox = None
        self.image_name = config.image or self._get_image_name(config.language)

    @staticmethod
    def _sandbox_path(path: str) -> str:
        """保留 POSIX 路径；Windows 盘符/UNC 路径确定性映射到 /workspace/host。"""
        windows = PureWindowsPath(path)
        if not windows.drive or not windows.is_absolute():
            return path
        drive = windows.drive.rstrip(":").replace("\\", "/").strip("/")
        return str(PurePosixPath("/workspace/host", drive, *windows.parts[1:]))

    def _get_image_name(self, language: str) -> str:
        return LANGUAGE_IMAGES.get(language, "python:3.11-slim")

    async def start(self) -> bool:
        """创建 Floo 沙箱"""
        try:
            self.sandbox = await asyncio.to_thread(self._create_sandbox)
            self._is_active = True

            await self._setup_environment()
            if self.config.host_working_dir:
                # 与 Docker 运行时一致：显式同步工作区与输入文件，
                # 不挂载宿主机目录。
                for path in dict.fromkeys(
                    [self.config.host_working_dir, *self.config.input_files]
                ):
                    await asyncio.to_thread(self._upload_path, path)
            return True
        except Exception as e:
            print(f"启动 Floo 沙箱失败: {e}")
            return False

    def _create_sandbox(self):
        return floo_sandbox.Sandbox.create(
            app=self._app,
            image=floo_sandbox.Image.from_registry(self.image_name),
            env=self.config.environment_vars,
            timeout=SANDBOX_TIMEOUT_SECONDS,
            workdir=self.config.working_dir,
            cpu=self.config.max_cpus,
            memory=self.config.max_memory // (1024 * 1024),
            block_network=self.config.network_disabled,
        )

    async def _setup_environment(self):
        """设置执行环境"""
        if not self.sandbox:
            return

        await asyncio.to_thread(
            self.sandbox.filesystem.make_directory, self.config.working_dir
        )

    async def stop(self) -> bool:
        """终止并删除 Floo 沙箱"""
        try:
            if self.sandbox:
                await asyncio.to_thread(self.sandbox.terminate)
                self.sandbox = None
            self._is_active = False
            return True
        except Exception as e:
            print(f"停止 Floo 沙箱失败: {e}")
            return False

    def _upload_path(self, path: str) -> None:
        """复制显式输入到沙箱，保留工具代码使用的路径。"""
        source = Path(path).absolute()
        if not source.exists():
            raise FileNotFoundError(source)
        if source.is_symlink():
            raise ValueError(f"Sandbox input must not be a symlink: {source}")
        remote = self._sandbox_path(str(source))
        filesystem = self.sandbox.filesystem
        if source.is_file():
            filesystem.make_directory(str(PurePosixPath(remote).parent))
            filesystem.copy_from_local(str(source), remote)
            return
        for local_file in sorted(p for p in source.rglob("*") if p.is_file()):
            target = str(
                PurePosixPath(remote)
                / local_file.relative_to(source).as_posix()
            )
            filesystem.make_directory(str(PurePosixPath(target).parent))
            filesystem.copy_from_local(str(local_file), target)

    async def collect_artifacts(self) -> None:
        """将沙箱工作区文件同步回宿主机工作目录。"""
        if self.config.host_working_dir and self.sandbox:
            await asyncio.to_thread(self._collect_artifacts)

    def _collect_artifacts(self) -> None:
        destination = Path(self.config.host_working_dir).resolve()
        filesystem = self.sandbox.filesystem
        pending = [self.config.working_dir]
        while pending:
            current = pending.pop()
            for entry in filesystem.list_files(current):
                if entry.is_dir():
                    pending.append(entry.path)
                    continue
                if not entry.is_file():
                    continue
                if PurePosixPath(entry.path).name.startswith(
                    f"{self.session_id}_"
                ):
                    continue
                relative = posixpath.relpath(entry.path, self.config.working_dir)
                if relative.startswith(".."):
                    raise ValueError("Sandbox artifact escapes workspace")
                target = destination / Path(PurePosixPath(relative).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                filesystem.copy_to_local(entry.path, str(target))

    def _run_command(self, command: str):
        """在沙箱内同步执行命令，返回 (exit_code, stdout, stderr)。"""
        process = self.sandbox.exec(
            "bash",
            "-c",
            command,
            workdir=self.config.working_dir,
            timeout=self.config.timeout,
        )
        output = process.stdout.read()
        error = process.stderr.read()
        exit_code = process.wait()
        return exit_code, output, error

    async def install_dependencies(self, dependencies: List[str]) -> ExecutionResult:
        """在沙箱内安装依赖，支持 python/npm。"""
        if not self.sandbox or not self._is_active:
            return ExecutionResult(
                status=ExecutionStatus.ERROR, error="沙箱未启动或已停止", exit_code=-1
            )
        if not dependencies:
            return ExecutionResult(
                status=ExecutionStatus.SUCCESS, output="无依赖需要安装", exit_code=0
            )

        try:
            outputs = []
            errors = []
            exit_code = 0

            if self.config.language.startswith("python"):
                commands = [
                    f"pip install --no-input --disable-pip-version-check {dep}"
                    for dep in dependencies
                ]
                labels = [f"pip install {dep} 失败" for dep in dependencies]
                done = [f"installed: {dep}" for dep in dependencies]
            elif self.config.language.startswith("javascript"):
                dep_str = " ".join(dependencies)
                commands = [f"npm install {dep_str}"]
                labels = ["npm install 失败"]
                done = [f"installed: {dep_str}"]
            else:
                return ExecutionResult(
                    status=ExecutionStatus.ERROR,
                    error=f"不支持的依赖安装语言: {self.config.language}",
                    exit_code=1,
                )

            for command, label, installed in zip(commands, labels, done):
                exit_code, _output, _error = await asyncio.to_thread(
                    self._run_command, command
                )
                if exit_code != 0:
                    errors.append(label)
                    break
                outputs.append(installed)

            if errors:
                return ExecutionResult(
                    status=ExecutionStatus.ERROR,
                    output="\n".join(outputs),
                    error="\n".join(errors),
                    exit_code=exit_code,
                )
            return ExecutionResult(
                status=ExecutionStatus.SUCCESS,
                output="\n".join(outputs) or "安装完成",
                exit_code=0,
            )
        except Exception as e:
            return ExecutionResult(
                status=ExecutionStatus.ERROR, error=f"依赖安装异常: {e}", exit_code=1
            )

    async def execute(self, code: str, shell=False) -> DisplayResult:
        """在事件循环外执行代码，超时或取消时终止沙箱。"""
        if not self.sandbox or not self._is_active:
            return DisplayResult(
                status="error",
                output="",
                error="沙箱未启动或已停止",
                execution_time=0,
                exit_code=-1,
            )

        self.update_last_accessed()
        start_time = time.time()
        code_file = None
        try:
            if shell:
                command = code
            else:
                code_file = await asyncio.to_thread(self._create_code_file, code)
                command = self._get_exec_command(code_file)
            exit_code, output, error = await asyncio.wait_for(
                asyncio.to_thread(self._run_command, command),
                timeout=self.config.timeout + 5,
            )
            return DisplayResult(
                status="success" if exit_code == 0 else "error",
                output=output or "",
                error=error or "",
                execution_time=time.time() - start_time,
                exit_code=exit_code,
            )
        except asyncio.TimeoutError:
            await self._kill_running_code()
            return DisplayResult(
                status="timeout",
                output="",
                error=f"Execution timed out ({self.config.timeout}s limit)",
                execution_time=time.time() - start_time,
                exit_code=-1,
            )
        except asyncio.CancelledError:
            await self._kill_running_code()
            raise
        except Exception as exc:
            return DisplayResult(
                status="error",
                output="",
                error=f"执行失败: {exc}",
                execution_time=time.time() - start_time,
                exit_code=-1,
            )
        finally:
            if code_file and self._is_active and self.sandbox:
                try:
                    await asyncio.to_thread(
                        self.sandbox.filesystem.remove,
                        posixpath.join(self.config.working_dir, code_file),
                    )
                except Exception:
                    pass

    async def _kill_running_code(self) -> None:
        try:
            if self.sandbox:
                await asyncio.to_thread(self.sandbox.terminate)
        finally:
            self._is_active = False

    @staticmethod
    def _is_inside(root: str, path: str) -> bool:
        """Return True if ``path`` is strictly below the ``root`` directory."""
        return path.startswith(root.rstrip("/") + "/")

    def _workspace_file_path(self, filename: str) -> Optional[str]:
        """将 ``filename`` 拼接到工作目录，逃逸时返回 None。"""
        root = posixpath.normpath(self.config.working_dir)
        candidate = posixpath.normpath(posixpath.join(root, filename))
        return candidate if self._is_inside(root, candidate) else None

    @staticmethod
    def _file_error(message: str) -> DisplayResult:
        """构造 ``get_file_content`` 返回的错误结果。"""
        return DisplayResult(
            status="error",
            output="",
            error=message,
            execution_time=0,
            exit_code=-1,
        )

    async def get_file_content(self, filename: str) -> Optional[DisplayResult]:
        """从沙箱内获取文件内容"""
        if not self.sandbox or not self._is_active:
            return None

        file_path = self._workspace_file_path(filename)
        if file_path is None:
            return self._file_error(
                f"File is outside the sandbox working directory: {filename}"
            )

        try:
            content_bytes = await asyncio.to_thread(
                self.sandbox.filesystem.read_bytes, file_path
            )
            # 统一转成 base64 字符串
            file_content = base64.b64encode(content_bytes).decode("utf-8")
            return DisplayResult(
                status="success",
                output=file_content,
                error="",
                execution_time=0,
                exit_code=0,
                files=[filename],
            )
        except Exception as e:
            return DisplayResult(
                status="error",
                output="",
                error=f"获取文件失败: {str(e)}",
                execution_time=0,
                exit_code=-1,
            )

    def _create_code_file(self, code: str) -> str:
        extensions = {
            "python": ".py",
            "bash": ".sh",
            "javascript": ".js",
            "java": ".java",
            "cpp": ".cpp",
            "go": ".go",
            "rust": ".rs",
            "python-vnc": ".py",
        }
        ext = extensions.get(self.config.language, ".txt")
        timestamp = int(time.time() * 1000)
        filename = f"{self.session_id}_{timestamp}{ext}"
        self.sandbox.filesystem.write_text(
            code, posixpath.join(self.config.working_dir, filename)
        )
        return filename

    def _get_exec_command(self, filename: str) -> str:
        return get_command_by_language(self.config.language, filename)

    async def get_status(self) -> Dict[str, Any]:
        """获取沙箱状态"""
        if not self.sandbox:
            return {"status": "stopped"}

        sandbox_id = self.sandbox.object_id
        if callable(sandbox_id):
            sandbox_id = sandbox_id()
        return {
            "status": "running" if self._is_active else "stopped",
            "created_at": self.created_at,
            "last_accessed": self.last_accessed,
            "sandbox_id": sandbox_id,
        }


class FlooRuntime(SandboxRuntime):
    """异步 Floo 云沙箱运行时管理"""

    def __init__(self, runtime_id: str = "floo"):
        super().__init__(runtime_id)
        if floo_sandbox is None:
            raise ImportError(
                "The Floo Python SDK is not installed: pip install floo-sandbox"
            )
        if not os.getenv("FLOO_API_KEY"):
            raise RuntimeError(
                "FLOO_API_KEY is not set; Floo sandboxes need a Floo API key"
            )
        # lookup 同时验证凭证可用，失败时直接抛错（与 Docker ping 的语义一致）。
        self.app = floo_sandbox.App.lookup(FLOO_APP_NAME, create_if_missing=True)
        self.supported_languages = list(LANGUAGE_IMAGES.keys())

    async def create_session(
        self, session_id: str, config: SessionConfig
    ) -> SandboxSession:
        if session_id in self.sessions:
            raise ValueError(f"会话 {session_id} 已存在")

        session = FlooSandboxSession(session_id, config, self.app)

        try:
            if not await session.start():
                raise RuntimeError(f"启动会话 {session_id} 失败")
            self.sessions[session_id] = session
            return session
        except BaseException:
            await session.stop()
            raise

    async def destroy_session(self, session_id: str) -> bool:
        if session_id not in self.sessions:
            return False

        session = self.sessions[session_id]
        success = await session.stop()
        del self.sessions[session_id]

        return success

    async def list_sessions(self) -> List[str]:
        return list(self.sessions.keys())

    async def get_session(self, session_id: str) -> Optional[SandboxSession]:
        return self.sessions.get(session_id)

    async def cleanup_expired_sessions(self, max_idle_time: int = 3600) -> int:
        current_time = time.time()
        expired_sessions = [
            sid
            for sid, sess in self.sessions.items()
            if current_time - sess.last_accessed > max_idle_time
        ]

        cleanup_count = 0
        for sid in expired_sessions:
            if await self.destroy_session(sid):
                cleanup_count += 1
        return cleanup_count

    async def health_check(self) -> Dict[str, Any]:
        try:
            app_name = self.app.name
            if callable(app_name):
                app_name = app_name()
            return {
                "status": "healthy",
                "app": app_name,
                "active_sessions": len(self.sessions),
                "supported_languages": self.supported_languages,
            }
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}

    def supports_language(self, language: str) -> bool:
        return language.lower() in self.supported_languages
