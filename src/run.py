import argparse
import logging
import os
from pathlib import Path

import dotenv
import yaml

from src import package_dir
from src.agents.default import DefaultAgent
from src.environments.local import LocalEnvironment
from src.models.llm_model import LLMModel
from src.agents.interactive import InteractiveAgent


def load_config(config_path: Path) -> dict:
    """读取 YAML 配置文件，返回包含 agent / model / environment 三段的字典。"""
    return yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}


def build_agent(
    model_name: str,
    config: dict,
    output_path: Path | None = None,
    *,
    interactive: bool = False,
    mode: str = "confirm",
) -> DefaultAgent:
    """把 Model、Environment、Agent 三层组件按配置组装成 Agent。"""
    model_cfg = dict(config.get("model", {}))
    env_cfg = dict(config.get("environment", {}))
    agent_cfg = dict(config.get("agent", {}))

    if output_path is not None:
        agent_cfg["output_path"] = output_path

    model = LLMModel(model_name=model_name, **model_cfg)
    env = LocalEnvironment(**env_cfg)
    if interactive:
        agent_cfg["mode"] = mode
        return InteractiveAgent(model=model, env=env, **agent_cfg)
    return DefaultAgent(model=model, env=env, **agent_cfg)


def main() -> None:
    """命令行入口：解析参数 -> 加载环境变量与配置 -> 运行 Agent -> 打印结果。"""
    dotenv.load_dotenv()  # 自动读取项目根目录的 .env 文件（加载 API Key 等）

    parser = argparse.ArgumentParser(description="Run my-mini-agent on a task.")
    parser.add_argument("-t", "--task", required=True, help="要让 Agent 完成的任务描述")
    parser.add_argument(
        "-m",
        "--model",
        default=os.getenv("MSWEA_MODEL_NAME"),
        help="模型名称（例如 openai/gpt-4o-mini、deepseek/deepseek-chat），默认读 .env 中的 MSWEA_MODEL_NAME",
    )
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        default=package_dir / "config" / "default.yaml",
        help="YAML 配置文件路径",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("trajectories/last_run.traj.json"),
        help="轨迹 JSON 保存路径",
    )
    parser.add_argument("--debug", action="store_true", help="开启详细调试日志")
    parser.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help="开启彩色交互模式（带命令确认）",
    )
    parser.add_argument(
        "--mode",
        choices=["confirm", "yolo", "human"],
        default="confirm",
        help="交互模式下的初始模式",
    )
    args = parser.parse_args()

    if not args.model:
        parser.error("请通过 -m/--model 指定模型名，或在 .env 中设置 MSWEA_MODEL_NAME")

    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO)

    if not args.debug:
        logging.getLogger("LiteLLM").setLevel(logging.WARNING)

    config = load_config(args.config)
    agent = build_agent(
        model_name=args.model,
        config=config,
        output_path=args.output,
        interactive=args.interactive,
        mode=args.mode,
    )
    result = agent.run(args.task)

    print("\n================ 运行结束 ================")
    print(f"退出状态 : {result.get('exit_status')}")
    print(f"调用步数 : {agent.n_calls} 步 | 预估花费: ${agent.cost:.4f}")
    print(f"轨迹文件 : {args.output}")
    final_text = result.get("submission") or next(
        (
            m.get("content")
            for m in reversed(agent.messages)
            if m.get("role") == "assistant" and m.get("content")
        ),
        "",
    )
    if final_text:
        print(f"\n最终结果:\n{final_text}")


if __name__ == "__main__":
    main()
