import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from labs.lab05.analysis import (
    AnalysisError,
    CleaningResult,
    build_summary,
    clean_data,
    group_summary,
)
from labs.lab05.parsing import PageEncodingError, PageStructureError, load_raw
from shared.student import VARIANT_NUMBER

VARIANTS = {
    2: {
        "domain": "Оренда житла: оголошення",
        "x": "Площа, м²",
        "y": "Місячна орендна плата, грн",
        "threshold": 20000,
    },
}


def build_parser() -> argparse.ArgumentParser:
    """Створює парсер аргументів"""
    parser = argparse.ArgumentParser(
        description="Аналіз HTML-сторінок варіанта: очищення, зведення, кореляція."
    )
    parser.add_argument(
        "--input-dir",
        required=True,
        type=Path,
        help="каталог з page_1.html і page_2.html",
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="новий або порожній каталог для результатів",
    )
    return parser


def error(message: str) -> None:
    """Виводить помилку в stderr"""
    print(f"Помилка: {message}", file=sys.stderr)


def output_dir_problem(path: Path) -> str | None:
    """Повертає причину, через яку каталог результатів не підходить"""
    if not path.exists():
        return None
    if not path.is_dir():
        return f"{path} існує і не є каталогом"
    if any(path.iterdir()):
        return f"каталог {path} непорожній, попередні результати не перезаписуються"
    return None


def render_outputs(
    result: CleaningResult, summary_table: pd.DataFrame, summary: dict
) -> dict[str, str]:
    """Готує вміст чотирьох вихідних файлів"""
    clean = result.clean.assign(
        observed_at=result.clean["observed_at"].dt.strftime("%Y-%m-%d")
    )
    return {
        "clean.csv": clean.to_csv(index=False, lineterminator="\n"),
        "rejected.csv": result.rejected.to_csv(index=False, lineterminator="\n"),
        "group_summary.csv": summary_table.to_csv(index=False, lineterminator="\n"),
        "summary.json": json.dumps(
            summary, ensure_ascii=False, indent=2, allow_nan=False
        )
        + "\n",
    }


def write_outputs(output_dir: Path, outputs: dict[str, str]) -> None:
    """Записує вихідні файли"""
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, text in outputs.items():
        (output_dir / name).write_text(text, encoding="utf-8", newline="")


def main(argv: list[str] | None = None) -> int:
    """Запускає програму і повертає код завершення"""
    args = build_parser().parse_args(argv)

    settings = VARIANTS.get(VARIANT_NUMBER)
    if settings is None:
        error(f"немає налаштувань для варіанта {VARIANT_NUMBER!r}")
        return 2
    threshold = settings["threshold"]

    problem = output_dir_problem(args.output_dir)
    if problem is not None:
        error(problem)
        return 1

    try:
        raw = load_raw(args.input_dir)
    except FileNotFoundError as exc:
        error(f"файл не знайдено: {exc.filename}")
        return 1
    except OSError as exc:
        error(f"не вдалося прочитати {exc.filename}: {exc.strerror}")
        return 1
    except PageEncodingError as exc:
        error(str(exc))
        return 1
    except PageStructureError as exc:
        error(f"неправильна структура сторінки в {args.input_dir}: {exc}")
        return 1

    try:
        result = clean_data(raw)
        if result.clean.empty:
            error(f"після очищення в {args.input_dir} не залишилося придатних рядків")
            return 1
        summary_table = group_summary(result.clean, threshold)
        summary = build_summary(VARIANT_NUMBER, threshold, result)
        outputs = render_outputs(result, summary_table, summary)
    except (AnalysisError, ValueError) as exc:
        error(f"помилка обчислення: {exc}")
        return 1

    try:
        write_outputs(args.output_dir, outputs)
    except OSError as exc:
        error(
            f"не вдалося записати результати в {args.output_dir}: {exc.strerror}. "
            "Результат неповний"
        )
        return 1

    quality = result.quality
    print(
        f"Варіант {VARIANT_NUMBER}: {settings['domain']}, поріг y >= {threshold}\n"
        f"Карток: {quality['raw_count']}, відхилено: {quality['rejected_count']}, "
        f"повторів: {quality['duplicate_count']}, чистих: {quality['clean_count']}\n"
        f"Результати збережено в {args.output_dir}: {', '.join(outputs)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
