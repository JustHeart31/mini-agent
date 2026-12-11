import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def build() -> None:
    """使用 PyInstaller 将 mini-agent 打包成单文件可执行程序（Linux 二进制 / Windows .exe）。"""
    # --add-data 的分隔符：Linux/macOS 是 ":"，Windows 是 ";"（os.pathsep 会自动适配）
    config_data = f"{ROOT / 'src' / 'config' / 'default.yaml'}{os.pathsep}src/config"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",  # 打成单个独立文件，方便发给别人
        "--console",  # 双击时自动弹出终端窗口（不隐藏）
        "--clean",  # 打包前清理旧缓存，防止残留报错
        "--name",
        "mini-agent",  # 输出文件名（Windows 自动变成 mini-agent.exe）
        "--add-data",
        config_data,  # 把默认 YAML 模板打进包里
        "--collect-all",
        "litellm",  # 带上 litellm 的动态子模块（含懒加载/rust_bridge）与内置 JSON 数据
        "--collect-data",
        "certifi",  # 带上 HTTPS 根证书，防止部分 Windows 报 SSL 错
        "--collect-data",
        "tiktoken",  # 带上 token 分词器数据文件
        "--collect-submodules",
        "tiktoken_ext",  # 防止动态加载 tiktoken_ext.openai_public 找不到
        "--collect-data",
        "rich",  # 带上 rich 终端渲染所需数据
        str(ROOT / "entry.py"),
    ]

    print("Running PyInstaller:")
    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)
    print("\nBuild finished! Output is in dist/.")


if __name__ == "__main__":
    build()
