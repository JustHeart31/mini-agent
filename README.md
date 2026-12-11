<div align="center">
  <img src="assets/logo.png" alt="mini-agent" width="520" />
  <br /><br />
  <p>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" /></a>
    <img src="https://img.shields.io/badge/Code-~1.1k%20LOC-10b981?style=flat-square" alt="Lines of code" />
    <img src="https://img.shields.io/badge/Tests-11%20passing-22c55e?style=flat-square" alt="Tests" />
    <a href="https://github.com/SWE-agent/mini-swe-agent"><img src="https://img.shields.io/badge/Inspired%20by-mini--swe--agent-6366f1?style=flat-square" alt="Inspired by mini-swe-agent" /></a>
  </p>
  <p>
    <a href="#快速开始">快速开始</a> &nbsp;·&nbsp;
    <a href="#整体结构">整体结构</a> &nbsp;·&nbsp;
    <a href="#作为-python-库调用">Python 调用</a> &nbsp;·&nbsp;
    <a href="#交互模式">交互模式</a> &nbsp;·&nbsp;
    <a href="#运行测试">运行测试</a>
  </p>
</div>

<br />

参考 [mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent) 从零写的极简 Coding Agent。没有重型框架封装，不造十几个读写文件工具，只给模型一个无状态 `bash` 通道；整个 `src/` 一共约 1,100 行，方便直接读完源码、按自己想法改。

<div align="center">
  <img src="assets/demo.svg" alt="Interactive CLI demo" width="820" />
</div>

---

## 快速开始

### 方式一：下载桌面安装包 / 绿色版（推荐 Windows 用户）

