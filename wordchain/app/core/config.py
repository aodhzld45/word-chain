from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # project/app/core -> project
STATIC_DIR = BASE_DIR / "static"