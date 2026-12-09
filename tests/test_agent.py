import json
import tempfile
import unittest
from pathlib import Path

from src.agents.default import DefaultAgent
from src.environments.local import LocalEnvironment
from src.exceptions import FormatError


class FakeModel:
    """假大模型：按预设剧本依次返回，专门用来离线测试 Agent 主循环。"""

    def __init__(self, script: list):
        self.config = {"model_name": "fake-model"}
        self.script = list(script)
        self.calls = 0

    def query(self, messages: list[dict], **kwargs) -> dict:
        item = self.script[self.calls]
        self.calls += 1
        if isinstance(item, Exception):
            raise item
        return item

    def format_message(self, **kwargs) -> dict:
        return dict(kwargs)

    def format_observation_messages(
        self, message: dict, outputs: list[dict], template_vars=None
    ) -> list[dict]:
        return [
            {
                "role": "tool",
                "tool_call_id": action.get("tool_call_id", "call_fake"),
                "content": f"returncode={out['returncode']}\n{out['output']}",
            }
            for action, out in zip(message["extra"]["actions"], outputs)
        ]

    def get_template_vars(self, **kwargs) -> dict:
        return self.config

    def serialize(self) -> dict:
        return {"info": {"config": {"model": self.config}}}


class TestDefaultAgent(unittest.TestCase):
    def test_full_loop_with_format_error_and_trajectory_save(self):
        # 剧本：第 1 轮故意格式出错 -> 第 2 轮真跑一条 echo -> 第 3 轮输出交卷暗号
        script = [
            FormatError(
                {
                    "role": "user",
                    "content": "请调用 bash 工具！",
                    "extra": {"cost": 0.01},
                }
            ),
            {
                "role": "assistant",
                "content": "我先看看输出",
                "extra": {
                    "actions": [
                        {"command": "echo hello_from_agent", "tool_call_id": "c1"}
                    ],
                    "cost": 0.02,
                },
            },
            {
                "role": "assistant",
                "content": "任务完成，交卷",
                "extra": {
                    "actions": [
                        {
                            "command": "printf 'COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT\\nEverything works!\\n'",
                            "tool_call_id": "c2",
                        }
                    ],
                    "cost": 0.03,
                },
            },
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            traj_path = Path(tmpdir) / "run.traj.json"
            agent = DefaultAgent(
                model=FakeModel(script),
                env=LocalEnvironment(),
                system_template="You are a test agent on {{system}}.",
                instance_template="Task: {{task}}",
                output_path=traj_path,
            )
            result = agent.run("say hello")

            # 1. 验证正常提交退出 & 提取了最终结果
            self.assertEqual(result["exit_status"], "Submitted")
            self.assertEqual(result["submission"].strip(), "Everything works!")

            # 2. 验证 3 次调用的花费全部准确记账（0.01 + 0.02 + 0.03 = 0.06）
            self.assertAlmostEqual(agent.cost, 0.06)
            self.assertEqual(agent.n_calls, 3)

            # 3. 验证轨迹 JSON 文件真的落盘了，且包含三层配置
            saved = json.loads(traj_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["info"]["exit_status"], "Submitted")
            self.assertIn("agent", saved["info"]["config"])
            self.assertIn("model", saved["info"]["config"])
            self.assertIn("environment", saved["info"]["config"])

    def test_step_limit_stops_agent(self):
        script = [
            {
                "role": "assistant",
                "content": "step 1",
                "extra": {
                    "actions": [{"command": "echo step1", "tool_call_id": "c1"}],
                    "cost": 0.01,
                },
            }
        ]
        agent = DefaultAgent(
            model=FakeModel(script),
            env=LocalEnvironment(),
            system_template="sys",
            instance_template="{{task}}",
            step_limit=1,
        )
        result = agent.run("loop forever")
        self.assertEqual(result["exit_status"], "LimitsExceeded")
        self.assertEqual(agent.n_calls, 1)


if __name__ == "__main__":
    unittest.main()
