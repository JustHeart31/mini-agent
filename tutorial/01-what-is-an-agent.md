# 01 · 先看懂全局：Coding Agent 到底在干嘛？

刚开始接触 Agent 时，最容易被各种新词绕晕：Tool Calling、Trajectory、Protocol、状态机。

其实剥掉这些外壳，**Coding Agent 干的事情和普通聊天机器人只有一处区别：它不仅会说话，还会帮你敲命令，并且能看到命令的运行结果。**

## 1. 用一个具体例子看懂主流程

假设你给它派了个小任务：**“数一下当前目录有几个 Python 文件。”**

大模型住在云端服务器上，摸不到你的电脑。所以整个过程其实是一个“传话游戏”：

```text
你提需求："数一下当前目录有几个 Python 文件"
    │
    ▼
1. Python 把需求发给大模型
    │
    ▼
2. 模型想了想，不直接猜数字，而是回复："帮我跑一条 bash 命令：find . -name '*.py'"
    │
    ▼
3. 你的电脑在本地跑完这条命令，拿到结果（比如共 14 行）
    │
    ▼
4. Python 把运行结果发回给大模型
    │
    ▼
5. 模型看到输出，确认任务做完了，给出最终答案："当前目录共有 14 个 Python 文件。"
```

如果任务更复杂（比如修一个 Bug），它就多转几圈：先 `ls` 看目录，再 `cat` 读代码，再改文件，再跑 `unittest`；测试没过就继续看报错再改，直到通过为止。

## 2. 如果写成最土的 Python 脚本，其实只有 25 行

先别急着看仓库里十几个文件。上面那个流程写成最原始的 Python 代码，核心就长这样（伪代码示意）：

```python
messages = [
    {"role": "system", "content": "你是一个编程助手，可以用 bash 工具在电脑上执行命令。"},
    {"role": "user", "content": "数一下当前目录有几个 Python 文件"},
]

while True:
    # 1. 问大模型下一步要干嘛
    reply = call_llm(messages, tools=[BASH_TOOL])
    messages.append(reply)

    # 2. 如果模型没再要求执行命令，说明它答完了，结束循环
    if not reply.tool_calls:
        print(reply.content)
        break

    # 3. 否则在本机执行它给的 bash 命令，把屏幕输出装进消息里继续发给它
    for call in reply.tool_calls:
        cmd = parse_command(call)
        output = run_bash_command(cmd)
        messages.append({"role": "tool", "tool_call_id": call.id, "content": output})
```

先记住这个 `while True` 骨架——**后面所有 4 节课，全部是在把这 25 行代码做稳、做好用。**

## 3. 为什么只给模型一个 `bash` 工具就够了？

很多教程一上来会给模型写七八个工具：`read_file`、`write_file`、`edit_file`、`grep`、`list_dir`……

`mini-agent` 故意反过来：**只留一个 `bash`**。

因为现代大模型早就精通 `ls`、`find`、`grep`、`sed` 和 `python`。把这些零散工具全部交回给 Shell，代码量立刻少了一大半，也不用替模型维护一堆容易出错的文件行号参数。

## 4. 既然 25 行能跑，为什么要拆成 `src/` 里的这些目录？

因为真拿到自己电脑上用，25 行玩具版马上会遇到三个现实问题：
- 模型敲了个死循环命令卡死了怎么办？
- 网断了、API 返回格式抽风、或者模型不停乱花钱怎么办？
- 执行 `rm -rf` 之前能不能先停下来问我一声？

为了各管各的事、互不干扰，仓库把上面的 25 行拆成了 3 个核心文件夹，加上 1 份配置和 1 个入口：

- `src/environments/`（**手**）：专门负责在本机安全地跑 bash 命令（第 02 节）。
- `src/models/`（**翻译官**）：专门负责跟云端大模型说话、失败重试、拆出命令（第 03 节）。
- `src/agents/`（**总管**）：专门负责跑 `while True` 主循环、算步数和花费、保存聊天记录（第 04、05 节）。
- `src/config/default.yaml`：存放给模型的提示词和各种限制参数，改提示词不用动 Python 代码。
- `src/run.py`：命令行启动入口，把上面几块拼在一起。

## 动手试一下

在读源码前，先确认你的本地环境和离线测试能正常跑通：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

看到 11 个测试全部 `ok`，就可以进入下一节，亲手看看 Agent 的“手”是怎么写的。

---

[返回目录](./README.md) · [下一篇：02 · 第一块积木：让 Python 安全地替 AI 敲命令](./02-run-commands-safely.md)
