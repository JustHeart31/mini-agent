# 02 · 第一块积木：让 Python 安全地替 AI 敲命令

上一节我们知道，Agent 要靠“手”把大模型发来的命令在本地跑出结果。

但如果你直接写一句简单的 `subprocess.run(cmd, shell=True)`，跑不到十次就会遇到三个头疼的问题：
1. 命令报错或者超时了，整个 Python 程序直接崩溃退出，大模型连报错长什么样都没机会看。
2. 模型写了句耗时很长的脚本，超时只杀掉外层 shell 时，里面的子进程还在后台占着管道卡死。
3. 命令一条接一条跑，怎么判断模型“活干完了，可以交卷收工”？

这一节我们只看一个文件：[local.py](../src/environments/local.py)（顺带看 5 行 [default.yaml](../src/config/default.yaml#L33-L40)）。

## 1. 先定规矩：进门和出门的数据格式

看 [LocalEnvironment.execute()](../src/environments/local.py#L27-L62)，它就是“手”对外的唯一入口。无论什么命令进来，规则都很简单：

- **输入**：一个带 `"command"` 的字典，例如 `{"command": "ls -la"}`。
- **输出**：永远返回一个结构固定的字典：
  ```python
  {
      "output": "...",           # 正常输出和报错输出合并后的屏幕文字
      "returncode": 0,           # 0 表示成功，非 0 表示失败，超时或异常时为 -1
      "exception_info": "",      # 正常为空；超时或报错时放一段说明文字
  }
  ```

还有一个重要设计：**每一条命令都是在一个全新启动的子 shell 里跑的**。

这样做的好处是上一条命令就算把环境变量改乱了，也绝对不会污染下一条。代价只是单独敲一条 `cd tests` 不会影响下一条命令的当前目录——我们只要在 [default.yaml](../src/config/default.yaml#L25) 的提示词里提醒模型写 `cd tests && ls` 就解决了。而对代码文件本身的修改写在硬盘上，当然会留下来。

## 2. 出错不崩 + 超时连根清理

先看报错处理。在 [execute()](../src/environments/local.py#L46-L60) 里，执行过程被 `try ... except Exception` 包起来：哪怕超时或者发生异常，它也不会让程序崩溃，而是把报错信息塞进 `"exception_info"`、把 `"returncode"` 设为 `-1` 返回出去。这样下一轮大模型看到“刚才那条命令超时了”，就能自己换个写法重跑。

再看真正负责启动命令的 [`_run()`](../src/environments/local.py#L99-L121)：

```python
    process = subprocess.Popen(
        command,
        shell=True,
        text=True,
        cwd=cwd,
        env=env,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=os.name == "posix",
    )
    try:
        stdout, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL) if os.name == "posix" else process.kill()
        stdout, _ = process.communicate()
        raise subprocess.TimeoutExpired(command, timeout, output=stdout)
```

为什么要写得比 `subprocess.run()` 啰嗦这么多？看下面这棵进程树就明白了：

```text
你的 Python 程序
  └── /bin/sh  (shell=True 启动的外壳)
        └── sleep 10  (模型运行的耗时脚本或子进程)
```

如果超时时只杀外层的 `/bin/sh`，里面的 `sleep 10` 就会变成“孤儿进程”，一边在后台继续跑，一边占着输出管道不松手，导致 Python 卡住。

在 Linux/macOS 上加上 `start_new_session=True`，相当于给 `/bin/sh` 和它生出来的子进程建了一个独立“进程组”；超时时用 `os.killpg(process.pid, signal.SIGKILL)` 把整组进程一起杀掉，然后再调用一次 `process.communicate()` 把死前已经打印出的文字（比如调试日志）收回来。

顺便提一句：很多命令默认带交互界面，比如 `git log` 会弹出分页器等你按 `q`，AI 没法按键盘，就会干等 30 秒超时。所以在 [default.yaml](../src/config/default.yaml#L35-L40) 里给环境注入了 `PAGER: cat`、`PIP_PROGRESS_BAR: "off"`、`TQDM_DISABLE: "1"`，让所有输出一口气打印完直接退出。

## 3. 怎么知道模型已经做完、要交卷了？

每次命令跑完后，`execute()` 在返回前都会调一下 [`_check_finished()`](../src/environments/local.py#L64-L79)：

```python
    def _check_finished(self, output: dict) -> None:
        """检查命令输出是否包含约定好的任务提交信号，若是则抛出 Submitted 异常。"""
        lines = output.get("output", "").lstrip().splitlines(keepends=True)
        if (
            lines
            and lines[0].strip() == "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
            and output["returncode"] == 0
        ):
            submission = "".join(lines[1:])
            raise Submitted(
                {
                    "role": "exit",
                    "content": submission,
                    "extra": {"exit_status": "Submitted", "submission": submission},
                }
            )
```

我们在提示词里和模型约定好了一个暗号：觉得活干完了，就让命令输出的第一行打印 `COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`，后面的行写最终总结。

一旦退出码为 `0` 且第一行命中暗号，`_check_finished()` 就直接抛出一个 `Submitted` 信号，把第一行后面的总结作为 `submission` 带给外层的主循环（外层怎么接住这个信号，我们在第 04 节再展开）。

## 动手试一下

环境层的 4 个核心行为（正常执行、非零退出码、超时杀进程组、命中提交暗号）都有对应的测试。打开 [test_env.py](../tests/test_env.py) 对照看一下，然后运行：

```bash
python -m unittest tests/test_env.py -v
```

---

[上一篇：01 · 先看懂全局](./01-what-is-an-agent.md) · [返回目录](./README.md) · [下一篇：03 · 第二块积木：和模型约定“只用 bash”](./03-talk-to-llm.md)
