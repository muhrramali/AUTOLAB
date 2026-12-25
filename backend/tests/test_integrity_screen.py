from app.modules.integrity.screen import repetition_likelihood, screen_artifacts


def test_repetition_signal_is_not_reported_as_ai_authorship():
    repetitive = "lab data method " * 30
    assert repetition_likelihood(repetitive) is not None
    flags = screen_artifacts(
        [{"artifact_id": "artifact-1", "submission_id": "submission-1", "text": repetitive}],
        [],
    )

    assert len(flags) == 1
    assert flags[0].kind == "repetition"
    assert "not a probability of AI authorship" in flags[0].note


def test_short_text_does_not_get_repetition_flag():
    flags = screen_artifacts(
        [{"artifact_id": "artifact-1", "submission_id": "submission-1", "text": "Short lab report text."}],
        [],
    )

    assert flags == []
