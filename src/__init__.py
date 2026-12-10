import sys
from pathlib import Path

from src.protocols import Agent, Environment, Model

__version__ = "0.1.0"

# PyInstaller 单文件 .exe 运行时会设置 sys.frozen=True，并把打包进去的资源解压到 sys._MEIPASS
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    package_dir = Path(sys._MEIPASS) / "src"
else:
    package_dir = Path(__file__).resolve().parent

__all__ = [
    "Agent",
    "Model",
    "Environment",
    "package_dir",
    "__version__",
]
