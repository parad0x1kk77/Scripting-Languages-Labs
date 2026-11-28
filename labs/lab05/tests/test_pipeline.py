import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labs.lab05 import main as cli
from labs.lab05.analysis import (
    build_summary,
    clean_data,
    correlation,
    group_summary,
    numpy_summary,
)
from labs.lab05.parsing import RAW_COLUMNS, PageStructureError, parse_page

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "variant_02"

PAGE = """
<aside><article class="measurement" data-id="OUT-1">
  <time datetime="2026-10-19"></time>
  <span class="group">group-1</span><span class="x">1</span><span class="y">2</span>
</article></aside>
<main id="measurements">
  <article class="measurement" data-id="IN-1">
    <time datetime="2026-10-19">Дата</time>
    <span class="group"> group-2 </span>
    <span class="x"> 12,5 </span>
  </article>
</main>
"""


def make_raw(rows: list[dict[str, object]]) -> pd.DataFrame:
    """Первинна таблиця з типовими полями"""
    defaults = {
        "source_file": "page_1.html",
        "observed_at": "2026-10-19",
        "group": "group-1",
        "x": "1",
        "y": "1",
    }
    records = [
        {**defaults, "card_index": index, **row} for index, row in enumerate(rows, 1)
    ]
    return pd.DataFrame(records, columns=RAW_COLUMNS)


def control_result():
    """Контрольний приклад із розділу 6.2"""
    raw = make_raw(
        [
            {"record_id": "A", "x": "1", "y": "10"},
            {"record_id": "B", "x": "2", "y": ""},
            {"record_id": "C", "x": "3", "y": "30"},
        ]
    )
    return clean_data(raw)


def test_parse_page_takes_only_cards_inside_container():
    records = parse_page(PAGE, "page_1.html")

    assert records == [
        {
            "source_file": "page_1.html",
            "card_index": 1,
            "record_id": "IN-1",
            "observed_at": "2026-10-19",
            "group": "group-2",
            "x": "12,5",
            "y": "",
        }
    ]


def test_parse_page_without_container_raises():
    with pytest.raises(PageStructureError):
        parse_page("<html><body><p>Порожньо</p></body></html>", "page_1.html")


def test_clean_converts_comma_keeps_missing_and_rejects_bad_y():
    raw = make_raw(
        [
            {"record_id": "A", "x": "12,5", "y": "1000,50"},
            {"record_id": "B", "y": "—"},
            {"record_id": "C", "y": ""},
            {"record_id": "D", "y": "abc"},
        ]
    )

    result = clean_data(raw)

    assert result.clean["record_id"].tolist() == ["A", "B", "C"]
    assert result.clean.loc[0, "x"] == pytest.approx(12.5)
    assert result.clean.loc[0, "y"] == pytest.approx(1000.5)
    assert result.clean["y"].isna().tolist() == [False, True, True]
    assert result.rejected["record_id"].tolist() == ["D"]
    assert result.rejected.loc[0, "y"] == "abc"
    assert result.rejected.loc[0, "reason"] != ""
    assert result.quality["missing_y_count"] == 2


def test_clean_rejects_invalid_required_fields():
    raw = make_raw(
        [
            {"record_id": " "},
            {"record_id": "B", "observed_at": "2026-02-30"},
            {"record_id": "C", "group": "group-5"},
            {"record_id": "D", "x": "-1"},
            {"record_id": "E", "x": "inf"},
            {"record_id": "F", "x": "0", "y": "0"},
        ]
    )

    result = clean_data(raw)

    assert result.rejected["card_index"].tolist() == [1, 2, 3, 4, 5]
    assert result.clean["record_id"].tolist() == ["F"]


def test_duplicate_id_keeps_first_valid_record():
    raw = make_raw(
        [
            {"record_id": "A", "y": "abc"},
            {"record_id": "A", "y": "100"},
            {"record_id": "A", "source_file": "page_2.html", "y": "200"},
        ]
    )

    result = clean_data(raw)

    assert result.clean["y"].tolist() == [100.0]
    assert result.clean.loc[0, "card_index"] == 2
    assert result.quality == {
        "raw_count": 3,
        "rejected_count": 1,
        "duplicate_count": 1,
        "clean_count": 1,
        "missing_y_count": 0,
    }


