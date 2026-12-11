import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def prepare_icon() -> Path | None:
    """Convert assets/icon.png into a multi-resolution build/icon.ico for Windows."""
    png_path = ROOT / "assets" / "icon.png"
    if not png_path.is_file():
        return None

    try:
        from PIL import Image
    except ImportError as e:
        if sys.platform == "win32":
            raise RuntimeError("Pillow is required on Windows to generate icon.ico: pip install pillow") from e
        print("Warning: Pillow is not installed; skipping icon.ico generation on non-Windows host.")
        return None

    build_dir = ROOT / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    ico_path = build_dir / "icon.ico"
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    with Image.open(png_path) as img:
        img.convert("RGBA").save(ico_path, format="ICO", sizes=sizes)
    print(f"Generated Windows icon: {ico_path}")
    return ico_path


def build(mode: str = "onefile") -> None:
    """Build mini-agent into a standalone executable (onefile) or directory bundle (onedir)."""
    # --add-data separator: ":" on POSIX, ";" on Windows (os.pathsep adapts automatically)
    config_data = f"{ROOT / 'src' / 'config' / 'default.yaml'}{os.pathsep}src/config"
    icon_path = prepare_icon()

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        f"--{mode}",
        "--console",  # Open a console window on double-click
        "--clean",
        "--noconfirm",
        "--name",
        "mini-agent",
        "--add-data",
        config_data,
        "--collect-all",
        "litellm",
        "--collect-data",
        "certifi",
        "--collect-data",
        "tiktoken",
        "--collect-submodules",
        "tiktoken_ext",
        "--collect-data",
        "rich",
    ]
    if sys.platform == "win32" and icon_path is not None:
        cmd.extend(["--icon", str(icon_path)])

    cmd.append(str(ROOT / "entry.py"))

    print("Running PyInstaller:")
    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)
    print("\nBuild finished! Output is in dist/.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Package mini-agent with PyInstaller.")
    parser.add_argument(
        "--mode",
        choices=["onefile", "onedir"],
        default="onefile",
        help="PyInstaller packaging mode: 'onefile' (portable) or 'onedir' (for installer).",
    )
    args = parser.parse_args()
    build(mode=args.mode)


if __name__ == "__main__":
    main()
