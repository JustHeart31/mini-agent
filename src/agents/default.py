import json
import logging
import time
import traceback
from pathlib import Path

from jinja2 import StrictUndefined, Template
from pydantic import BaseModel

from src import Environment, Model, __version__
from src.exceptions import FormatError, InterruptAgentFlow, LimitsExceeded, TimeExceeded
from src.utils.serialize import recursive_merge


class AgentConfig(BaseModel):
    """总指挥（Agent）的配置项。"""

    system_template: str
    instance_template: str
    step_limit: int = 0
    cost_limit: float = 3.0
    wall_time_limit_seconds: int = 0
    max_consecutive_format_errors: int = 3
    output_path: Path | None = None


class DefaultAgent:
    """核心 Agent 主循环：串联 Model（大脑）与 Environment（双手）。"""

    def __init__(
        self,
        model: Model,
        env: Environment,
        *,
        config_class: type = AgentConfig,
        **kwargs,
    ):
        self.config = config_class(**kwargs)
        self.messages: list[dict] = []
        self.model = model
        self.env = env
        self.extra_template_vars: dict = {}
        self.logger = logging.getLogger("agent")
        self.cost = 0.0
        self.n_calls = 0
        self.n_consecutive_format_errors = 0
        self._start_time = time.time()

    def get_template_vars(self, **kwargs) -> dict:
        """汇总所有可供 Jinja2 模板使用的变量（配置 + 环境 + 模型 + 运行统计 + 任务本身）。"""
        return recursive_merge(
            self.config.model_dump(),
            self.env.get_template_vars(),
            self.model.get_template_vars(),
            {
                "n_model_calls": self.n_calls,
                "model_cost": self.cost,
                "elapsed_seconds": int(time.time() - self._start_time),
            },
            self.extra_template_vars,
            kwargs,
        )

    def _render_template(self, template: str) -> str:
        """把模板里的 {{task}}、{{system}} 等占位符替换成真实内容。"""
        return Template(template, undefined=StrictUndefined).render(
            **self.get_template_vars()
        )

    def add_messages(self, *messages: dict) -> list[dict]:
        """往聊天记录里追加一条或多条消息（单独抽成函数，方便第 6 课子类加屏幕打印）。"""
        self.logger.debug(messages)
        self.messages.extend(messages)
        return list(messages)

    def handle_uncaught_exception(self, e: Exception) -> list[dict]:
        """如果遇到意料之外的程序崩溃，把报错堆栈也记进聊天记录再退出，方便排错。"""
        return self.add_messages(
            self.model.format_message(
                role="exit",
                content=str(e),
                extra={
                    "exit_status": type(e).__name__,
                    "submission": "",
                    "exception_str": str(e),
                    "traceback": traceback.format_exc(),
                },
            )
        )

    def run(self, task: str = "", **kwargs) -> dict:
        """运行主循环直到任务结束，返回包含 exit_status 和 submission 的字典。"""
        self.extra_template_vars |= {"task": task, **kwargs}
        self.messages = []
        self.add_messages(
            self.model.format_message(
                role="system",
                content=self._render_template(self.config.system_template),
            ),
            self.model.format_message(
                role="user",
                content=self._render_template(self.config.instance_template),
            ),
        )
        while True:
            try:
                self.step()
                self.n_consecutive_format_errors = (
                    0  # 只要成功跑完一轮，连续格式错误计数归零
                )
            except FormatError as e:
                # 格式错误发生在模型回复之后，API 已经扣费了，所以这里要补记账
                self.cost += e.messages[0].get("extra", {}).get("cost", 0.0)
                self.n_consecutive_format_errors += 1
                if (
                    0
                    < self.config.max_consecutive_format_errors
                    <= self.n_consecutive_format_errors
                ):
                    self.add_messages(
                        *e.messages,
                        {
                            "role": "exit",
                            "content": "RepeatedFormatError",
                            "extra": {
                                "exit_status": "RepeatedFormatError",
                                "submission": "",
                            },
                        },
                    )
                else:
                    self.add_messages(*e.messages)
            except InterruptAgentFlow as e:
                self.add_messages(*e.messages)
            except Exception as e:
                self.handle_uncaught_exception(e)
                raise
            finally:
                self.save(self.config.output_path)
            if self.messages[-1].get("role") == "exit":
                break
        return self.messages[-1].get("extra", {})

    def step(self) -> list[dict]:
        """执行完整的一轮：先问大脑（query），再动手干活（execute_actions）。"""
        return self.execute_actions(self.query())

    def query(self) -> dict:
        """检查各项限额 -> 调用大模型 -> 累加花费并记录回复。"""
        if (
            0 < self.config.step_limit <= self.n_calls
            or 0 < self.config.cost_limit <= self.cost
        ):
            raise LimitsExceeded(
                {
                    "role": "exit",
                    "content": "LimitsExceeded",
                    "extra": {"exit_status": "LimitsExceeded", "submission": ""},
                }
            )
        if (
            0
            < self.config.wall_time_limit_seconds
            <= int(time.time() - self._start_time)
        ):
            raise TimeExceeded(
                {
                    "role": "exit",
                    "content": "TimeExceeded",
                    "extra": {"exit_status": "TimeExceeded", "submission": ""},
                }
            )
        self.n_calls += 1
        message = self.model.query(self.messages)
        self.cost += message.get("extra", {}).get("cost", 0.0)
        self.add_messages(message)
        return message

    def execute_actions(self, message: dict) -> list[dict]:
        """把大模型回复里的 actions 逐条交给环境执行，并把结果包装成观察消息记入历史。"""
        outputs = [
            self.env.execute(action)
            for action in message.get("extra", {}).get("actions", [])
        ]
        return self.add_messages(
            *self.model.format_observation_messages(
                message, outputs, self.get_template_vars()
            )
        )

    def serialize(self, *extra_dicts) -> dict:
        """把 Agent、Model、Environment 三者的配置和全部聊天记录合并成一个大字典。"""
        last_message = self.messages[-1] if self.messages else {}
        last_extra = last_message.get("extra", {})
        agent_data = {
            "info": {
                "model_stats": {
                    "instance_cost": self.cost,
                    "api_calls": self.n_calls,
                },
                "config": {
                    "agent": self.config.model_dump(mode="json"),
                    "agent_type": f"{self.__class__.__module__}.{self.__class__.__name__}",
                },
                "mini_version": __version__,
                "exit_status": last_extra.get("exit_status", ""),
                "submission": last_extra.get("submission", ""),
            },
            "messages": self.messages,
        }
        return recursive_merge(
            agent_data, self.model.serialize(), self.env.serialize(), *extra_dicts
        )

    def save(self, path: Path | None, *extra_dicts) -> dict:
        """把完整运行轨迹保存成 JSON 文件（如果 path 为 None 则只返回字典不写盘）。"""
        data = self.serialize(*extra_dicts)
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        return data
