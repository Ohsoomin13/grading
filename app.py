from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SOURCE = BASE_DIR / "data" / "scr.csv"
DEFAULT_DATABASE = BASE_DIR / "stat2030.db"
REQUIRED_COLUMNS = ("sid", "name", "dept", "mid", "fin", "absent", "hw")
TABLE_COLUMNS = (*REQUIRED_COLUMNS, "att", "total", "rank", "grade")
GRADE_ORDER = ("A", "B", "C", "F")


def calculate_grades(scores: pd.DataFrame) -> pd.DataFrame:
    """Validate source scores and calculate attendance, totals, ranks, and grades."""
    frame = scores.copy()
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"필수 컬럼이 없습니다: {', '.join(missing)}")

    frame = frame.loc[:, REQUIRED_COLUMNS].copy()
    frame["sid"] = frame["sid"].astype("string").str.strip()
    frame["name"] = frame["name"].astype("string").str.strip()
    if frame["sid"].isna().any() or frame["sid"].eq("").any():
        raise ValueError("학번(sid)은 비어 있을 수 없습니다.")
    if frame["name"].isna().any() or frame["name"].eq("").any():
        raise ValueError("이름(name)은 비어 있을 수 없습니다.")
    if frame["sid"].duplicated().any():
        duplicates = frame.loc[frame["sid"].duplicated(keep=False), "sid"].unique()
        raise ValueError(f"중복 학번이 있습니다: {', '.join(duplicates)}")

    for column in ("mid", "fin", "absent", "hw"):
        try:
            frame[column] = pd.to_numeric(frame[column], errors="raise")
        except (TypeError, ValueError) as error:
            raise ValueError(f"{column} 컬럼에는 숫자만 입력할 수 있습니다.") from error
        if frame[column].isna().any():
            raise ValueError(f"{column} 컬럼에 빈 값이 있습니다.")

    for column, maximum in (("mid", 40), ("fin", 40), ("hw", 10)):
        if not frame[column].between(0, maximum).all():
            raise ValueError(f"{column} 점수는 0점부터 {maximum}점 사이여야 합니다.")
    if (frame["absent"] < 0).any() or not frame["absent"].mod(1).eq(0).all():
        raise ValueError("결석 횟수(absent)는 0 이상의 정수여야 합니다.")

    frame["att"] = frame["absent"].map(
        lambda absent: 10 if absent <= 1 else 8 if absent <= 3 else 6 if absent <= 5 else 0
    )
    frame["total"] = frame["mid"] + frame["fin"] + frame["att"] + frame["hw"]
    frame["rank"] = frame["total"].rank(method="min", ascending=False).astype(int)

    # Integer quotas never exceed the requested cumulative percentages.
    ordered = frame.sort_values(["total", "sid"], ascending=[False, True], kind="stable")
    student_count = len(ordered)
    a_limit = int(student_count * 0.30)
    b_limit = int(student_count * 0.70)
    c_limit = int(student_count * 0.95)
    grades: dict[object, str] = {}
    for position, (index, row) in enumerate(ordered.iterrows()):
        if row["att"] == 0 or row["hw"] == 0:
            grade = "F"
        elif position < a_limit:
            grade = "A"
        elif position < b_limit:
            grade = "B"
        elif position < c_limit:
            grade = "C"
        else:
            grade = "F"
        grades[index] = grade

    frame["grade"] = pd.Series(grades)
    return frame.sort_values(["total", "sid"], ascending=[False, True], kind="stable").reset_index(drop=True)


def _resolve_source_path(source_path: Path) -> Path:
    if source_path.is_file():
        return source_path
    if source_path.suffix.lower() == ".csv":
        for suffix in (".xlsx", ".xlsm", ".xls"):
            candidate = source_path.with_suffix(suffix)
            if candidate.is_file():
                return candidate
    return source_path


