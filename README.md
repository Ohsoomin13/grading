# Grading 대시보드

Pandas로 출석점수·총점·순위·등급을 계산하고 `stat2030.db`에 저장한 뒤 Streamlit에서 등급 분포, 총점 히스토그램, 학생별 성적을 조회합니다.

## 데이터 준비

프로젝트의 `data/` 디렉터리에 아래 컬럼을 가진 `scr.csv`를 둡니다.

`sid,name,dept,mid,fin,absent,hw`

CSV가 없으면 `scr.xlsx`, `scr.xlsm`, `scr.xls`도 자동으로 찾습니다. Excel 파일은 첫 번째 시트를 읽습니다. CSV는 UTF-8 계열과 CP949를 시도합니다. 점수 범위는 중간·기말 0–40, 과제 0–10이며 결석 횟수는 0 이상의 정수여야 합니다. 학번과 이름은 비워둘 수 없고 학번은 중복될 수 없습니다.

현재 `data/scr.csv`에는 `가상학생01`–`가상학생45`로 표시한 테스트용 가상 학생 45명의 기록이 있습니다. 개인의 실제 성적 데이터가 아니며, 앱은 이 파일을 읽어 `stat2030.db`의 `students` 테이블을 채웁니다. 실제 수업 자료로 바꿀 경우 같은 컬럼 형식으로 CSV를 교체하면 됩니다.

## 설치 및 실행 (WSL2 Ubuntu)

`uv`를 설치한 뒤 다음을 실행합니다. 이 프로젝트의 가상환경 디렉터리 이름은 `grading`입니다.

```bash
cd /home/ohsoomin/prj/grading
uv init --app --name grading   # 새 프로젝트를 처음 만들 때만 실행
uv add streamlit pandas openpyxl xlrd
uv add --dev pytest
uv venv grading
UV_PROJECT_ENVIRONMENT=grading uv sync --dev
```

`sqlite3`는 Python 표준 라이브러리이므로 별도 `uv add sqlite3` 설치가 필요하지 않습니다.

```bash
UV_PROJECT_ENVIRONMENT=grading uv run streamlit run app.py
```

터미널에 표시된 Local URL을 열면 됩니다. 기본 주소는 `http://localhost:8501`이며, WSL2에서는 보통 Windows 브라우저에서도 같은 주소로 접속할 수 있습니다.

## 등급 계산 규칙

- 출석점수: 결석 0–1회 10점, 2–3회 8점, 4–5회 6점, 6회 이상 0점
- 총점: 중간 + 기말 + 출석 + 과제
- 순위: 총점 내림차순, 동점자는 같은 공동 순위
- 등급 구간은 반 전체 인원 기준으로 누적 30%, 70%, 95% 정수 할당량을 내림 처리하여 A/B/C/F에 배정합니다. 같은 점수 경계에서는 학번 오름차순으로 안정적으로 할당합니다.
- 출석 0점 또는 과제 0점은 비율 할당보다 우선하여 F입니다. 이 예외로 인해 실제 등급별 인원은 할당량보다 적을 수 있습니다.

## 테스트

```bash
UV_PROJECT_ENVIRONMENT=grading uv run pytest -q
```
