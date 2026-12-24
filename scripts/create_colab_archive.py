"""Create a Colab-ready source archive without secrets or private datasets."""
from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REQUIRED_FILES = (
    "pyproject.toml",
    "requirements.txt",
    "README.md",
    "autolab/__init__.py",
    "notebooks/AutoLab_Colab.ipynb",
    "scripts/check_env.py",
)
REQUIRED_DIRECTORIES = (
    "tests",
    "docs",
)
EXCLUDED_PARTS = {
    ".git",
    ".venv",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".tox",
    "__pycache__",
    ".ipynb_checkpoints",
    "models",
    "results",
    "dist",
}
EXCLUDED_DATA_DIRS = {"raw", "interim", "processed"}


def _should_exclude(relative_path: Path) -> bool:
    parts = relative_path.parts
    if any(part in EXCLUDED_PARTS for part in parts):
        return True
    if (
        len(parts) >= 2
        and parts[0] == "data"
        and (
            parts[1] in EXCLUDED_DATA_DIRS
            or parts[1] == "Lab-Artificats-solution"
        )
    ):
        return True
    name = relative_path.name
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return True
    return relative_path.suffix in {".pyc", ".pyo"}


def create_archive(root: Path, output: Path) -> int:
    """Write a verified source archive and return the number of included files."""
    root = root.resolve()
    output = output.resolve()
    missing = [
        relative
        for relative in (*REQUIRED_FILES, *REQUIRED_DIRECTORIES)
        if not (root / relative).exists()
    ]
    if missing:
        raise FileNotFoundError(
            "Project is incomplete; required paths are missing: "
            + ", ".join(missing)
        )

    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative_path = path.relative_to(root)
        if path.resolve() == output or _should_exclude(relative_path):
            continue
        files.append((path, relative_path))

    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for path, relative_path in files:
            archive.write(path, Path("AutoLab") / relative_path)

    with ZipFile(output) as archive:
        names = set(archive.namelist())
        required_entries = {f"AutoLab/{path}" for path in REQUIRED_FILES}
        if not required_entries.issubset(names):
            raise RuntimeError("The generated archive is missing required project files.")
        if any(
            not any(name.startswith(f"AutoLab/{directory}/") for name in names)
            for directory in REQUIRED_DIRECTORIES
        ):
            raise RuntimeError("The generated archive is missing required project directories.")
        if any(
            name == "AutoLab/.env"
            or name.startswith(
                (
                    "AutoLab/data/raw/",
                    "AutoLab/data/interim/",
                    "AutoLab/data/processed/",
                    "AutoLab/data/Lab-Artificats-solution/",
                    "AutoLab/models/",
                    "AutoLab/results/",
                )
            )
            for name in names
        ):
            raise RuntimeError("The archive unexpectedly contains private or generated data.")
    return len(files)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Package AutoLab source for the Colab setup notebook."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "dist" / "AutoLab-Colab.zip",
        help="archive path (default: dist/AutoLab-Colab.zip)",
    )
    args = parser.parse_args()
    count = create_archive(PROJECT_ROOT, args.output)
    print(f"Created {args.output.resolve()} with {count} project files.")
    print("Excluded .env, local environments, models, generated results, and private data.")


if __name__ == "__main__":
    main()
