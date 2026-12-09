import json
import time

from jinja2 import StrictUndefined, Template

from src.exceptions import FormatError

# 发给大模型的“工具说明书”：告诉大模型它只有一个叫 bash 的工具可用
BASH_TOOL = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Execute a bash command",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The bash command to execute",
                }
            },
            "required": ["command"],
        },
    },
}


def parse_toolcall_actions(
    tool_calls: list, *, format_error_template: str
) -> list[dict]:
    """把大模型返回的 tool_calls 解析成统一格式的 actions 列表。
    如果大模型没有调用工具、调用了未知工具、或参数格式坏了，就抛出 FormatError。
    """
    if not tool_calls:
        raise FormatError(
            {
                "role": "user",
                "content": Template(
                    format_error_template, undefined=StrictUndefined
                ).render(
                    error="No tool calls found in the response. Every response MUST include at least one tool call.",
                ),
                "extra": {"interrupt_type": "FormatError"},
            }
        )

    actions = []
    for tool_call in tool_calls:
        error_msg = ""
        args = {}
        try:
            args = json.loads(tool_call.function.arguments)
        except Exception as e:
            error_msg = f"Error parsing tool call arguments: {e}."

        if tool_call.function.name != "bash":
            error_msg += f" Unknown tool '{tool_call.function.name}'."
        if not isinstance(args, dict) or "command" not in args:
            error_msg += " Missing 'command' argument in bash tool call."

        if error_msg:
            raise FormatError(
                {
                    "role": "user",
                    "content": Template(
                        format_error_template, undefined=StrictUndefined
                    ).render(
                        error=error_msg.strip(),
                    ),
                    "extra": {"interrupt_type": "FormatError"},
                }
            )

        actions.append({"command": args["command"], "tool_call_id": tool_call.id})
    return actions


def format_toolcall_observation_messages(
    *,
    actions: list[dict],
    outputs: list[dict],
    observation_template: str,
    template_vars: dict | None = None,
) -> list[dict]:
    """
    把环境执行命令返回的 outputs 列表，包装成大模型能看懂的消息列表。
    """
    not_executed = {
        "output": "",
        "returncode": -1,
        "exception_info": "action was not executed",
    }
    # 如果大模型一次发了 2 条命令，但第 1 条被中断只执行了 1 条，给没执行的那条补个占位结果
    padded_outputs = outputs + [not_executed] * (len(actions) - len(outputs))

    results = []
    for action, output in zip(actions, padded_outputs):
        content = Template(observation_template, undefined=StrictUndefined).render(
            output=output, **(template_vars or {})
        )
        msg = {
            "content": content,
            "extra": {
                "raw_output": output.get("output", ""),
                "returncode": output.get("returncode"),
                "timestamp": time.time(),
                "exception_info": output.get("exception_info"),
                **output.get("extra", {}),
            },
        }
        if "tool_call_id" in action:
            msg["tool_call_id"] = action["tool_call_id"]
            msg["role"] = "tool"
        else:
            msg["role"] = "user"  # 人类手动输入的命令没有 tool_call_id，用 user 角色
        results.append(msg)
    return results
