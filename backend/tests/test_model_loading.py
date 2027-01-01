from app.config import settings
from app.vision import analyser


def test_a_model_that_arrives_late_is_used(tmp_path, monkeypatch):
    """In Docker the API starts while the worker is still downloading the model."""
    target = tmp_path / "model.onnx"
    monkeypatch.setattr(settings, "model_path", target)
    monkeypatch.setattr(analyser, "_clip", None)
    monkeypatch.setattr(analyser, "ClipAnalyser", lambda path: ("loaded", path))
    assert not analyser.get_analyser().classifies
    target.touch()
    assert analyser.get_analyser() == ("loaded", target)
    assert analyser.get_analyser() is analyser.get_analyser()  # loaded once
