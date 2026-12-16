"""Public dataset access (SUPPLEMENT ONLY - your own data stays primary).

These helpers download/locate public corpora used to stress-test components.
They never mix into your results: every experiment runner reports
"my-data" and "public-data" numbers separately.

Datasets referenced (see README for full list and URLs):
  * HC3 (Human ChatGPT Comparison Corpus)  - human vs ChatGPT QA text
  * M4                                      - multi-generator, multi-domain
  * ArguGPT                                 - argumentative essays, EFL writers
  * ICNALE                                  - non-native learner essays (manual
    download; registration required) - the RQ4 fairness benchmark
"""
from __future__ import annotations

from pathlib import Path

from autolab import config

PUBLIC_INFO = {
    "hc3": {
        "hf_id": "Hello-SimpleAI/HC3",
        "use": "human vs ChatGPT QA text for detector sanity checks",
    },
    "m4": {
        "hf_id": "yaodongC/M4",
        "use": "multi-generator multi-domain AI-text benchmark",
    },
    "argugpt": {
        "hf_id": "gitgitgogogo/argugpt",
        "use": "argumentative essays by EFL writers (AI side)",
    },
    "icnale": {
        "hf_id": None,
        "use": ("non-native learner essays; register at icnale.org and place "
                "the downloaded TSV under data/raw/public/icnale/"),
    },
}


def public_dir(name: str) -> Path:
    d = config.RAW_DIR / "public" / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_public(name: str):
    """Load a public dataset via the HF datasets library (lazy import).

    Returns a datasets.DatasetDict / None with a status message. Fails
    gracefully with instructions when the library or the network is missing.
    """
    if name not in PUBLIC_INFO:
        raise ValueError(f"unknown public dataset '{name}'")
    info = PUBLIC_INFO[name]
    if info["hf_id"] is None:
        return None, (f"{name}: manual download required. Register at icnale.org, "
                      f"then place the TSV files in {public_dir(name)}")
    try:
        from datasets import load_dataset  # optional dependency
    except ImportError:
        return None, ("datasets library not installed. Run: "
                      "pip install datasets")
    try:
        ds = load_dataset(info["hf_id"])
        return ds, f"loaded {info['hf_id']}: " + ", ".join(
            f"{k}={len(v)}" for k, v in ds.items())
    except Exception as exc:  # noqa: BLE001 - network/auth issues are expected
        return None, f"could not load {info['hf_id']}: {exc}"


def icnale_groups(tsv_path: Path):
    """Load an ICNALE-style TSV into a DataFrame with L1 groups.

    ICNALE distributes essays with metadata including the writers' first
    language (L1) codes (e.g. AUS, BGD, CHN, ID, JPN, KOR, PA9/PAK, PRC,
    SIN, THA, TWN, VNM, plus ENL countries). Because the exact TSV layout
    varies by released file, this loader auto-detects the column containing
    'L1' (case-insensitive) and the essay-text column, and reports what it
    found rather than guessing.
    """
    import pandas as pd

    if not tsv_path.exists():
        raise FileNotFoundError(f"{tsv_path} not found")
    # ICNALE files are usually tab or comma separated; sniff both.
    for sep in ("\t", ","):
        try:
            df = pd.read_csv(tsv_path, sep=sep, encoding="utf-8-sig", low_memory=False)
        except Exception:
            continue
        if df.shape[1] >= 3:
            break
    else:
        raise ValueError(f"could not parse {tsv_path} as TSV/CSV")
    cols = {c.lower().strip(): c for c in df.columns}
    l1_col = next((cols[c] for c in cols if c in ("l1", "l1_code", "first_language")), None)
    text_col = next((cols[c] for c in cols if c in ("essay", "text", "response", "answer")), None)
    if l1_col is None or text_col is None:
        raise ValueError(
            f"could not auto-detect L1 and essay columns; found columns: {list(df.columns)}")
    out = df[[l1_col, text_col]].copy()
    out.columns = ["l1_group", "text"]
    out["l1_group"] = out["l1_group"].astype(str).str.strip()
    return out
