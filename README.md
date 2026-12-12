<div align="center">
  <p><img src="assets/logo.png" width="520" alt="mini-agent · JustHeart31" /></p>
  <p>
    <a href="https://github.com/JustHeart31/mini-agent/actions/workflows/ci.yml"><img src="https://github.com/JustHeart31/mini-agent/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.10%2B-3156d3?style=flat-square" alt="Python 3.10+" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-3156d3?style=flat-square" alt="MIT License" /></a>
  </p>
  <p>
    <a href="#快速开始">快速开始</a> &nbsp;·&nbsp;
    <a href="#交互模式">交互模式</a> &nbsp;·&nbsp;
    <a href="#运行原理">运行原理</a> &nbsp;·&nbsp;
    <a href="#python-调用">Python 调用</a> &nbsp;·&nbsp;
    <a href="#测试">测试</a> &nbsp;·&nbsp;
    <a href="#源码教程">源码教程</a>
  </p>
</div>

**mini-agent** 是一个用 Python 写的命令行编程助手，参考了 [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent) 的设计。读代码、改文件、跑测试，模型用的都是同一个 `bash` 工具。交互模式下，你可以在命令执行前按回车确认，或者直接打字让它换个做法。

![终端交互示例：模型准备跑全部单元测试，用户在执行前要求先只跑 tests/test_env.py](assets/demo.svg)

## 快速开始

需要 Python 3.10+ 和支持工具调用的模型。以下命令适用于 Linux 和 macOS。

```bash
git clone https://github.com/JustHeart31/mini-agent.git
cd mini-agent
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
cp .env.example .env
```

按 [.env.example](.env.example) 选一组配置。以直连 OpenAI 为例，`.env` 里只需保留两行。

```dotenv
OPENAI_API_KEY=your_api_key_here
MSWEA_MODEL_NAME=openai/gpt-4o-mini
```

使用 OpenAI 兼容接口时，另设 `OPENAI_API_BASE`。其他服务商的模型名和密钥变量见 [LiteLLM 文档](https://docs.litellm.ai/docs/providers)。

在仓库根目录试试上图的任务。

```bash
python -m src.run -i -t "跑一下单元测试"
```

> **命令在本机执行。** 加上 `-i` 会先让你确认本轮命令。省略 `-i` 时，程序会自动执行模型给出的命令，包括写文件的操作。

## 交互模式

像图里那样，在确认时输入「先只跑 tests/test_env.py」再按回车，mini-agent 就会跳过原命令，把这句话发给模型。任务完成后，可以继续追问，也可以直接按回车结束会话。

| 输入 | 作用 |
| --- | --- |
| `/u` | 自己输入 shell 命令，模型也能看到执行结果 |
| `/c` | 切回确认模式，执行前先看命令 |
| `/y` | 放行当前命令，后续自动执行 |
| `/h` | 查看当前模式和帮助 |
| `Ctrl+C` | 暂停当前步骤，补充指令 |

用 `-i --mode human` 可以先自己操作，再用 `/c` 交给模型。要从一开始就自动执行并保留交互界面，用 `-i --mode yolo`。

## 运行原理

读源码可以从 [`DefaultAgent.step()`](src/agents/default.py) 开始。它把一轮操作分成两步。

```python
def step(self) -> list[dict]:
    return self.execute_actions(self.query())
```

![一次 step 的调用时序：模型返回命令，本地执行，输出和退出码写回对话](assets/architecture.svg)

[LLMModel](src/models/llm_model.py) 通过 LiteLLM 请求模型，[工具调用解析器](src/models/actions_toolcall.py) 从回复里取出命令和对应的 `tool_call_id`。接下来有两个细节会影响模型在下一轮看到的内容。

- **执行过的命令**会带回输出和退出码。[LocalEnvironment](src/environments/local.py) 每次都启动新的 shell，所以文件改动会保留，单独执行的 `cd` 不会影响下一条命令。需要切目录时，把两步写在一起，比如 `cd src && ls`。
- **被拒绝的命令**也有回复。[InteractiveAgent](src/agents/interactive.py) 会给对应的 `tool_call_id` 补一条 `action was not executed`，再附上你的反馈。这样模型就知道哪些命令没跑。

命令行每轮都会把消息写到 `trajectories/last_run.traj.json`。打开里面的 `messages`，就能按顺序对照模型的请求、命令输出和你的反馈。用 `-o` 指定文件名可以保留某次运行记录。

### 默认配置

提示词和运行限制都在 [src/config/default.yaml](src/config/default.yaml)。想试另一套参数，可以复制一份，用 `-c` 指定路径。

| 配置项 | 默认值 | 用途 |
| --- | ---: | --- |
| `agent.step_limit` | 20 | 每个任务最多调用模型的次数 |
| `agent.cost_limit` | 1.0 | 累计估算费用达到该值后停止请求，单位为美元 |
| `environment.timeout` | 30 | 单条命令的超时时间，单位为秒 |

## Python 调用

`build_agent()` 负责组装模型、执行环境和主循环。这里沿用命令行的 `.env` 和默认配置，开启执行前确认。

```python
import os
from pathlib import Path

from dotenv import load_dotenv

from src import package_dir
from src.run import build_agent, load_config

load_dotenv()
agent = build_agent(
    model_name=os.environ["MSWEA_MODEL_NAME"],
    config=load_config(package_dir / "config" / "default.yaml"),
    output_path=Path("trajectories/timeout.traj.json"),
    interactive=True,
)
result = agent.run("只跑 tests/test_env.py，解释哪条测试最耗时。")
print(result["exit_status"], result["submission"])
```

## 测试

```bash
python -m unittest discover -s tests -v
```

测试不需要 API Key。想跟一遍完整的主循环，可以看 [test_agent.py](tests/test_agent.py) 里的 `FakeModel`。它先模拟一次格式错误，接着让本机执行 `echo hello_from_agent`，最后提交结果。

## 源码教程

想从零跟一遍这个仓库的实现，可以按顺序读 [tutorial/](tutorial/README.md) 里的 5 节教程：

1. [01 · 先看懂全局：Coding Agent 到底在干嘛？](tutorial/01-what-is-an-agent.md)
2. [02 · 第一块积木：让 Python 安全地替 AI 敲命令](tutorial/02-run-commands-safely.md)
3. [03 · 第二块积木：和模型约定“只用 bash”](tutorial/03-talk-to-llm.md)
4. [04 · 把积木拼起来：主循环、异常控流与轨迹保存](tutorial/04-wire-the-loop.md)
5. [05 · 从能跑到好用：人工确认交互与实战调优](tutorial/05-interactive-and-tuning.md)
