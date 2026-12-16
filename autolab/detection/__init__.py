"""Zero-shot AI-text detectors (DOC family, RQ4).

Fast-DetectGPT  - conditional probability curvature (Bao et al., ICLR 2024)
Binoculars      - perplexity / cross-perplexity ratio (Hans et al., ICML 2024)
Ensemble        - both detectors + abstain-on-disagreement protocol.

Thresholds are never hard-coded: calibrate on local student writing with
autolab/detection/calibrate.py before drawing any conclusion.
"""
