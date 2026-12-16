"""Detector math tests with FAKE language models (no downloads needed).

These validate the Fast-DetectGPT and Binoculars scoring pipelines
(index alignment, batching, direction of the scores) against analytically
known toy distributions. Real-model smoke tests run on Colab.
Skipped automatically when torch is not installed.
"""
import math

import pytest

np = pytest.importorskip("numpy")
torch = pytest.importorskip("torch")

from autolab.detection.fast_detect_gpt import FastDetectGPT  # noqa: E402
from autolab.detection.binoculars import Binoculars  # noqa: E402


class _Out:
    def __init__(self, logits):
        self.logits = logits


class UniformLM:
    """Every token equally likely (vocab V)."""

    device = "cpu"

    def __init__(self, V):
        self.V = V

    def __call__(self, input_ids=None, **kw):
        B, L = input_ids.shape
        return _Out(torch.zeros(B, L, self.V))


class OneHotLM:
    """Predicts the ACTUAL next token with probability 1 (needs full ids)."""

    device = "cpu"

    def __init__(self, V):
        self.V = V

    def __call__(self, input_ids=None, **kw):
        B, L = input_ids.shape
        logits = torch.full((B, L, self.V), -1e9)
        for b in range(B):
            for i in range(L - 1):
                logits[b, i, input_ids[b, i + 1]] = 0.0
        return _Out(logits)


class BiasedLM:
    """Gives token `fav` a high logit; others low."""

    device = "cpu"

    def __init__(self, V, fav, bias=8.0):
        self.V, self.fav, self.bias = V, fav, bias

    def __call__(self, input_ids=None, **kw):
        B, L = input_ids.shape
        logits = torch.zeros(B, L, self.V)
        logits[..., self.fav] = self.bias
        return _Out(logits)


class _Enc(dict):
    """dict that mimics HF BatchEncoding's .to(device)."""

    def to(self, device):
        return self


class FakeTok:
    def __init__(self, ids):
        self.ids = ids
        self.pad_token = "<pad>"
        self.eos_token = "<eos>"
        self.eos_token_id = 0

    def __call__(self, text, **kw):
        return _Enc(input_ids=torch.tensor([self.ids]))

    def decode(self, ids):
        return "prompt"


class FakeCond:
    """Condition model that always 'generates' `fill` tokens."""

    device = "cpu"

    def __init__(self, fill=3):
        self.fill = fill

    def generate(self, input_ids=None, **kw):
        n = kw.get("num_return_sequences", 1)
        B, L = input_ids.shape
        return torch.full((n, L + 64), self.fill, dtype=torch.long)


# --------------------------------------------------------------------- #
def _make_fdg(tok_ids, scoring, reference, n_samples=3, fill=3):
    fdg = FastDetectGPT.__new__(FastDetectGPT)
    fdg.device = "cpu"
    fdg.n_samples = n_samples
    fdg.max_length = 128
    fdg.tok_cond = FakeTok(tok_ids)
    fdg.m_cond = FakeCond(fill=fill)
    fdg.tok_scor = fdg.tok_ref = None
    fdg.m_scor = scoring
    fdg.m_ref = reference
    fdg._shared_vocab = True
    return fdg


def test_fdg_response_loglik_uniform():
    fdg = _make_fdg(list(range(1, 13)), UniformLM(20), UniformLM(20))
    prompt = torch.tensor([[1, 2, 3, 4, 5, 6]])
    resp = torch.tensor([[7, 8, 9, 10, 11, 12]])
    ll = fdg._response_loglik(fdg.m_scor, None, prompt, resp)
    assert torch.isclose(ll[0], torch.tensor(-6 * math.log(20)), atol=1e-4)


def test_fdg_ai_like_text_scores_positive():
    # scoring model loves token 7 (the actual response); reference uniform;
    # sampled responses are token 3 (unloved) -> v(x) > E[v(y)] -> AI-like
    ids = [1, 2, 3, 4, 5, 6, 7, 7, 7, 7, 7, 7]
    fdg = _make_fdg(ids, BiasedLM(20, fav=7), UniformLM(20), fill=3)
    assert fdg.score("dummy") > 0


def test_fdg_human_like_text_scores_negative():
    # condition model samples the model-typical token 7, but the actual
    # response is the unloved token 3 -> v(x) < E[v(y)] -> human-like
    ids = [1, 2, 3, 4, 5, 6, 3, 3, 3, 3, 3, 3]
    fdg = _make_fdg(ids, BiasedLM(20, fav=7), UniformLM(20), fill=7)
    assert fdg.score("dummy") < 0


def test_fdg_on_manifold_text_scores_near_zero():
    # actual response equals the sampled token for both models -> gap ~ 0
    ids = [1, 2, 3, 4, 5, 6, 3, 3, 3, 3, 3, 3]
    fdg = _make_fdg(ids, UniformLM(20), UniformLM(20), fill=3)
    assert abs(fdg.score("dummy")) < 1e-4


# --------------------------------------------------------------------- #
def _make_binoc(performer, observer, ids=(1, 2, 3, 4, 5, 6, 7, 8)):
    b = Binoculars.__new__(Binoculars)
    b.device = "cpu"
    b.max_length = 64
    b.tok = b.tok_obs = FakeTok(list(ids))
    b.m_performer = performer
    b.m_observer = observer
    return b


def test_binoculars_uniform_models_ratio_one():
    b = _make_binoc(UniformLM(10), UniformLM(10))
    assert b.score("x") == pytest.approx(1.0)


def test_binoculars_onehot_observer_is_ai_like():
    # observer = one-hot (ppl 1), performer = uniform (xplp V) -> ratio 1/V
    V = 10
    b = _make_binoc(UniformLM(V), OneHotLM(V))
    assert b.score("x") == pytest.approx(1.0 / V)


def test_binoculars_direction_lower_is_ai():
    ai = _make_binoc(UniformLM(10), OneHotLM(10)).score("x")
    human = _make_binoc(UniformLM(10), UniformLM(10)).score("x")
    assert ai < human


def test_binoculars_too_short_raises():
    b = _make_binoc(UniformLM(10), UniformLM(10), ids=(1, 2))
    with pytest.raises(ValueError):
        b.score("x")