def _read_source(source_path: Path) -> pd.DataFrame:
    suffix = source_path.suffix.lower()
    if suffix in {".xlsx", ".xls", ".xlsm"}:
        return pd.read_excel(source_path, dtype={"sid": "string"})
    if suffix == ".csv":
        try:
            return pd.read_csv(source_path, dtype={"sid": "string"}, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(source_path, dtype={"sid": "string"}, encoding="cp949")
    raise ValueError("입력 파일은 CSV 또는 Excel(.xlsx, .xls, .xlsm) 형식이어야 합니다.")


def initialize_database(
    source_path: str | Path = DEFAULT_SOURCE,
    database_path: str | Path = DEFAULT_DATABASE,
) -> pd.DataFrame:
    """Create the SQLite schema and refresh it from a source file when present."""
    source = _resolve_source_path(Path(source_path))
    database = Path(database_path)
    database.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS students (
                sid TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                dept TEXT,
                mid REAL NOT NULL,
                fin REAL NOT NULL,
                absent REAL NOT NULL,
                hw REAL NOT NULL,
                att INTEGER NOT NULL,
                total REAL NOT NULL,
                rank INTEGER NOT NULL,
                grade TEXT NOT NULL
            )
            """
        )
        if source.is_file():
            students = calculate_grades(_read_source(source))
            connection.execute("DELETE FROM students")
            students.loc[:, TABLE_COLUMNS].to_sql(
                "students", connection, if_exists="append", index=False
            )
        else:
            students = pd.read_sql_query("SELECT * FROM students", connection)

    return students


def _reset_lookup() -> None:
    st.session_state["query_result"] = None
    st.session_state["query_sid"] = ""
    st.session_state["query_name"] = ""


def _show_dashboard(students: pd.DataFrame) -> None:
    st.subheader("등급별 분포")
    grade_counts = (
        students["grade"].value_counts().reindex(GRADE_ORDER, fill_value=0)
        .rename_axis("등급").to_frame("학생 수")
    )
    st.bar_chart(grade_counts)

    st.subheader("총점 분포")
    if students.empty:
        st.info("성적 데이터가 없어 그래프를 표시할 수 없습니다.")
    else:
        bins = list(range(0, 106, 5))
        labels = [f"{start}–{start + 4}" for start in bins[:-1]]
        ranges = pd.cut(students["total"], bins=bins, labels=labels, right=False)
        histogram = ranges.value_counts(sort=False).rename_axis("총점 구간").to_frame("학생 수")
        st.bar_chart(histogram)


def _encouragement(grade: str) -> str:
    messages = {
        "A": "훌륭한 성과예요! 꾸준히 노력한 결과를 자랑스럽게 생각하고, 다음 목표에도 도전해 보세요.",
        "B": "좋은 결과를 만들었어요. 잘한 점을 이어가고 조금씩 보완하면 더 큰 성장을 이룰 수 있어요.",
        "C": "수고 많았어요. 이번 결과를 다음 학습의 출발점으로 삼아 한 걸음씩 나아가 봐요.",
        "F": "이번 결과가 여러분의 가능성을 정하는 것은 아니에요. 충분히 쉬고, 작은 목표부터 다시 시작해 봐요. 응원할게요!",
    }
    return messages[grade]


def main() -> None:
    st.set_page_config(page_title="STAT2030 성적 조회", page_icon="📊", layout="wide")
    st.title("STAT2030 성적 조회")
    st.caption("학번과 이름을 입력해 성적을 확인하세요.")

    try:
        students = initialize_database()
    except (OSError, ValueError, sqlite3.Error) as error:
        st.error(f"성적 데이터 처리 중 오류가 발생했습니다: {error}")
        st.stop()
        return

    _show_dashboard(students)
    if not _resolve_source_path(DEFAULT_SOURCE).is_file() and students.empty:
        st.warning(
            f"데이터 파일을 찾을 수 없습니다. {DEFAULT_SOURCE} 또는 같은 위치의 scr.xlsx/.xlsm/.xls 파일을 준비하세요."
        )

    st.subheader("학생 성적 조회")
    with st.form("student_lookup"):
        st.text_input("학번", key="query_sid", placeholder="학번을 입력하세요")
        st.text_input("이름", key="query_name", placeholder="이름을 입력하세요")
        submitted = st.form_submit_button("조회", type="primary")

    if submitted:
        sid = str(st.session_state.get("query_sid", "")).strip()
        name = str(st.session_state.get("query_name", "")).strip()
        if not sid or not name:
            st.session_state["query_result"] = None
            st.warning("학번과 이름을 모두 입력하세요.")
        else:
            matches = students.loc[(students["sid"].astype(str) == sid) & (students["name"].astype(str) == name)]
            st.session_state["query_result"] = matches.iloc[0].to_dict() if not matches.empty else None
            if matches.empty:
                st.error("입력한 학번과 이름이 일치하는 학생을 찾을 수 없습니다.")

    result = st.session_state.get("query_result")
    if result:
        st.success("성적 조회가 완료되었습니다.")
        st.dataframe(
            pd.DataFrame(
                [{
                    "학번": result["sid"],
                    "이름": result["name"],
                    "중간": result["mid"],
                    "기말": result["fin"],
                    "출석": result["att"],
                    "과제": result["hw"],
                    "총점": result["total"],
                    "순위": result["rank"],
                    "등급": result["grade"],
                }]
            ),
            hide_index=True,
            width="stretch",
        )
        st.info(_encouragement(str(result["grade"])))
        st.button("조회 완료", on_click=_reset_lookup)


if __name__ == "__main__":
    main()
