from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup, Tag

PAGE_FILES = ("page_1.html", "page_2.html")
CONTAINER_SELECTOR = "main#measurements"
CARD_SELECTOR = "article.measurement"
RAW_COLUMNS = [
    "source_file",
    "card_index",
    "record_id",
    "observed_at",
    "group",
    "x",
    "y",
]


class PageStructureError(ValueError):
    """Помилка структури HTML-сторінки"""


class PageEncodingError(ValueError):
    """Файл сторінки не є текстом UTF-8"""


def field_text(card: Tag, selector: str) -> str:
    """Повертає текст поля картки або порожній рядок"""
    element = card.select_one(selector)
    if element is None:
        return ""
    return element.get_text(" ", strip=True)


def parse_card(card: Tag, source_file: str, card_index: int) -> dict[str, str | int]:
    """Збирає поля однієї картки в запис"""
    time_tag = card.select_one("time")
    observed_at = time_tag.get("datetime", "") if time_tag is not None else ""
    return {
        "source_file": source_file,
        "card_index": card_index,
        "record_id": str(card.get("data-id", "")).strip(),
        "observed_at": str(observed_at).strip(),
        "group": field_text(card, ".group"),
        "x": field_text(card, ".x"),
        "y": field_text(card, ".y"),
    }


def parse_page(html: str, source_file: str) -> list[dict[str, str | int]]:
    """Перетворює HTML-сторінку на список первинних записів"""
    soup = BeautifulSoup(html, "html.parser")
    container = soup.select_one(CONTAINER_SELECTOR)
    if container is None:
        raise PageStructureError(
            f"{source_file}: не знайдено контейнер {CONTAINER_SELECTOR}"
        )
    cards = container.select(CARD_SELECTOR)
    if not cards:
        raise PageStructureError(f"{source_file}: у контейнері немає карток")
    return [parse_card(card, source_file, index) for index, card in enumerate(cards, 1)]


def read_page(path: Path) -> str:
    """Читає HTML-файл у кодуванні UTF-8"""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise PageEncodingError(f"{path}: файл не є текстом у кодуванні UTF-8") from exc


def load_raw(input_dir: Path) -> pd.DataFrame:
    """Читає сторінки варіанта та повертає первинну таблицю"""
    records: list[dict[str, str | int]] = []
    for name in PAGE_FILES:
        html = (Path(input_dir) / name).read_text(encoding="utf-8")
        records.extend(parse_page(html, name))
    return pd.DataFrame(records, columns=RAW_COLUMNS)