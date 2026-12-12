# mini-agent 5 节入门教程

这 5 节文档带你由浅入深看懂整个项目：**先看懂 25 行代码里的 Agent 本质，再拆出“手”和“翻译官”两块积木，接着把它们拼成主循环，最后加上人工确认与实战调优。**

每一节只解决一个问题，不提前抛后面才用到的概念。

## 先确认本地测试能跑通

下面这组测试用本地模拟对象替代云端大模型，不用配置 API Key 也能跑：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

看到 `Ran 11 tests ... OK` 就可以开始看了。

## 课程目录（建议按顺序阅读）

| 节次 | 这一节解决什么问题 | 只看这几个文件 | 视频 / 文章链接 |
| :--- | :--- | :--- | :--- |
| [01](./01-what-is-an-agent.md) | 先看懂全局：Coding Agent 到底在干嘛？ | `src/` 目录分工 | 待补充 |
| [02](./02-run-commands-safely.md) | 第一块积木：让 Python 安全地替 AI 敲命令 | [local.py](../src/environments/local.py) / [default.yaml](../src/config/default.yaml) | 待补充 |
| [03](./03-talk-to-llm.md) | 第二块积木：和模型约定“只用 bash” | [actions_toolcall.py](../src/models/actions_toolcall.py) / [llm_model.py](../src/models/llm_model.py) | 待补充 |
| [04](./04-wire-the-loop.md) | 把积木拼起来：主循环、异常控流与轨迹保存 | [exceptions.py](../src/exceptions.py) / [default.py](../src/agents/default.py) / [protocols.py](../src/protocols.py) / [run.py](../src/run.py) | 待补充 |
| [05](./05-interactive-and-tuning.md) | 从能跑到好用：人工确认交互与真机实战调优 | [interactive.py](../src/agents/interactive.py) / [default.yaml](../src/config/default.yaml) | 待补充 |

