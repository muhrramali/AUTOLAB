"""The six artifact families from the thesis, Chapter 2.

Student programs are read as text. They are not run.
"""

FAMILIES = {
    "F1": "Source code and build artifacts",
    "F2": "Schematics and simulations",
    "F3": "Waveforms and measurements",
    "F4": "Geometric and design artifacts",
    "F5": "Quantitative records",
    "F6": "Photographic evidence",
    "report": "Written laboratory report",
}

# Thesis tiers, with execution replaced by a static reading.
TIERS = {
    "static_only": "Read code and logs. Do not execute student files.",
    "parse_and_vision": "Read machine-readable text when present, and use vision for pictures.",
    "vision_and_numeric": "Read plots, tables, and measurements. Do not invent numbers.",
    "vision": "Read drawings and diagrams.",
}

ALLOWED_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".pdf",
    ".docx",
    ".txt",
    ".md",
    ".py",
    ".m",
    ".log",
    ".csv",
    ".json",
    ".ino",
    ".sql",
    ".v",
    ".pkt",
}

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
TEXT_SUFFIXES = {".txt", ".md", ".py", ".m", ".log", ".csv", ".json", ".ino", ".sql", ".v"}
REPORT_SUFFIXES = {".pdf", ".docx"}
