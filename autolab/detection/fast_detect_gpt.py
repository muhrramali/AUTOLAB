"""Fast-DetectGPT: efficient zero-shot detection via conditional probability
curvature.

Reference: Bao, G. et al., "Fast-DetectGPT: Efficient Zero-Shot Detection of
LLM-Generated Text via Conditional Probability Curvature", ICLR 2024
(arXiv:2310.05130).

Idea
----
AI-generated text sits at a local maximum of the source model's probability
relative to a reference model. Instead of perturbing the document with an
external paraphraser (DetectGPT), Fast-DetectGPT samples responses from a
small *condition* model p_c conditioned on a prefix of the document, then
compares the scoring/reference log-likelihood gap of the actual document
with the gap of those sampled responses:

    T(x) = [ LL_s(x) - LL_r(x) ] - E_{y ~ p_c(.|prefix)}[ LL_s(y) - LL_r(y) ]

Higher T(x) => more AI-like. If the document itself was machine-generated
it sits on the model manifold, so the scoring model likes it far more than
the reference model does, compared with typical sampled continuations.

Implementation notes
--------------------
* The document is split into a prompt (prefix) and a response (remainder);
  sampled responses are forced to the SAME length as the actual response so
  the log-likelihood sums are directly comparable.
* Hyperparameters (n_samples, max_length, model choices) come from
  autolab/config.py presets and are deliberately conservative for free-tier
  GPUs. They are tunable; thresholds MUST be calibrated locally.
* All models are free Hugging Face checkpoints.
"""
from __future__ import annotations

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from transformers import __version__ as _tf_version

try:
    from packaging.version import Version as _Ver
    # transformers >= 4.56 renamed torch_dtype -> dtype
    _USE_DTYPE_KW = _Ver(_tf_version) >= _Ver("4.56")
except Exception:  # noqa: BLE001 - fallback for odd environments
    _USE_DTYPE_KW = _tf_version.split(".")[0].isdigit() and int(_tf_version.split(".")[0]) >= 5


def _load_lm(model_name: str, dtype, device: str):
    kwargs = {"dtype": dtype} if _USE_DTYPE_KW else {"torch_dtype": dtype}
    return AutoModelForCausalLM.from_pretrained(model_name, **kwargs).to(device).eval()


