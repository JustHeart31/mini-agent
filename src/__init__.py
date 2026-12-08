from pathlib import Path

from src.protocols import Agent, Environment, Model

__version__ = "0.1.0"
package_dir = Path(__file__).resolve().parent

__all__ = [
    "Agent",
    "Model",
    "Environment",
    "package_dir",
    "__version__",
]
