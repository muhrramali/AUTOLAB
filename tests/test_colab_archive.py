from zipfile import ZipFile

from scripts.create_colab_archive import create_archive


def test_colab_archive_includes_project_but_excludes_private_files(tmp_path):
    root = tmp_path / "project"
    required_files = (
        "pyproject.toml",
        "requirements.txt",
        "README.md",
        "autolab/__init__.py",
        "notebooks/AutoLab_Colab.ipynb",
        "scripts/check_env.py",
        "tests/test_example.py",
        "docs/PORTALS.md",
        ".env.example",
        "data/synthetic/demo/manifest.json",
    )
    for relative in required_files:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("safe", encoding="utf-8")
    private_files = (
        ".env",
        "data/raw/portal/report.pdf",
        "data/interim/student.csv",
        "data/processed/private.json",
        "data/Lab-Artificats-solution/report.pdf",
        "models/model.bin",
        "results/report.json",
        ".venv/pyvenv.cfg",
        ".git/config",
    )
    for relative in private_files:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("private", encoding="utf-8")

    archive_path = tmp_path / "AutoLab-Colab.zip"
    count = create_archive(root, archive_path)

    with ZipFile(archive_path) as archive:
        names = set(archive.namelist())
    assert count == len(required_files)
    assert all(f"AutoLab/{path}" in names for path in required_files)
    assert not any(f"AutoLab/{path}" in names for path in private_files)
