class InterruptAgentFlow(Exception):
    """所有中断 agent 主循环的异常基类。
    与普通异常不同：它把“需要追加到历史对话的消息” 直接打包在self.messages中。
    """

    def __init__(self, *messages: dict):
        self.messages = messages
        super().__init__()


class Submitted(InterruptAgentFlow):
    """环境监测到任务提交信号时抛出（正常完成退出）。"""


class LimitsExceeded(InterruptAgentFlow):
    """超过步数上限（step_limit)或费用上限（cost_limit)时抛出"""


class TimeExceeded(LimitsExceeded):
    """超过总运行时长（wall_time_limit_seconds）时抛出"""


class UserInterruption(InterruptAgentFlow):
    """交互模式下，人类用户打断或拒绝执行某条命令时抛出"""


class FormatError(InterruptAgentFlow):
    """模型输出不符合约定格式时抛出"""
