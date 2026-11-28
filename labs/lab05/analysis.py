import re
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

GROUPS = ("group-1", "group-2", "group-3", "group-4")
MISSING_Y = frozenset({"", "—"})
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
CLEAN_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]
SUMMARY_COLUMNS = [
    "group",
    "rows",
    "known_y",
    "missing_y",
    "mean_y",
    "median_y",
    "above_count",
]


class AnalysisError(ValueError):
    """Помилка обчислення або контролю якості"""


@dataclass
class CleaningResult:
    """Результат очищення первинної таблиці"""

    clean: pd.DataFrame
    rejected: pd.DataFrame
    quality: dict[str, int]


def is_valid_date(value: str) -> bool:
    """Перевіряє реальну дату у форматі YYYY-MM-DD"""
    if DATE_PATTERN.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def to_number(column: pd.Series) -> pd.Series:
    """Перетворює текст на числа з десятковою комою або крапкою"""
    text = column.astype(str).str.strip().str.replace(",", ".", regex=False)
    return pd.to_numeric(text, errors="coerce").astype(float)


def is_valid_number(numbers: pd.Series) -> pd.Series:
    """Маска скінченних невід'ємних чисел"""
    return pd.Series(np.isfinite(numbers), index=numbers.index) & (numbers >= 0)


def clean_data(raw: pd.DataFrame) -> CleaningResult:
    """Застосовує правила очищення та рахує показники якості"""
    raw = raw.reset_index(drop=True)
    record_id = raw["record_id"].astype(str).str.strip()
    observed_at = raw["observed_at"].astype(str).str.strip()
    group = raw["group"].astype(str).str.strip()
    y_text = raw["y"].astype(str).str.strip()

    x = to_number(raw["x"])
    y = to_number(raw["y"])
    y_missing = y_text.isin(MISSING_Y)

    checks = [
        (record_id == "", "порожній record_id"),
        (~observed_at.map(is_valid_date), "некоректна дата observed_at"),
        (~group.isin(GROUPS), "невідома група"),
        (~is_valid_number(x), "некоректне значення x"),
        (~y_missing & ~is_valid_number(y), "некоректне значення y"),
    ]
    reason = pd.Series("", index=raw.index)
    for mask, text in checks:
        reason = reason.mask((reason == "") & mask, text)

    is_rejected = reason != ""
    rejected = raw[is_rejected].assign(reason=reason[is_rejected])

    valid = raw[~is_rejected].assign(
        record_id=record_id[~is_rejected],
        observed_at=pd.to_datetime(observed_at[~is_rejected], format="%Y-%m-%d"),
        group=group[~is_rejected],
        x=x[~is_rejected],
        y=y[~is_rejected].where(~y_missing[~is_rejected]),
    )
    clean = valid.drop_duplicates(subset="record_id", keep="first")
    clean = clean[CLEAN_COLUMNS].reset_index(drop=True)

    quality = {
        "raw_count": len(raw),
        "rejected_count": len(rejected),
        "duplicate_count": len(valid) - len(clean),
        "clean_count": len(clean),
        "missing_y_count": int(clean["y"].isna().sum()),
    }
    lost = quality["rejected_count"] + quality["duplicate_count"]
    if quality["raw_count"] != lost + quality["clean_count"]:
        raise AnalysisError("кількість рядків після очищення не збігається")

    return CleaningResult(clean, rejected.reset_index(drop=True), quality)


def group_summary(clean: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Будує зведення по групах"""
    summary = (
        clean.assign(above=clean["y"] >= threshold)
        .groupby("group")
        .agg(
            rows=("y", "size"),
            known_y=("y", "count"),
            mean_y=("y", "mean"),
            median_y=("y", "median"),
            above_count=("above", "sum"),
        )
        .reset_index()
        .sort_values("group")
    )
    summary["missing_y"] = summary["rows"] - summary["known_y"]
    return summary[SUMMARY_COLUMNS].reset_index(drop=True)


def numpy_summary(clean: pd.DataFrame) -> dict[str, float | None]:
    """Середнє та стандартне відхилення відомих y"""
    values = clean["y"].dropna().to_numpy(dtype=float)
    if values.size == 0:
        return {"mean_y": None, "std_y": None}
    if not np.all(np.isfinite(values)):
        raise AnalysisError("масив y містить нескінченні значення")

    mean_y = float(np.mean(values))
    std_y = float(np.std(values, ddof=0))
    if not (np.isfinite(mean_y) and np.isfinite(std_y)):
        raise AnalysisError("середнє або стандартне відхилення не є скінченним")
    return {"mean_y": mean_y, "std_y": std_y}