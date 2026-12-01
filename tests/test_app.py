import sqlite3

import pandas as pd
import pytest

from app import calculate_grades, initialize_database


def sample_scores() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "sid": [f"S{i:02}" for i in range(1, 11)],
            "name": [f"Student {i}" for i in range(1, 11)],
            "dept": ["Statistics"] * 10,
            "mid": [40 - i for i in range(10)],
            "fin": [40 - i for i in range(10)],
            "absent": [0] * 10,
            "hw": [10] * 10,
        }
    )


def test_attendance_scores_follow_absence_thresholds():
    scores = sample_scores().iloc[:7].copy()
    scores["absent"] = [0, 1, 2, 3, 4, 5, 6]

    result = calculate_grades(scores)

    assert result["att"].tolist() == [10, 10, 8, 8, 6, 6, 0]
    assert result.loc[result["sid"] == "S07", "grade"].item() == "F"


def test_grade_quotas_and_forced_fail_rules_are_applied():
    scores = sample_scores()
    scores.loc[0, "absent"] = 6
    scores.loc[1, "hw"] = 0

    result = calculate_grades(scores)

    assert result.loc[result["sid"].isin(["S01", "S02"]), "grade"].tolist() == ["F", "F"]
    assert result["total"].tolist() == sorted(result["total"].tolist(), reverse=True)
    assert result.loc[result["sid"] == "S01", "rank"].item() == 4
    assert result["grade"].value_counts().to_dict() == {"F": 3, "A": 3, "B": 2, "C": 2}


@pytest.mark.parametrize(
    ("column", "value"),
    [("mid", 41), ("fin", -1), ("hw", 11), ("absent", -1), ("absent", 1.5)],
)
def test_invalid_score_ranges_are_rejected(column, value):
    scores = sample_scores()
    scores[column] = scores[column].astype(float)
    scores.loc[0, column] = value

    with pytest.raises(ValueError):
        calculate_grades(scores)


def test_database_is_created_and_contains_calculated_columns(tmp_path):
    source = tmp_path / "scr.csv"
    database = tmp_path / "stat2030.db"
    sample_scores().to_csv(source, index=False)

    result = initialize_database(source, database)

    assert len(result) == 10
    with sqlite3.connect(database) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(students)")}
        assert {"sid", "name", "att", "total", "rank", "grade"} <= columns
        schema = connection.execute("PRAGMA table_info(students)").fetchall()
        assert next(row for row in schema if row[1] == "sid")[5] == 1
        assert connection.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 10


def test_excel_source_is_used_when_default_csv_is_absent(tmp_path):
    source = tmp_path / "scr.csv"
    excel_source = tmp_path / "scr.xlsx"
    database = tmp_path / "stat2030.db"
    sample_scores().to_excel(excel_source, index=False)

    result = initialize_database(source, database)

    assert len(result) == 10
    assert database.exists()
