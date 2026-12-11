import argparse
import logging
import os
import sys
import traceback
from pathlib import Path

import dotenv
import yaml
from rich.console import Console
from rich.panel import Panel

from src import __version__, package_dir
from src.agents.default import DefaultAgent
from src.agents.interactive import InteractiveAgent
from src.environments.local import LocalEnvironment
from src.models.llm_model import LLMModel

console = Console(highlight=False)


def get_app_dir() -> Path:
    """获取应用配置与轨迹目录：
    - 打包版：若 .exe 同级目录已有 .env 则优先使用（便携模式）；否则存到 ~/.mini-agent（安装版卸载升级不丢配置）。
    - 开发模式：使用当前工作目录。
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / ".env").is_file():
            return exe_dir
        user_data_dir = Path.home() / ".mini-agent"
        user_data_dir.mkdir(parents=True, exist_ok=True)
        return user_data_dir
    return Path.cwd()


def ensure_env_configured(env_file: Path) -> str:
    """检查是否已配置模型与 API Key；如果首次运行没配过，则在终端里一步步引导填写并保存到 .env。"""
    dotenv.load_dotenv(env_file)
    model_name = os.getenv("MSWEA_MODEL_NAME")
    if model_name:
        return model_name

    console.print(
        Panel(
            f"首次运行检测到尚未配置模型信息，请按提示填写（会自动保存到 [bold]{env_file}[/bold]）：",
            title="[bold cyan]mini-agent 首次配置向导[/bold cyan]",
            border_style="cyan",
        )
    )
    api_key = input("1. 请输入 API Key (如 sk-xxx): ").strip()
    api_base = input(
        "2. 请输入 API Base URL (中转站地址如 https://xxx/v1，官方直连可直接回车跳过): "
    ).strip()
    model_name = input(
        "3. 请输入模型名 (带前缀，如 openai/gpt-4o-mini 或 openai/deepseek-v4.1-flash): "
    ).strip()

    lines = [f"OPENAI_API_KEY={api_key}"]
    if api_base:
        lines.append(f"OPENAI_API_BASE={api_base}")
    lines.append(f"MSWEA_MODEL_NAME={model_name}")
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    dotenv.load_dotenv(env_file, override=True)
    console.print(f"[bold green]配置已保存到 {env_file}！[/bold green]\n")
    return model_name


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
    """命令行 & 双击通用入口：支持传 -t 直接跑，也支持无参数双击启动交互向导。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    app_dir = get_app_dir()
    env_file = app_dir / ".env"
    dotenv.load_dotenv(env_file)

    parser = argparse.ArgumentParser(description="Run mini-agent on a task.")
    parser.add_argument(
        "-t",
        "--task",
        default=None,
        help="要让 Agent 完成的任务（不传则自动进入交互输入模式）",
    )
    parser.add_argument(
        "-m",
        "--model",
        default=os.getenv("MSWEA_MODEL_NAME"),
        help="模型名称，默认读 .env 中的 MSWEA_MODEL_NAME",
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
        default=app_dir / "trajectories" / "last_run.traj.json",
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

    # 如果没有传 -t（例如在 Windows 上双击 .exe 打开），自动进入双击友好交互模式
    double_click_mode = args.task is None
    if double_click_mode:
        args.interactive = True

    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO)
    if not args.debug:
        logging.getLogger("LiteLLM").setLevel(logging.WARNING)

    try:
        if double_click_mode:
            console.print(
                Panel(
                    f"欢迎使用 [bold green]mini-agent[/bold green] v{__version__}\n"
                    f"当前工作目录: [cyan]{Path.cwd()}[/cyan]\n"
                    "提示：执行每条命令前都会先征求你的同意（输入 /h 查看切换指令）。",
                    border_style="green",
                )
            )
            if not args.model:
                args.model = ensure_env_configured(env_file)
            args.task = input(
                "\n请输入你想让 Agent 完成的任务 (直接回车退出):\n> "
            ).strip()
            if not args.task:
                return
        elif not args.model:
            parser.error(
                "请通过 -m/--model 指定模型名，或在 .env 中设置 MSWEA_MODEL_NAME"
            )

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
    except KeyboardInterrupt:
        print("\n已取消运行。")
    except Exception:
        traceback.print_exc()
    finally:
        # 双击 .exe 启动时，无论成功还是报错都暂停等待回车，防止窗口一闪而过
        if double_click_mode or getattr(sys, "frozen", False):
            input("\n按回车键关闭窗口...")


if __name__ == "__main__":
    main()
