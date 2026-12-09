import unittest
from types import SimpleNamespace

from src.exceptions import FormatError
from src.models.actions_toolcall import (
    format_toolcall_observation_messages,
    parse_toolcall_actions,
)
from src.models.llm_model import LLMModel


def make_fake_tool_call(name: str, arguments: str, call_id: str = "call_1"):
    """造一个和 OpenAI/LiteLLM 返回结构一模一样的假 tool_call 对象。"""
    return SimpleNamespace(
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


class TestModelLayer(unittest.TestCase):
    def test_parse_valid_bash_toolcall(self):
        tc = make_fake_tool_call("bash", '{"command": "ls -la"}', "call_abc")
        actions = parse_toolcall_actions([tc], format_error_template="{{ error }}")
        self.assertEqual(actions, [{"command": "ls -la", "tool_call_id": "call_abc"}])

    def test_parse_empty_toolcalls_raises_format_error(self):
        with self.assertRaises(FormatError) as ctx:
            parse_toolcall_actions([], format_error_template="格式错误: {{ error }}")
        msg = ctx.exception.messages[0]
        self.assertEqual(msg["role"], "user")
        self.assertIn("No tool calls found", msg["content"])

    def test_parse_unknown_tool_raises_format_error(self):
        tc = make_fake_tool_call("python", '{"command": "print(1)"}')
        with self.assertRaises(FormatError) as ctx:
            parse_toolcall_actions([tc], format_error_template="{{ error }}")
        self.assertIn("Unknown tool 'python'", ctx.exception.messages[0]["content"])

    def test_format_observation_messages(self):
        actions = [
            {"command": "echo hi", "tool_call_id": "call_1"},
            {"command": "echo skipped", "tool_call_id": "call_2"},
        ]
        # 故意只传 1 个 output，验证第 2 个会自动补齐“未执行”占位消息
        outputs = [{"output": "hi\n", "returncode": 0, "exception_info": ""}]
        msgs = format_toolcall_observation_messages(
            actions=actions,
            outputs=outputs,
            observation_template="<returncode>{{output.returncode}}</returncode>\n<output>{{output.output}}</output>",
        )
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "tool")
        self.assertEqual(msgs[0]["tool_call_id"], "call_1")
        self.assertIn("hi", msgs[0]["content"])
        self.assertEqual(msgs[1]["tool_call_id"], "call_2")
        self.assertEqual(msgs[1]["extra"]["returncode"], -1)

    def test_prepare_messages_strips_extra(self):
        model = LLMModel(model_name="openai/gpt-4o-mini")
        raw = [{"role": "user", "content": "hi", "extra": {"secret": 123}}]
        cleaned = model._prepare_messages_for_api(raw)
        self.assertEqual(cleaned, [{"role": "user", "content": "hi"}])


if __name__ == "__main__":
    unittest.main()
