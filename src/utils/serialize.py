from typing import Any

# 哨兵对象：用来区分“调用方没传这个键（UNSET）”和“调用方明确传了 None”
UNSET = object()


def recursive_merge(*dictionaries: dict | None) -> dict:
    """递归合并多个字典。

    规则：
    1. 排在后面的字典优先级更高（覆盖前面的同名键）。
    2. 如果新旧值都是 dict，则递归合并，而不是直接整块替换。
    3. 值为 UNSET 的键会被自动跳过；传入 None 字典会被忽略。
    """
    if not dictionaries:
        return {}
    result: dict[str, Any] = {}
    for d in dictionaries:
        if d is None:
            continue
        for key, value in d.items():
            if value is UNSET:
                continue
            if (
                key in result
                and isinstance(result[key], dict)
                and isinstance(value, dict)
            ):
                result[key] = recursive_merge(result[key], value)
            elif isinstance(value, dict):
                # 即便之前没有这个 key，也递归处理一遍，把嵌套字典里的 UNSET 过滤掉
                result[key] = recursive_merge(value)
            else:
                result[key] = value
    return result
