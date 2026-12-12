# 04 · 把积木拼起来：主循环、异常控流与轨迹保存

第 02 节造好了跑命令的“手”（`LocalEnvironment`），第 03 节造好了和模型对话的“翻译官”（`LLMModel`）。

这一节把两块积木放进总管 [DefaultAgent](../src/agents/default.py) 里，让整个循环真正转起来，并顺便解决三个收尾问题：
1. 第 02 节抛出的 `Submitted`、第 03 节抛出的 `FormatError`，主循环怎么统一接住？
2. 怎么限制步数、花费和时长，防止模型死循环烧钱？
3. 怎么在各层之间解耦，还能把每次运行的完整过程保存成 JSON？

## 1. 一轮操作只有一行，限额检查放在 `query()` 里

看 [DefaultAgent.step()](../src/agents/default.py#L144-L146)：

```python
def step(self) -> list[dict]:
    """执行完整的一轮：先问大脑（query），再动手干活（execute_actions）。"""
    return self.execute_actions(self.query())
```

先调 `query()`，再把返回的助手消息交给 `execute_actions()`：
- [`query()`](../src/agents/default.py#L148-L177) 在请求模型前先做三道检查：步数（`step_limit`）、花费（`cost_limit`）和总耗时（`wall_time_limit_seconds`）。超了任何一项就直接抛出 `LimitsExceeded` 或 `TimeExceeded`；没超就调用 `self.model.query(self.messages)`，记账并追加消息。
- [`execute_actions()`](../src/agents/default.py#L179-L189) 取出 `message["extra"]["actions"]`，逐条丢给 `self.env.execute(action)` 跑完，再让 `self.model.format_observation_messages(...)` 把结果写成回信追加进 `self.messages`。

## 2. 把前两节的信号接上：用异常统一控制循环退出

回头看看前面埋下的几种信号：`LocalEnvironment` 的 `Submitted`、`LLMModel` 的 `FormatError`、`DefaultAgent` 自己的 `LimitsExceeded` 和 `TimeExceeded`（后面第 05 节还会加一个用户打断 `UserInterruption`）。

打开 [exceptions.py](../src/exceptions.py#L1-L28)，它们全部继承自同一个基类 `InterruptAgentFlow`：

```python
class InterruptAgentFlow(Exception):
    """所有中断 agent 主循环的异常基类。
    与普通异常不同：它把“需要追加到历史对话的消息” 直接打包在self.messages中。
    """

    def __init__(self, *messages: dict):
        self.messages = messages
        super().__init__()
```

这个设计把主循环 [DefaultAgent.run()](../src/agents/default.py#L91-L142) 压缩得非常干净：

```python
        while True:
            try:
                self.step()
                self.n_consecutive_format_errors = 0  # 只要成功跑完一轮，连续格式错误计数归零
            except FormatError as e:
                # 格式错误发生在模型回复之后，API 已经扣费了，所以这里要补记账
                self.cost += e.messages[0].get("extra", {}).get("cost", 0.0)
                self.n_consecutive_format_errors += 1
                if 0 < self.config.max_consecutive_format_errors <= self.n_consecutive_format_errors:
                    self.add_messages(
                        *e.messages,
                        {"role": "exit", "content": "RepeatedFormatError", ...},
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
```

读这段代码时留意两个细节：
1. **`except FormatError` 必须写在 `except InterruptAgentFlow` 前面**：`FormatError` 是子类，顺序写反就会被父类直接截胡，连续错误 3 次熔断就不起作用了。
2. **所有退出只认一个条件**：无论是交卷、超预算还是连续格式出错，只要追加进来的最后一条消息满足 `role == "exit"`，循环就 `break` 结束。像 `FormatError`（在 3 次以内）塞进来的是 `role="user"` 纠错提示，所以下一轮会自动继续，让模型改错。

## 3. 每一轮自动存盘 + 组件之间如何解耦

每次循环不管成功还是报错，最后都会走进 `finally: self.save(self.config.output_path)`。

[`serialize()`](../src/agents/default.py#L191-L213) 会把三份配置字典（`Agent`、`Model`、`Environment`）连同完整的 `self.messages` 拼进同一个 JSON 文件。因为三份配置外层都有 `"info": {"config": ...}` 嵌套键，直接用 Python 字典合并会把前面的键整块覆盖，所以 [serialize.py](../src/utils/serialize.py#L7-L35) 写了一个 `recursive_merge()` 来做逐层深度合并。

到了这里，再去看 [protocols.py](../src/protocols.py#L5-L52) 就很自然了：它只规定了 `Model`、`Environment`、`Agent` 各自该有哪些方法，不要求强制继承。只要方法签名一致，[build_agent()](../src/run.py#L21-L42) 就能把三层拼在一起；写单元测试时，也只要写一个轻量的 `FakeModel` 就能替换真实大模型。

## 动手试一下

1. 打开 [test_agent.py](../tests/test_agent.py#L49-L108)，对照 `test_full_loop_with_format_error_and_trajectory_save` 看一遍离线三轮闭环（第 1 轮格式出错 -> 第 2 轮真跑 `echo` -> 第 3 轮提交），然后运行：
   ```bash
   python -m unittest tests/test_agent.py -v
   ```
2. 如果你配好了 `.env`，可以试着跑一次真正的任务（不加 `-i`，看后台模式自动跑完）：
   ```bash
   python -m src.run -t "查看当前目录有哪些 Python 文件，用一句话总结这个项目"
   ```
   跑完后打开生成的 `trajectories/last_run.traj.json`，重点对比顶部的 `info` 和底部的 `messages`。

---

[上一篇：03 · 第二块积木：和模型约定“只用 bash”](./03-talk-to-llm.md) · [返回目录](./README.md) · [下一篇：05 · 从能跑到好用：人工确认交互与实战调优](./05-interactive-and-tuning.md)
