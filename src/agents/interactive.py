import re
from typing import Literal, NoReturn

from rich.console import Console
from rich.rule import Rule

from src.agents.default import AgentConfig, DefaultAgent
from src.exceptions import Submitted, UserInterruption

console = Console(highlight=False)


class InteractiveAgentConfig(AgentConfig):
    """交互式 Agent 的扩展配置：在 AgentConfig 基础上多加 3 个交互开关。"""

    mode: Literal["human", "confirm", "yolo"] = "confirm"
    whitelist_actions: list[str] = []
    confirm_exit: bool = True


class InteractiveAgent(DefaultAgent):
    """继承 DefaultAgent，不改动 run() 主循环，通过覆写钩子加上终端渲染与人类确认。"""

    _MODE_COMMANDS = {"/u": "human", "/c": "confirm", "/y": "yolo"}

    def __init__(self, *args, config_class: type = InteractiveAgentConfig, **kwargs):
        super().__init__(*args, config_class=config_class, **kwargs)

    def _interrupt(self, content: str) -> NoReturn:
        """抛出 UserInterruption，把用户的反馈/新指令作为一条 user 消息塞进对话历史。"""
        raise UserInterruption(
            {
                "role": "user",
                "content": content,
                "extra": {"interrupt_type": "UserInterruption"},
            }
        )

    def add_messages(self, *messages: dict) -> list[dict]:
        """钩子 1：每往历史记录写消息时，同步彩色打印到终端屏幕。"""
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content") or ""
            if role == "system":
                continue  # 系统提示词太长，不在屏幕上刷屏
            if role == "assistant":
                console.print(
                    f"\n[bold red]my-mini-agent[/bold red] (第 [bold]{self.n_calls}[/bold] 步, 花费 [bold]${self.cost:.4f}[/bold]):"
                )
                if content:
                    console.print(content, markup=False)
                for action in msg.get("extra", {}).get("actions", []):
                    console.print(
                        f"[bold cyan]$ {action.get('command', '')}[/bold cyan]",
                        markup=False,
                    )
            elif role == "tool":
                preview = (
                    content
                    if len(content) <= 800
                    else content[:800] + "\n... (屏幕预览已截断，完整内容已发给模型)"
                )
                console.print("\n[bold green]命令输出:[/bold green]")
                console.print(preview, markup=False)
            elif role == "user":
                console.print("\n[bold blue]User:[/bold blue]")
                console.print(
                    content[:500] + ("..." if len(content) > 500 else ""), markup=False
                )
        return super().add_messages(*messages)

    def step(self) -> list[dict]:
        """钩子 2：每轮开始画分隔线；如果用户按 Ctrl+C，不崩程序，而是让用户插话纠偏。"""
        try:
            console.print(Rule())
            return super().step()
        except KeyboardInterrupt:
            comment = self._prompt_and_handle_commands(
                "\n[bold yellow]已暂停。[/bold yellow]输入你的指导意见（或 /h 看命令）:\n[bold yellow]>[/bold yellow] "
            ).strip()
            if not comment or comment in self._MODE_COMMANDS:
                comment = "User interrupted temporarily."
            self._interrupt(f"Interrupted by user: {comment}")

    def query(self) -> dict:
        """钩子 3：human 模式下由人类自己敲命令；其余模式显示等待动画再调父类 query()。"""
        if self.config.mode == "human":
            command = self._prompt_and_handle_commands(
                "[bold yellow](human) $ [/bold yellow]"
            ).strip()
            if command in ("/y", "/c"):
                pass  # 刚才切换回 AI 模式了，继续往下走调大模型
            elif command:
                msg = {
                    "role": "user",
                    "content": f"User executed command:\n```bash\n{command}\n```",
                    "extra": {"actions": [{"command": command}]},
                }
                self.add_messages(msg)
                return msg
        with console.status("正在思考下一步..."):
            return super().query()

    def execute_actions(self, message: dict) -> list[dict]:
        """钩子 4：执行命令前请求确认；AI 交卷前请求确认；finally 确保 tool 回信永远对齐。"""
        actions = message.get("extra", {}).get("actions", [])
        commands = [action["command"] for action in actions]
        outputs = []
        try:
            self._ask_confirmation_or_interrupt(commands)
            for action in actions:
                outputs.append(self.env.execute(action))
        except Submitted as e:
            self._check_for_new_task_or_submit(e)
        finally:
            result = self.add_messages(
                *self.model.format_observation_messages(
                    message, outputs, self.get_template_vars()
                )
            )
        return result

    def _should_ask_confirmation(self, command: str) -> bool:
        """只有在 confirm 模式且命令没命中白名单正则时，才需要弹窗确认。"""
        return self.config.mode == "confirm" and not any(
            re.match(pattern, command) for pattern in self.config.whitelist_actions
        )

    def _ask_confirmation_or_interrupt(self, commands: list[str]) -> None:
        """询问用户是否同意执行；回车放行，打字就是拒绝并把理由告诉大模型。"""
        if not any(self._should_ask_confirmation(cmd) for cmd in commands):
            return
        prompt = (
            f"\n[bold yellow]是否执行以上 {len(commands)} 条命令？[/bold yellow] "
            "[green]回车=执行[/green] | [red]输入文字=拒绝并反馈[/red] | [blue]/h=帮助[/blue]\n"
            "[bold yellow]>[/bold yellow] "
        )
        user_input = self._prompt_and_handle_commands(prompt).strip()
        if user_input in ("", "/y"):
            return  # 同意执行（或刚切到 yolo 模式）
        if user_input == "/u":
            self._interrupt("Commands not executed. User switched to human mode.")
        self._interrupt(
            f"Commands not executed. The user rejected them with feedback: {user_input}"
        )

    def _check_for_new_task_or_submit(self, e: Submitted) -> NoReturn:
        """AI 触发交卷暗号时，先展示结果，让用户决定回车结束还是继续派新任务。"""
        if self.config.confirm_exit:
            submission = e.messages[0].get("content", "").strip()
            if submission:
                console.print(
                    f"\n[bold green]Agent 提交的最终结果:[/bold green]\n{submission}",
                    markup=False,
                )
            prompt = (
                "\n[bold yellow]Agent 认为任务已完成。[/bold yellow]"
                "[green]直接回车=结束退出[/green] | [blue]输入新任务=继续对话[/blue]\n"
                "[bold yellow]>[/bold yellow] "
            )
            user_input = self._prompt_and_handle_commands(prompt).strip()
            if user_input == "/u":
                self._interrupt("Switched to human mode.")
            elif user_input in self._MODE_COMMANDS:
                return self._check_for_new_task_or_submit(e)
            elif user_input:
                self._interrupt(f"The user added a follow-up task: {user_input}")
        raise e

    def _prompt_and_handle_commands(self, prompt: str) -> str:
        """读取用户输入，顺便拦截处理 /h、/y、/c、/u 四个斜杠切换指令。"""
        console.print(prompt, end="")
        user_input = input()
        if user_input.strip() == "/h":
            console.print(
                f"当前模式: [bold green]{self.config.mode}[/bold green]\n"
                "  [bold green]/y[/bold green] -> yolo 模式（AI 命令自动执行，不再确认）\n"
                "  [bold green]/c[/bold green] -> confirm 模式（每条命令执行前先问你）\n"
                "  [bold green]/u[/bold green] -> human 模式（你自己敲 bash 命令）"
            )
            return self._prompt_and_handle_commands(prompt)
        if user_input.strip() in self._MODE_COMMANDS:
            new_mode = self._MODE_COMMANDS[user_input.strip()]
            self.config.mode = new_mode
            console.print(f"已切换到 [bold green]{new_mode}[/bold green] 模式。")
            return user_input.strip()
        return user_input