class FastDetectGPT:
    def __init__(
        self,
        condition_model: str = "gpt2",
        scoring_model: str = "gpt2-medium",
        reference_model: str = "gpt2",
        device: str | None = None,
        n_samples: int = 10,
        max_length: int = 256,
    ):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.n_samples = max(2, int(n_samples))
        self.max_length = int(max_length)
        dtype = torch.float16 if self.device.startswith("cuda") else torch.float32

        self.tok_cond = AutoTokenizer.from_pretrained(condition_model)
        self.m_cond = _load_lm(condition_model, dtype, self.device)
        self.tok_scor = AutoTokenizer.from_pretrained(scoring_model)
        self.m_scor = _load_lm(scoring_model, dtype, self.device)
        self.tok_ref = AutoTokenizer.from_pretrained(reference_model)
        self.m_ref = _load_lm(reference_model, dtype, self.device)

        if self.tok_cond.pad_token is None:
            self.tok_cond.pad_token = self.tok_cond.eos_token
        # GPT-2 family shares one tokenizer; use the fast path when true.
        self._shared_vocab = (
            self.tok_cond.get_vocab() == self.tok_scor.get_vocab()
            == self.tok_ref.get_vocab()
        )
        self.names = {
            "condition": condition_model, "scoring": scoring_model,
            "reference": reference_model,
        }

    # ------------------------------------------------------------------ #
    # internals
    # ------------------------------------------------------------------ #
    @torch.no_grad()
    def _response_loglik(self, model, tok, prompt_ids: torch.Tensor,
                         resp_ids: torch.Tensor) -> torch.Tensor:
        """Joint log-likelihood of resp_ids given prompt_ids, per sequence."""
        ids = torch.cat([prompt_ids, resp_ids], dim=1).to(model.device)
        plen = prompt_ids.shape[1]
        logits = model(input_ids=ids).logits[:, :-1]
        logp = torch.log_softmax(logits.float(), dim=-1)
        targets = ids[:, 1:]
        tok_lp = logp.gather(-1, targets.unsqueeze(-1)).squeeze(-1)
        return tok_lp[:, plen - 1:].sum(dim=1)  # (batch,)

    @torch.no_grad()
    def _sample_responses(self, prompt_ids: torch.Tensor, resp_len: int) -> torch.Tensor:
        ids = prompt_ids.to(self.device)
        out = self.m_cond.generate(
            input_ids=ids,
            attention_mask=torch.ones_like(ids),
            do_sample=True,
            temperature=1.0,
            max_new_tokens=resp_len,
            min_new_tokens=resp_len,
            num_return_sequences=self.n_samples,
            pad_token_id=self.tok_cond.eos_token_id,
        )
        plen = ids.shape[1]
        return out[:, plen:plen + resp_len]  # (n, resp_len)

    # ------------------------------------------------------------------ #
    # public API
    # ------------------------------------------------------------------ #
    @torch.no_grad()
    def score(self, text: str) -> float:
        """Return the Fast-DetectGPT curvature score (higher = more AI-like)."""
        text = (text or "").strip()
        raw = self.tok_cond(text, truncation=True,
                            max_length=self.max_length)["input_ids"]
        # accepts a list (HF default) or a (1, L) tensor (return_tensors="pt")
        ids = torch.as_tensor(raw, dtype=torch.long).reshape(-1)
        if ids.numel() < 10:
            raise ValueError(
                "text too short for Fast-DetectGPT (need >= ~10 tokens; "
                "AI-text detection on very short texts is unreliable by design)")
        plen = max(4, min(ids.numel() // 2, 128))
        prompt_ids = ids[:plen].unsqueeze(0)
        resp_ids = ids[plen:].unsqueeze(0)
        resp_len = resp_ids.shape[1]

        samples = self._sample_responses(prompt_ids, resp_len)
        prompt_text = self.tok_cond.decode(ids[:plen])
        actual_text = self.tok_cond.decode(ids[plen:])

        if self._shared_vocab:
            all_resp = torch.cat([samples, resp_ids], dim=0)      # (n+1, L)
            big_prompt = prompt_ids.repeat(all_resp.shape[0], 1)
            ll_s = self._response_loglik(self.m_scor, self.tok_scor, big_prompt, all_resp)
            ll_r = self._response_loglik(self.m_ref, self.tok_ref, big_prompt, all_resp)
        else:
            texts = [self.tok_cond.decode(r) for r in samples] + [actual_text]
            def _encode(tok):
                return tok(prompt_text, return_tensors="pt",
                           truncation=True, max_length=plen)["input_ids"]
            ll_s = torch.empty(len(texts))
            ll_r = torch.empty(len(texts))
            for i, t in enumerate(texts):
                r_ids = self.tok_scor(t, return_tensors="pt", truncation=True,
                                      max_length=resp_len)["input_ids"]
                ll_s[i] = self._response_loglik(self.m_scor, self.tok_scor,
                                                _encode(self.tok_scor), r_ids)
                r2 = self.tok_ref(t, return_tensors="pt", truncation=True,
                                  max_length=resp_len)["input_ids"]
                ll_r[i] = self._response_loglik(self.m_ref, self.tok_ref,
                                                _encode(self.tok_ref), r2)
            ll_s = ll_s.to(self.device)
            ll_r = ll_r.to(self.device)

        v = ll_s - ll_r                       # scoring-minus-reference gap
        # curvature: how much more model-like the actual response is than
        # typical sampled continuations (positive => AI-like)
        curvature = v[-1] - v[: self.n_samples].mean()
        return float(curvature.item())

    def score_many(self, texts: list[str]) -> list[float]:
        return [self.score(t) for t in texts]
