import logging
import time
from typing import Any, Literal

import litellm
from pydantic import BaseModel

from src.exceptions import FormatError
from src.models.actions_toolcall import (
    BASH_TOOL,
    format_toolcall_observation_messages,
    parse_toolcall_actions,
)

logger = logging.getLogger("llm_model")


class LLMModelConfig(BaseModel):
    """语言模型层的配置项。"""

    model_name: str
    model_kwargs: dict[str, Any] = {}
    cost_tracking: Literal["default", "ignore_errors"] = "ignore_errors"
    format_error_template: str = "{{ error }}"
    observation_template: str = (
        "{% if output.exception_info %}<exception>{{output.exception_info}}</exception>\n{% endif %}"
        "<returncode>{{output.returncode}}</returncode>\n<output>\n{{output.output}}</output>"
    )
    max_retries: int = 3


class LLMModel:
    """基于 LiteLLM 的通用模型封装，支持 OpenAI / Claude / DeepSeek 等各大模型。"""

    # 遇到这些错误时，重试多少次都没用（比如密码错、模型名写错），直接立刻放弃
    abort_exceptions: tuple[type[Exception], ...] = (
        litellm.exceptions.AuthenticationError,
        litellm.exceptions.NotFoundError,
        litellm.exceptions.PermissionDeniedError,
        litellm.exceptions.ContextWindowExceededError,
        litellm.exceptions.UnsupportedParamsError,
        KeyboardInterrupt,
    )

    def __init__(self, *, config_class: type = LLMModelConfig, **kwargs):
        self.config = config_class(**kwargs)

    def _prepare_messages_for_api(self, messages: list[dict]) -> list[dict]:
        """发给大模型 API 前，把每条消息里我们内部私用的 extra 字段剥离掉。"""
        return [{k: v for k, v in msg.items() if k != "extra"} for msg in messages]

    def _query(self, messages: list[dict], **kwargs):
        """真正调用 litellm.completion 发送一次网络请求。"""
        return litellm.completion(
            model=self.config.model_name,
            messages=messages,
            tools=[BASH_TOOL],
            **(self.config.model_kwargs | kwargs),
        )

    def _query_with_retry(self, messages: list[dict], **kwargs):
        """带简单退避重试的请求封装：网络抖动或限流时自动等几秒重试。"""
        for attempt in range(self.config.max_retries):
            try:
                return self._query(messages, **kwargs)
            except self.abort_exceptions:
                raise
            except Exception as e:
                if attempt == self.config.max_retries - 1:
                    raise
                wait_seconds = 2**attempt
                logger.warning(
                    f"LLM 请求失败（{e}），{wait_seconds} 秒后第 {attempt + 2} 次重试..."
                )
                time.sleep(wait_seconds)

    def _calculate_cost(self, response) -> dict[str, float]:
        """根据模型响应计算本次调用大约花了多少美元。"""
        try:
            cost = litellm.cost_calculator.completion_cost(
                response, model=self.config.model_name
            )
        except Exception as e:
            if self.config.cost_tracking != "ignore_errors":
                raise RuntimeError(
                    f"计算模型 {self.config.model_name} 费用失败: {e}"
                ) from e
            cost = 0.0
        return {"cost": float(cost)}

    def _parse_actions(self, response) -> list[dict]:
        """从模型响应中取出 tool_calls 并交给 parse_toolcall_actions 解析。"""
        tool_calls = response.choices[0].message.tool_calls or []
        return parse_toolcall_actions(
            tool_calls,
            format_error_template=self.config.format_error_template,
        )

    def query(self, messages: list[dict[str, Any]], **kwargs) -> dict:
        """对外主入口：发请求 -> 算费 -> 解析动作 -> 返回标准 assistant 消息。"""
        prepared = self._prepare_messages_for_api(messages)
        response = self._query_with_retry(prepared, **kwargs)
        cost_output = self._calculate_cost(response)

        try:
            actions = self._parse_actions(response)
        except FormatError as e:
            # 即使格式错了，API 钱已经扣了，把花费挂在异常消息里让 Agent 照常记账
            e.messages[0]["extra"].update(cost_output)
            raise

        message = response.choices[0].message.model_dump()
        message["extra"] = {
            "actions": actions,
            "response": response.model_dump(),
            **cost_output,
            "timestamp": time.time(),
        }
        return message

    def format_message(self, **kwargs) -> dict:
        """构造一条标准消息字典（如 system / user / exit）。"""
        return dict(kwargs)

    def format_observation_messages(
        self, message: dict, outputs: list[dict], template_vars: dict | None = None
    ) -> list[dict]:
        """对外入口：把命令执行输出格式化为 tool 回信消息列表。"""
        actions = message.get("extra", {}).get("actions", [])
        return format_toolcall_observation_messages(
            actions=actions,
            outputs=outputs,
            observation_template=self.config.observation_template,
            template_vars=template_vars,
        )

    def get_template_vars(self, **kwargs) -> dict[str, Any]:
        """暴露模型配置给 Jinja2 模板。"""
        return self.config.model_dump()

    def serialize(self) -> dict:
        """序列化模型配置，供轨迹 JSON 保存。"""
        return {
            "info": {
                "config": {
                    "model": self.config.model_dump(mode="json"),
                    "model_type": f"{self.__class__.__module__}.{self.__class__.__name__}",
                }
            }
        }
