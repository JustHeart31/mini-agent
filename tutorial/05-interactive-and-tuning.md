# 05 · 从能跑到好用：人工确认交互与实战调优

上一节的 `DefaultAgent` 已经能自己跑完任务并存下轨迹了，但它有两个日常使用时的痛点：
1. 全程静默运行，屏幕上看不到模型正在思考什么、准备敲哪条命令，万一它想删文件你来不及拦。
2. 真接上云端大模型跑任务时，模型有时会不按想象的方式交卷，或者配置中转站接口老报 401。

最后一节解决的就是这两个问题：**先给 `DefaultAgent` 套上交互外壳，再看两个真实的实战排错案例。**

## 1. 不改一行 `run()`：父子接力加上人工确认

很多人写到这里会想去改 `DefaultAgent.run()`，在里面到处加 `if interactive:`。更好的做法是保持 `DefaultAgent` 纯净，专门继承出一个子类 [InteractiveAgent](../src/agents/interactive.py)。

`InteractiveAgent` 里没有重写 `run()`。当 `DefaultAgent.run()` 调 `self.step()` 时，Python 会优先执行子类覆写的方法，流程变成这样：

```text
DefaultAgent.run()                       # 依然负责 while True、异常捕获、每步保存 JSON
  └── self.step()                        ──► InteractiveAgent.step()          (画分割线 + 拦 Ctrl+C)
        └── super().step()               ──► DefaultAgent.step()            (execute_actions(query()))
              ├── self.query()           ──► InteractiveAgent.query()         (/u 人工模式 or 等待动画)
              │     └── self.add_messages() ──► InteractiveAgent.add_messages()  (Rich 彩色打印)
              └── self.execute_actions()    ──► InteractiveAgent.execute_actions() (确认闸门 + 追问)
```

只覆写了这 4 个方法就补齐了全套交互体验：

- [`add_messages()`](../src/agents/interactive.py#L39-L70)：每次往历史写消息时，按角色用 `rich` 打印到终端；超过 800 字的输出只截断屏幕预览，不影响发给模型的完整内容。文本打印时加上 `markup=False`，避免命令输出里的 `[0]` 被误解析成颜色标签。
- [`step()`](../src/agents/interactive.py#L72-L83)：接住 `KeyboardInterrupt`。按 `Ctrl+C` 不会让进程崩溃，而是弹出输入框让你打一句话，抛出 `UserInterruption` 写进历史，下一轮模型就能按你的指导改方向。
- [`query()`](../src/agents/interactive.py#L85-L102)：支持 `/u`（`human`）模式，让你自己敲一条 bash 命令执行，结果同样记入对话；等切回 `/c` 或 `/y` 时，模型也能看到你刚才手动做过什么。
- [`execute_actions()`](../src/agents/interactive.py#L104-L121)：跑命令前先经过 [`_should_ask_confirmation()`](../src/agents/interactive.py#L123-L127) 弹窗确认；收到 `Submitted` 时走 [`_check_for_new_task_or_submit()`](../src/agents/interactive.py#L147-L168)，允许直接回车退出或者打字继续派新任务。

## 2. 回收第 03 节的伏笔：拒绝执行后，为什么没报 400？

看一眼 [InteractiveAgent.execute_actions()](../src/agents/interactive.py#L104-L121) 里的 `try ... finally`：

```python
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
```

当你看到模型要执行一条命令、但在确认时打字拒绝了，`_ask_confirmation_or_interrupt` 会立刻抛出 `UserInterruption`，于是 `outputs` 保持为空 `[]`。

如果没有 `finally`，历史记录里就会变成 `assistant(tool_calls)` 后面直接跟了 `user(拒绝理由)`——这违反了 OpenAI/DeepSeek 的消息校验规则，下一轮请求直接报 `400`。有了这里的 `finally` 再配合第 03 节写好的 [`padded_outputs`](../src/models/actions_toolcall.py#L88-L94)，系统会先补齐一条内容为 `action was not executed` 的 `role="tool"` 回信，再把你的拒绝理由作为 `role="user"` 接在后面。

## 3. 两个真机实战排错经验

### 排错 1：状态显示 `Submitted`，为什么终端没有最终总结？

用大模型实测时踩过一个很经典的坑：跑完任务后终端显示 `退出状态 : Submitted`，但最终答案却是空的。

翻开 `trajectories/last_run.traj.json` 里最后一条 `assistant` 消息的 `reasoning_content`（模型推理过程），才看清原因：原来的提示词只写了 `echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`，模型以为“先敲这条命令交卷，**下一轮**再写最终回答”——结果命令一跑，会话当场就结束了，根本没有下一轮。

解决方法没改一行 Python 代码，只是在 [default.yaml](../src/config/default.yaml#L13-L20) 里直接给了 `cat <<'EOF'` 的多行输出示例，并写明跑完立刻结束、必须把完整回答紧跟在第一行后面。

### 排错 2：接 OpenAI 兼容中转站时注意模型前缀

LiteLLM 通过模型名前缀决定把请求发往哪个地址：
- 忘了写前缀（如只写 `deepseek-chat`），会报 `LLM Provider NOT provided`。
- 设了 `OPENAI_API_BASE` 中转地址，但模型名仍写成 `deepseek/deepseek-chat`，LiteLLM 会忽略 `OPENAI_API_BASE` 直接去连官方接口并报 `401`。

所以走 OpenAI 兼容中转站时，按 [.env.example](../.env.example) 的写法，统一用 `OPENAI_API_KEY` + `OPENAI_API_BASE` + `openai/<模型名>` 即可。

## 动手试一下

用交互模式跑一次真实任务，故意拒绝一次模型的默认命令，观察它的调整和轨迹文件记录：

```bash
python -m src.run -i -t "跑一下单元测试"
# 提示确认时不要直接回车，试试输入：先只跑 tests/test_env.py
```

跑完后打开 `trajectories/last_run.traj.json`，检查里面是不是完整记录了 `assistant -> tool(action was not executed) -> user(你的反馈) -> assistant`。

---

到这里 5 节教程就全部结束了。如果想在这个底座上继续扩展，可以挑下面两个方向练手：
1. 在 [default.yaml](../src/config/default.yaml) 的 `agent:` 下加上 `whitelist_actions: ["^ls\\b", "^cat\\b"]`，让常用只读命令免确认自动放行。
2. 照着 [protocols.py](../src/protocols.py#L28-L40) 的 `Environment` 协议自己实现一个 `DockerEnvironment`，让模型在容器里跑命令而不用改动 `DefaultAgent` 的任何代码。

---

[上一篇：04 · 把积木拼起来：主循环、异常控流与轨迹保存](./04-wire-the-loop.md) · [返回目录](./README.md)