无需预先安装 Python 或 Git，前往 [Releases 页面](https://github.com/JustHeart31/mini-agent/releases) 下载对应版本：

| 文件 | 适用场景 | 说明 |
| :--- | :--- | :--- |
| `mini-agent-setup-x64.exe` | **Windows 安装向导（推荐）** | 一键安装，带桌面图标与开始菜单快捷方式、可选加入 `PATH` 全局命令行、启动更快，支持控制面板标准卸载；配置保存在 `~/.mini-agent/.env`，升级不丢失 |
| `mini-agent-windows-portable.exe` | Windows 绿色便携版 | 单文件免安装，直接双击即可弹出终端；若同级目录放 `.env` 则优先读取 |
| `mini-agent-linux` | Linux x64 单文件版 | `chmod +x mini-agent-linux && ./mini-agent-linux` 运行 |
| `SHA256SUMS.txt` | 校验文件 | 可用于核对安装包完整性 |

> 首次在 Windows 上打开安装向导时，如弹出 SmartScreen 未知发布者提示，点「更多信息 → 仍要运行」即可。首次运行会进入引导向导，按提示填入 API Key 和模型名即可使用。

### 方式二：从源码运行

#### 1. 安装

```bash
git clone https://github.com/JustHeart31/mini-agent.git
cd mini-agent

python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

#### 2. 配置 `.env`

在项目根目录创建 `.env`（已被 `.gitignore` 忽略）：

```dotenv
# OpenAI 或任意 OpenAI 兼容中转站（DeepSeek / OneAPI / 硅基流动等）
OPENAI_API_KEY=sk-your-key-here
OPENAI_API_BASE=https://your-api-base/v1
MSWEA_MODEL_NAME=openai/your-model-name
```

直连官方接口时去掉 `OPENAI_API_BASE`，按 [LiteLLM Provider 文档](https://docs.litellm.ai/docs/providers) 填写对应前缀即可（如 `deepseek/deepseek-chat`、`anthropic/claude-sonnet-4-5`）。

#### 3. 运行

```bash
# 彩色交互模式：执行每条命令前先确认，支持中途 Ctrl+C 纠偏和追问
python -m src.run -i -t "运行当前项目的全部单元测试，并汇报结果"

# 静默后台模式：适合脚本调用，每轮自动把轨迹写入 trajectories/last_run.traj.json
python -m src.run -t "列出当前目录的 Python 文件，用一句话总结项目内容"
```

---

## 整体结构

核心拆成三个松耦合的 `Protocol`（`src/protocols.py`），不强制继承：想把本地执行换成 Docker 沙箱，只要实现 `Environment` 的 3 个方法即可。

<div align="center">
  <img src="assets/architecture.svg" alt="Architecture overview" width="820" />
</div>

<br />

| 文件 | 行数 | 说明 |
| :--- | :---: | :--- |
| [`src/protocols.py`](src/protocols.py) | 52 | `Model` / `Environment` / `Agent` 三个结构化接口 |
| [`src/exceptions.py`](src/exceptions.py) | 28 | `InterruptAgentFlow` 异常体系（`Submitted`、`LimitsExceeded`、`FormatError` 等） |
| [`src/environments/local.py`](src/environments/local.py) | 121 | 无状态子进程执行、`os.killpg` 超时杀进程组、检测提交信号 |
| [`src/models/actions_toolcall.py`](src/models/actions_toolcall.py) | 117 | `bash` 工具 schema、解析 `tool_calls`、渲染 Observation 并对齐 `tool_call_id` |
| [`src/models/llm_model.py`](src/models/llm_model.py) | 150 | LiteLLM 请求封装、退避重试、发前剥离 `extra` 字段、费用统计 |
| [`src/agents/default.py`](src/agents/default.py) | 223 | `DefaultAgent` 主循环、Jinja2 模板渲染、步数/花费/时长护栏、JSON 轨迹保存 |
| [`src/agents/interactive.py`](src/agents/interactive.py) | 187 | 继承 `DefaultAgent`，仅覆写 4 个钩子加上终端渲染、命令确认与人工模式 |
| [`src/config/default.yaml`](src/config/default.yaml) | 62 | Prompt 模板、防卡死环境变量（`PAGER=cat` 等）、超长输出自动截断（10k 字符） |
| [`src/run.py`](src/run.py) | 121 | 命令行入口，拼装三层组件 |
| [`src/utils/serialize.py`](src/utils/serialize.py) | 35 | `recursive_merge` 递归合并嵌套字典 |

---

## 作为 Python 库调用

除了命令行，也可以直接在自己的脚本里拼装使用：

```python
from pathlib import Path
from src import package_dir
from src.run import build_agent, load_config

config = load_config(package_dir / "config" / "default.yaml")
agent = build_agent(
    model_name="openai/gpt-4o-mini",
    config=config,
    output_path=Path("trajectories/custom.traj.json"),
)
result = agent.run("检查 tests/ 目录并确保所有测试通过")
print(result["exit_status"], result["submission"])
```

---

## 交互模式

启动时加上 `-i`（或 `--mode confirm|yolo|human`）即可进入交互模式。任意提示符下支持以下斜杠指令实时切换：

| 指令 | 效果 |
| :--- | :--- |
| `Enter` | 确认执行当前命令（或在任务完成时确认退出） |
| 输入任意文字 | 拒绝执行并将这段话作为反馈发给模型（或在完成时追加新任务） |
| `/y` | 切换到 `yolo` 模式，后续命令自动执行不再确认 |
| `/c` | 切回 `confirm` 模式，逐条确认命令 |
| `/u` | 切换到 `human` 模式，由自己直接敲 bash 命令（结果照常记入上下文） |
| `/h` | 显示当前模式与快捷指令说明 |
| `Ctrl + C` | 暂停当前步骤并插话指导，不直接退出进程 |

<details>
<summary><strong>实现里的几个取舍与细节</strong></summary>

- **为什么不做持久化 Shell 会话？** 持久化 PTY 很容易因为交互式命令卡死或输出控制符乱码。每步起新子进程 + 超时 `os.killpg` 杀掉整个进程组，虽然 `cd` 不跨步保留，但稳定得多，也方便后续替换成 `docker exec`。
- **为什么用异常驱动主循环？** 像交卷（`Submitted`）、超预算（`LimitsExceeded`）、格式不对（`FormatError`）、人工打断（`UserInterruption`）都直接把要追加的消息带在异常对象里，`run()` 捕获后写入 `self.messages`，只要最后一条 `role == "exit"` 就自然结束。
- **为什么 `execute_actions` 要包一层 `finally`？** 人工拒绝命令时虽然没有执行任何命令，但 OpenAI/DeepSeek 协议要求每个 `tool_call_id` 后面必须紧跟一条 `role="tool"` 回信；`finally` 会自动补齐 `"action was not executed"` 占位消息，防止下一轮请求报错。
- **为什么保留 `extra` 字段？** 每条消息的原始 API 响应、解析出的命令、花费和时间戳都挂在 `extra` 下；发给模型前 `_prepare_messages_for_api()` 一行剥离，落盘时原样保存，`self.messages` 本身就是完整可复现的轨迹日志。

</details>

---

## 运行测试

单元测试全部离线运行（用 `FakeModel` 和 `SimpleNamespace` 模拟模型返回），不需要配置 API Key：

```bash
python -m unittest discover -s tests -v
```

---

## 致谢

项目设计与实现思路主要参考 [SWE-agent/mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent)。