def test_control_example():
    result = control_result()

    summary = group_summary(result.clean, 30)
    stats = numpy_summary(result.clean)
    report = build_summary(1, 30, result)

    assert summary.to_dict("records") == [
        {
            "group": "group-1",
            "rows": 3,
            "known_y": 2,
            "missing_y": 1,
            "mean_y": pytest.approx(20.0),
            "median_y": pytest.approx(20.0),
            "above_count": 1,
        }
    ]
    assert stats["mean_y"] == pytest.approx(20.0)
    assert stats["std_y"] == pytest.approx(10.0)
    assert report["correlation"] == {
        "overall": {"pairs": 2, "r": None, "status": "insufficient_data"},
        "by_group": {
            "group-1": {"pairs": 2, "r": None, "status": "insufficient_data"},
        },
    }


def test_group_without_known_y():
    clean = pd.DataFrame({"group": ["group-1"], "x": [1.0], "y": [np.nan]})

    summary = group_summary(clean, 30)

    assert summary.loc[0, "above_count"] == 0
    assert np.isnan(summary.loc[0, "mean_y"])
    assert numpy_summary(clean) == {"mean_y": None, "std_y": None}


def test_negative_correlation():
    data = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [3.0, 2.0, 1.0]})

    result = correlation(data)

    assert result["status"] == "ok"
    assert result["pairs"] == 3
    assert result["r"] == pytest.approx(-1.0)


def test_constant_input():
    data = pd.DataFrame({"x": [100.0, 100.0, 100.0], "y": [1.0, 2.0, 3.0]})

    assert correlation(data) == {"pairs": 3, "r": None, "status": "constant_input"}


def test_main_full_run(tmp_path, capsys):
    output_dir = tmp_path / "run"

    code = cli.main(["--input-dir", str(DATA_DIR), "--output-dir", str(output_dir)])

    assert code == 0
    assert sorted(path.name for path in output_dir.iterdir()) == [
        "clean.csv",
        "group_summary.csv",
        "rejected.csv",
        "summary.json",
    ]
    summary = json.loads((output_dir / "summary.json").read_text(encoding="utf-8"))
    assert summary["quality"] == {
        "raw_count": 40,
        "rejected_count": 4,
        "duplicate_count": 2,
        "clean_count": 34,
        "missing_y_count": 2,
    }
    assert summary["correlation"]["overall"]["pairs"] == 32
    assert summary["correlation"]["by_group"]["group-4"]["status"] == "constant_input"
    groups = pd.read_csv(output_dir / "group_summary.csv")
    assert groups["rows"].tolist() == [9, 9, 8, 8]
    assert groups["known_y"].tolist() == [8, 8, 8, 8]
    assert "Результати збережено" in capsys.readouterr().out


def test_main_refuses_non_empty_output_dir(tmp_path, capsys):
    output_dir = tmp_path / "run"
    output_dir.mkdir()
    (output_dir / "old.txt").write_text("old", encoding="utf-8")

    code = cli.main(["--input-dir", str(DATA_DIR), "--output-dir", str(output_dir)])

    assert code != 0
    assert "непорожній" in capsys.readouterr().err
    assert [path.name for path in output_dir.iterdir()] == ["old.txt"]


def test_main_missing_file(tmp_path, capsys):
    output_dir = tmp_path / "run"

    code = cli.main(["--input-dir", str(tmp_path), "--output-dir", str(output_dir)])

    assert code != 0
    assert "page_1.html" in capsys.readouterr().err
    assert not output_dir.exists()


def test_main_invalid_utf8(tmp_path, capsys):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "page_1.html").write_bytes(b"\xff\xfe\x00")
    output_dir = tmp_path / "run"

    code = cli.main(["--input-dir", str(input_dir), "--output-dir", str(output_dir)])

    assert code != 0
    assert "UTF-8" in capsys.readouterr().err
    assert not output_dir.exists()
