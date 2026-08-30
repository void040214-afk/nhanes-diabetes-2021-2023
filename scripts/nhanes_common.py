"""Shared loading and recoding helpers for the NHANES 2021-2023 build."""

from __future__ import annotations

from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"
DATA = ROOT / "data"
DOCS = ROOT / "docs"
REPORTS = ROOT / "reports"

CYCLE = "2021-2023"
BASE_URL = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles"

# Component files pulled from the August 2021 - August 2023 public release.
COMPONENTS = [
    "DEMO_L",   # demographics, survey design variables, sample weights
    "BMX_L",    # body measures
    "BPXO_L",   # oscillometric blood pressure
    "GHB_L",    # glycohemoglobin (HbA1c)      - label only
    "GLU_L",    # fasting plasma glucose       - label only
    "INS_L",    # fasting insulin              - label audit only
    "HDL_L",    # HDL cholesterol
    "TCHOL_L",  # total cholesterol
    "TRIGLY_L", # triglycerides and LDL (fasting subsample)
    "BIOPRO_L", # standard biochemistry profile
    "CBC_L",    # complete blood count
    "DIQ_L",    # diabetes questionnaire       - label only
    "PAQ_L",    # physical activity
    "SMQ_L",    # smoking
    "ALQ_L",    # alcohol use
    "SLQ_L",    # sleep
    "DPQ_L",    # depression screener (PHQ-9)
    "BPQ_L",    # blood pressure and cholesterol questionnaire
    "MCQ_L",    # medical conditions
    "KIQ_U_L",  # kidney conditions
    "HIQ_L",    # health insurance
    "HUQ_L",    # health care access and self-rated health
    "OCQ_L",    # occupation
    "WHQ_L",    # weight history
]

# "Refused" / "Don't know" sentinels used across NHANES questionnaire files.
MISSING_CODES = {
    "small": [7, 9],
    "medium": [77, 99],
    "large": [777, 999],
    "xlarge": [7777, 9999],
}


def download(force: bool = False) -> None:
    """Fetch the official XPT files from CDC/NCHS when they are not present."""
    RAW.mkdir(parents=True, exist_ok=True)
    for name in COMPONENTS:
        path = RAW / f"{name}.XPT"
        if path.exists() and path.stat().st_size > 1024 and not force:
            continue
        print(f"downloading {name}.XPT")
        request = Request(f"{BASE_URL}/{name}.xpt", headers={"User-Agent": "nhanes-diabetes-build/2.0"})
        with urlopen(request, timeout=300) as response, open(path, "wb") as handle:
            handle.write(response.read())


def load(name: str) -> pd.DataFrame:
    """Read one XPT file and normalise the denormal floats produced by the reader.

    The XPORT decoder maps a stored numeric zero to ~5.4e-79 in several NHANES
    files (INDFMPIR, PAD680, DPQ*, ALQ121, WTMEC2YR ...). Left alone, those
    values silently break every downstream comparison against zero, so they are
    snapped back to 0.0 for every numeric column at load time.
    """
    frame = pd.read_sas(RAW / f"{name}.XPT", format="xport", encoding="latin1")
    frame["SEQN"] = frame["SEQN"].astype("int64")
    numeric = frame.select_dtypes("number").columns
    frame[numeric] = frame[numeric].mask(frame[numeric].abs() < 1e-30, 0.0)
    if frame["SEQN"].duplicated().any():
        raise ValueError(f"{name} contains duplicate SEQN values")
    return frame


def clean(series: pd.Series, codes: str | list[float] = "small") -> pd.Series:
    """Blank out NHANES refused/don't-know sentinels."""
    values = MISSING_CODES[codes] if isinstance(codes, str) else codes
    return series.mask(series.isin(values))


def yes_no(series: pd.Series, codes: str | list[float] = "small") -> pd.Series:
    """Recode a 1=Yes / 2=No NHANES item to a nullable 1/0 integer."""
    cleaned = clean(series, codes)
    return cleaned.map({1.0: 1, 2.0: 0}).astype("Int8")


def write_csv(frame: pd.DataFrame, path) -> None:
    """Write a CSV with LF endings on every platform.

    pandas defaults to os.linesep for a path target, so a Windows build would
    otherwise produce CRLF files that a Linux CI run rewrites as LF, and the
    documentation-drift check in the workflow would fail on line endings alone.
    """
    frame.to_csv(path, index=False, lineterminator="\n")
