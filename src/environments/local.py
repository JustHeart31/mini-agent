import locale
import os
import platform
import signal
import subprocess
from typing import Any

from pydantic import BaseModel

from src.exceptions import Submitted
from src.utils.serialize import recursive_merge


class LocalEnvironmentConfig(BaseModel):
    """本地执行环境的配置项"""

    cwd: str = ""
    env: dict[str, str] = {}
    timeout: int = 30


class LocalEnvironment:
    """在本地机器上以无状态的方式执行bash命令的环境实现"""

    def __init__(self, *, config_class: type = LocalEnvironmentConfig, **kwargs):
        self.config = config_class(**kwargs)

    def execute(
        self, action: dict, cwd: str = "", *, timeout: int | None = None
    ) -> dict[str, Any]:
        """执行一条动作命令，返回标准格式的执行结果字典"""
        command = action.get("command", "")
        cwd = cwd or self.config.cwd or os.getcwd()
        try:
            result = _run(
                command,
                cwd,
                os.environ | self.config.env,
                timeout or self.config.timeout,
            )
            output = {
                "output": result.stdout,
                "returncode": result.returncode,
                "exception_info": "",
            }
        except Exception as e:
            raw_output = getattr(e, "output", None)
            raw_output = (
                raw_output.decode(_get_shell_encoding(), errors="replace")
                if isinstance(raw_output, bytes)
                else (raw_output or "")
            )
            output = {
                "output": raw_output,
                "returncode": -1,
                "exception_info": f"An error occurred while executing the command: {e}",
                "extra": {
                    "exception_type": type(e).__name__,
                    "exception": str(e),
                },
            }
        self._check_finished(output)
        return output

    def _check_finished(self, output: dict) -> None:
        """检查命令输出是否包含约定好的任务提交信号，若是则抛出 Submitted 异常。"""
        lines = output.get("output", "").lstrip().splitlines(keepends=True)
        if (
            lines
            and lines[0].strip() == "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
            and output["returncode"] == 0
        ):
            submission = "".join(lines[1:])
            raise Submitted(
                {
                    "role": "exit",
                    "content": submission,
                    "extra": {"exit_status": "Submitted", "submission": submission},
                }
            )

    def get_template_vars(self, **kwargs) -> dict[str, Any]:
        """暴露配置、操作系统信息与环境变量给 Jinja2 模板。"""
        return recursive_merge(
            self.config.model_dump(), platform.uname()._asdict(), os.environ, kwargs
        )

    def serialize(self) -> dict:
        """序列化环境配置，供轨迹 JSON 落盘使用。"""
        return {
            "info": {
                "config": {
                    "environment": self.config.model_dump(mode="json"),
                    "environment_type": f"{self.__class__.__module__}.{self.__class__.__name__}",
                }
            }
        }


def _get_shell_encoding() -> str:
    """Linux/macOS 用 utf-8；Windows cmd 用系统默认编码（中文 Windows 通常是 gbk）。"""
    return "utf-8" if os.name == "posix" else locale.getpreferredencoding(False)


def _run(
    command: str, cwd: str, env: dict[str, str], timeout: int
) -> subprocess.CompletedProcess[str]:
    """类似 subprocess.run，但在超时时会杀死整个进程组，防止产生孤儿进程。"""
    process = subprocess.Popen(
        command,
        shell=True,
        text=True,
        cwd=cwd,
        env=env,
        encoding=_get_shell_encoding(),
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=os.name == "posix",
    )
    try:
        stdout, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL) if os.name == "posix" else process.kill()
        stdout, _ = process.communicate()
        raise subprocess.TimeoutExpired(command, timeout, output=stdout)
    return subprocess.CompletedProcess(command, process.returncode, stdout=stdout)
