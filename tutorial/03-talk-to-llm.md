# 03 · 第二块积木：和模型约定“只用 bash”

上一节做好了本地干活的“手”（`LocalEnvironment`）：它吃进去 `{"command": "..."}`，吐出来 `{output, returncode, exception_info}`。

但云端大模型 API 不直接认识我们自定义的字典格式。这一节专门造中间的“翻译官”，对应两个文件：
- [actions_toolcall.py](../src/models/actions_toolcall.py)：负责工具定义、拆解模型回复、把执行结果写回给模型。
- [llm_model.py](../src/models/llm_model.py)：负责发网络请求、自动重试和算钱。

按一次真实请求的时间顺序，一共就 4 步。

## 第 1 步：告诉模型你手里有什么工具

打开 [actions_toolcall.py](../src/models/actions_toolcall.py#L9-L25)，发给大模型的工具说明书 `BASH_TOOL` 只有这一个函数定义：名字叫 `bash`，必填参数只有一个字符串 `command`。以后模型如果想在电脑上操作，就必须按这个格式发起工具调用。

## 第 2 步：发请求前删掉私密笔记，顺便加上重试

在 `mini-agent` 里，聊天记录每条消息都会挂一个 `"extra"` 字段，用来记花费、时间戳、原始 API 响应等内部信息。但 OpenAI / DeepSeek 接口不认识 `"extra"`，发出去会报错。

所以 [LLMModel._prepare_messages_for_api()](../src/models/llm_model.py#L48-L50) 在发送前做了一次极简清洗：

```python
def _prepare_messages_for_api(self, messages: list[dict]) -> list[dict]:
    """发给大模型 API 前，把每条消息里我们内部私用的 extra 字段剥离掉。"""
    return [{k: v for k, v in msg.items() if k != "extra"} for msg in messages]
```

真正发请求时，[`_query_with_retry()`](../src/models/llm_model.py#L61-L75) 会用 `litellm.completion` 屏蔽各家模型接口的差异：遇到网络抖动或临时限流时按 `1 秒 -> 2 秒` 自动重试；但如果遇到 API Key 错误、模型名不存在这类硬错误（列在 `abort_exceptions` 里），重试没意义，直接抛出报错。

## 第 3 步：收到回复后，把命令安全拆出来

大模型回了消息，[`parse_toolcall_actions()`](../src/models/actions_toolcall.py#L28-L75) 开始“质检拆包”：

1. 模型是不是完全没调用工具，只是纯聊天回了一段话？
2. 调用的工具名字是不是 `bash`？
3. 参数是不是合法 JSON，而且里面真的有 `"command"` 字段？

只要三项有一项不合格，它就会抛出 `FormatError`——里面附带一条 `role="user"` 的报错提示（例如“你忘记调用 bash 工具了”），让外层主循环发回给模型自我纠正。

注意看 [LLMModel.query()](../src/models/llm_model.py#L105-L110) 里的一个细心处理：

```python
        try:
            actions = self._parse_actions(response)
        except FormatError as e:
            # 即使格式错了，API 钱已经扣了，把花费挂在异常消息里让 Agent 照常记账
            e.messages[0]["extra"].update(cost_output)
            raise
```

哪怕模型答非所问没按格式来，刚才那次 API 请求依然花掉了 Token，所以必须先挂上费用再把异常往外抛。

## 第 4 步：命令跑完后，把输出包装成回信

命令交给上一节的 `LocalEnvironment` 跑完后，拿回一个 `outputs` 列表。接下来 [`format_toolcall_observation_messages()`](../src/models/actions_toolcall.py#L78-L117) 负责把它们变成模型能看懂的 `role="tool"` 消息。

这里顺便解决了两个实际工程问题：

1. **大日志截断**：在 [default.yaml](../src/config/default.yaml#L43-L63) 的 `observation_template` 里用 Jinja2 做了判断——如果某条命令吐出超过 10,000 个字符（比如误 `cat` 了大文件），只保留前 5,000 字和后 5,000 字，防止一次把上下文窗口撑爆。
2. **补齐占位结果**：看函数开头的这两行（[actions_toolcall.py](../src/models/actions_toolcall.py#L88-L94)）：
   ```python
   not_executed = {
       "output": "",
       "returncode": -1,
       "exception_info": "action was not executed",
   }
   padded_outputs = outputs + [not_executed] * (len(actions) - len(outputs))
   ```
   OpenAI/DeepSeek 协议要求：模型上一轮发了几个 `tool_call_id`，下一轮就必须回几条对应的 `role="tool"` 消息。如果模型一次发了 2 条命令，但第 1 条执行完或者被跳过导致只产出 1 个甚至 0 个输出，这行代码会自动把缺的位置补齐成 `action was not executed`（第 05 节加人工确认功能时会直接用到这个保护）。

## 动手试一下

打开 [test_model.py](../tests/test_model.py) 看一下它是怎么用 `SimpleNamespace` 伪造大模型返回的 `tool_calls`、并测出 `padded_outputs` 自动补齐效果的，然后运行：

```bash
python -m unittest tests/test_model.py -v
```

---

[上一篇：02 · 第一块积木：让 Python 安全地替 AI 敲命令](./02-run-commands-safely.md) · [返回目录](./README.md) · [下一篇：04 · 把积木拼起来：主循环、异常控流与轨迹保存](./04-wire-the-loop.md)
