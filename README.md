# The Analyst Translator (Team 6, BAF.50022)

매수 의견을 유지한 국내 증권사 리포트에서 악재를 돌려 말한 표현(SNL)이 이후 목표가·이익 추정치 수정과 주가를 예측하는지 본다.

- 결과: [docs/REPORT.md](docs/REPORT.md)
- 전체 설명: [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md)

## 폴더 구조 (12/2 정리)

```
Final_Team_Project/
├─ 01_data ~ 07_nb.ipynb   파이프라인. 경로가 os.getcwd() 기준이라 루트에서 실행한다
├─ docs/
│  ├─ REPORT.md            최신 결과 (RQ별 답, GPT 지수 기준)
│  ├─ PROJECT_GUIDE.md     프로젝트 전체 설명, 처리 과정, 결과 기록
│  ├─ DATA_SPEC.md         실행 순서, 변수 정의
│  ├─ LABEL_GUIDE.md       라벨 기준 (12/2, 완곡 표현 / 축소 프레이밍)
│  ├─ [Team 6] ...Proposal_F.pdf
│  └─ _archive/            지난 문서 (아래 표)
├─ data/
│  ├─ raw/                 원천 데이터 (naver, pead, kind, quantiwise, KR_주가데이터_20261117)
│  ├─ dict/                사전 입력 (hedge_dict_seed.csv, neg_words.csv), 확장 후보 (hedge_candidates.csv)
│  ├─ labels/              사람 라벨 (label_sheet_1~6.xlsx, web_raw/, V3_REVIEW.xlsx)
│  ├─ llm/                 서브에이전트 LLM 라벨 (파일럿 600, 학습 4,000)
│  ├─ *.parquet            노트북 출력 (DATA_SPEC.md 참고)
│  └─ _deprecated/         예전 버전 출력
├─ llm_handoff/            외부 LLM 라벨링 전달 폴더
│  ├─ main_buy_kept_full_luna/   GPT 전체 문장 라벨 (메인 지수 원본)
│  ├─ main_buy_kept_pilot_100, _1000/   파일럿 (전체 실행에서 1,100문장 재사용)
│  ├─ input/, output/      학습·파일럿 문장과 라벨 (07 나이브 베이즈 학습용)
│  └─ _deprecated/
└─ _deprecated/            쓰지 않는 노트북·시트
```

실행 순서: 01 → 02 → 03 → 04 → 05 → 07 → 06. 커널과 시간은 [DATA_SPEC.md](docs/DATA_SPEC.md)에 있다. 03만 `.venv_tone`, 나머지는 `../.venv`를 쓴다.

## 저장소에 없는 파일

용량이 크거나 라이선스가 있는 데이터는 GitHub에 올리지 않았다(`.gitignore`). 팀 공유 폴더에서 받아 같은 경로에 둔다.

- `data/raw/` 전체 (네이버 리포트, QuantiWise, KIND, KR 주가데이터)
- `data/report_panel.parquet`, `data/daily.parquet`, `data/sentences.parquet`, `data/sentence_flags.parquet`, `data/sentence_tone.parquet`, `data/tone_parts/`
- `llm_handoff/main_buy_kept_full_luna/`의 `sentences.parquet`, `queue.parquet`, `candidate_labels.parquet`, `batches/`
- `data/labels/` 전체 (사람 라벨 시트, 라벨링 웹페이지 원본), `llm_handoff/input/`, 파일럿 라벨 CSV: 리포트 문장이 들어 있다
- 제안서 PDF

06만 다시 돌리려면 `report_panel.parquet`, `daily.parquet`, `llm_handoff/main_buy_kept_full_luna/sentences.parquet`가 있으면 된다. 나머지 지수 파일은 저장소에 있다.

## 지난 버전 (지우지 않고 분리)

| 위치 | 파일 | 왜 안 쓰나 | 대신 |
|---|---|---|---|
| `docs/_archive/` | `DIRECTION_1124.md` | 교수님 피드백 직후 계획. 이후 바뀐 내용 반영 안 됨 | REPORT.md, PROJECT_GUIDE.md |
| | `TEAM_UPDATE_1128.md` | 11/28 팀 공유용 요약 | REPORT.md |
| | `METHODOLOGY_REVIEW_1124.md` | 방법론 리뷰 원문 (반영 결과는 PROJECT_GUIDE §5.5–5.7) | PROJECT_GUIDE.md |
| | `TIE_REVIEW_1130.md` | 3:3 문장 검토 기록 (확정 끝) | `data/label_adjudication.csv` |
| | `LABEL_GUIDE_v2_1130.md`, `LABEL_GUIDE_v3_1201.md` | 한 지수 기준 (사람 6명 라벨은 v2) | LABEL_GUIDE.md (12/2 두 지수) |
| `data/_deprecated/` | `text_measures_v2`, `text_measures_v3` | 12/1 사전 규칙 출력 | `data/text_measures.parquet` |
| | `nb_measures_v1`, `nb_measures_v2` | 예전 나이브 베이즈 출력 | `data/nb_measures.parquet` |
| | `llm/labels_pilot_v1·v2`, `labels_train_v1·v2` | 예전 지시문의 서브에이전트 라벨 | `data/llm/labels_*.parquet` |
| `llm_handoff/_deprecated/` | `output_v1/`, `output_v2/` | 위 v1·v2 라벨의 원본 CSV | `llm_handoff/output/` |
| | `gold300_input.csv` | 정답 300문장을 GPT에 따로 보내려던 파일. 전체 실행에 이미 포함되어 필요 없음 | `main_buy_kept_full_luna/` |
| `_deprecated/` | `06_analysis_nb.ipynb` | 06을 나이브 베이즈 지수로 돌린 12/1 사본 | 06의 측정 방식 비교 셀 (Side by side) |
| | `label_sheet.xlsx` | 11/19 첫 라벨 표본 (폐기한 표본) | `data/labels/label_sheet_1~6.xlsx` |

`_deprecated`, `_archive` 안의 노트북·파일은 경로를 고치지 않았으므로 그대로 실행되지 않는다. 확인 후 필요 없으면 폴더째 지워도 된다.
