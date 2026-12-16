"""Binoculars: zero-shot AI-text detection via the ratio of perplexity to
cross-perplexity between two language models.

Reference: Hans, A. et al., "Spotting AI's Touch: Identifying
LLM-Generated Text through Intrinsic Context-Contrast", ICML 2024
(arXiv:2401.12070).

Idea
----
Two similar LMs (a performer and an observer) are run on the same text.
The perplexity of the text under one model is divided by the
"cross-perplexity" - the cross-entropy between the two models' next-token
distributions. Machine text lies on the models' manifold, so the two models
agree unusually strongly on it: the cross-perplexity drops more than the
perplexity, giving a LOWER ratio. Human text yields a HIGHER ratio.

    B(x) = PPL_observer(x) / XPLP_observer->performer(x)   (lower = AI-like)

The official implementation uses Falcon-7B / Falcon-7B-Instruct and reports
thresholds near 0.9; those numbers do NOT transfer to other model pairs.
With GPT-2 pairs (our zero-budget preset) the threshold can differ - always
calibrate on local student writing (autolab/detection/calibrate.py).
"""
from __future__ import annotations

import torch
import torch.nn.functional as F
from transformers import AutoModelForCausalLM, AutoTokenizer

from autolab.detection.fast_detect_gpt import _load_lm


class Binoculars:
    def __init__(
        self,
        performer_model: str = "gpt2",
        observer_model: str = "gpt2-medium",
        device: str | None = None,
        max_length: int = 512,
    ):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.max_length = int(max_length)
        dtype = torch.float16 if self.device.startswith("cuda") else torch.float32

        self.tok = AutoTokenizer.from_pretrained(performer_model)
        self.m_performer = _load_lm(performer_model, dtype, self.device)
        self.tok_obs = AutoTokenizer.from_pretrained(observer_model)
        self.m_observer = _load_lm(observer_model, dtype, self.device)
        self.names = {"performer": performer_model, "observer": observer_model}

    @torch.no_grad()
    def score(self, text: str) -> float:
        """Return the Binoculars ratio (lower = more AI-like)."""
        text = (text or "").strip()
        enc = self.tok(text, return_tensors="pt", truncation=True,
                       max_length=self.max_length)
        ids = enc["input_ids"].to(self.device)
        if ids.shape[1] < 8:
            raise ValueError("text too short for Binoculars (need >= ~8 tokens)")

        logits_p = self.m_performer(input_ids=ids).logits[:, :-1]
        enc_obs = self.tok_obs(text, return_tensors="pt", truncation=True,
                               max_length=self.max_length)
        ids_o = enc_obs["input_ids"].to(self.device)
        logits_o = self.m_observer(input_ids=ids_o).logits[:, :-1]

        logp_p = F.log_softmax(logits_p.float(), dim=-1)
        logp_o = F.log_softmax(logits_o.float(), dim=-1)
        targets = ids[:, 1:]  # performer tokenization defines positions

        # 1) text perplexity under the observer
        ce_text = -logp_o.gather(-1, targets.unsqueeze(-1)).squeeze(-1).mean()
        ppl = ce_text.exp()

        # 2) cross-perplexity: observer distribution as soft target for the
        #    performer  E_{v ~ p_o}[ -log p_p(v) ]
        if ids.shape == ids_o.shape:
            xent = -(logp_o.exp() * logp_p).sum(-1).mean()
        else:
            # tokenizations differ; fall back to the shorter aligned prefix
            n = min(logp_o.shape[1], logp_p.shape[1], targets.shape[1])
            xent = -(logp_o[:, :n].exp() * logp_p[:, :n]).sum(-1).mean()
        xplp = xent.exp()

        return float((ppl / xplp).item())

    def score_many(self, texts: list[str]) -> list[float]:
        return [self.score(t) for t in texts]
