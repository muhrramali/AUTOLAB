"""GUI construction test: the Blocks app must build without launching."""
import pytest

gradio = pytest.importorskip("gradio")

from autolab.gui.app import build_app  # noqa: E402


def test_build_app():
    demo = build_app()
    assert demo is not None
    # Blocks collects children; ensure the tabs were actually created
    assert len(getattr(demo, "blocks", {})) > 10


def test_env_check_runs():
    from autolab.gui.app import _env_check
    rows, md = _env_check()
    assert any(r[0] == "python" for r in rows)
    assert "calibration" in md.lower()
