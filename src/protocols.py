from pathlib import Path
from typing import Any, Protocol


class Model(Protocol):
    """语言模型层协议：封装 LLM 调用、动作解析和观察结果格式化"""

    config: Any

    # 发请求给 LLM，返回标准 assistant 消息（附带 extra["actions"]）
    def query(self, messages: list[dict[str, Any]], **kwargs) -> dict: ...

    # 生成一条标准消息字典（system / user / exit 等）。
    def format_message(self, **kwargs) -> dict: ...

    # 把环境执行返回的 outputs 列表渲染成 tool（或 user）消息发回给 LLM。
    def format_observation_messages(
        self, message: dict, outputs: list[dict], template_vars: dict | None = None
    ) -> list[dict]: ...

    # 返回模型配置字典，供 Jinja2 渲染 Prompt。
    def get_template_vars(self, **kwargs) -> dict[str, Any]: ...

    # 序列化自身配置，写入最终的轨迹 JSON。
    def serialize(self) -> dict: ...


class Environment(Protocol):
    """执行环境层协议：在本地或容器沙箱中执行单个动作"""

    config: Any

    # 执行一条命令，返回 {"output": ..., "returncode": ..., "exception_info": ...}。
    def execute(self, action: dict, cwd: str = "") -> dict[str, Any]: ...

    # 返回操作系统、环境变量、当前目录等信息，供 Prompt 使用。
    def get_template_vars(self, **kwargs) -> dict[str, Any]: ...

    # 序列化环境配置。
    def serialize(self) -> dict: ...


class Agent(Protocol):
    """Agent 控制流协议：驱动循环并落盘轨迹"""

    config: Any

    # 运行主循环直至结束，返回退出状态与最终提交结果。
    def run(self, task: str, **kwargs) -> dict: ...

    # 合并 Agent/Model/Env 的序列化数据并保存为 JSON 轨迹文件。
    def save(self, path: Path | None, *extra_dicts) -> dict: ...
