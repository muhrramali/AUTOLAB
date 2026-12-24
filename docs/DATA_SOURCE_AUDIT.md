# Data-source import audit

**Result: the 38 sources catalogued in the strategy report have not all been
imported into this project.**

The [strategy report](./research/AutoLab_Data_Strategy_Report.pdf)'s Appendix A
calls the 38 entries verified sources. It includes a
mix of datasets, tools, runtimes, and annotation platforms; a verified link or
loader smoke test is not the same as a dataset being downloaded and present in
AutoLab.

## Evidence in the project

- At audit time, `data/raw/` contained only its empty `.gitkeep`; there were
  zero imported departmental or public data files there.
- `autolab/data/public_datasets.py` registers HC3, M4, and ArguGPT with
  Hugging Face identifiers. It calls the optional `datasets` package at runtime
  but does not vendor or cache those corpora in the repository.
- The same module contains an ICNALE manual TSV parser; no ICNALE corpus is
  included.
- The other 35 entries in the report's 38-source appendix have no corresponding
  public-dataset loader in this project. Some project demo and synthetic
  artifacts exist, but they are not imports of those external sources.
- The optional `datasets` dependency is not in the default requirements.

Thus, **3 of 38 sources are represented as loader registrations, 0 of 38 are
present as imported data files, and the remaining sources are not integrated
as loaders**. The 38-source strategy is an acquisition plan/catalogue, not
evidence that those datasets are already available to AutoLab.

Do not silently combine future public imports with departmental submissions.
Keep provenance, source licence, version/revision, and import date for each
download, and report public, synthetic, and departmental results separately.
