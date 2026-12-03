# Data Spec — The Analyst Translator (Team 6)

1행 = 리포트 1건. 기간 설정은 각 노트북 첫 셀의 `START`, `END`, `BUILD_END`.
현재: `START=2011-01-01`, `END=2026-09-15`(QuantiWise 가격 마지막 날), `BUILD_END=2018-12-31`(사전 구축 / 검정 분할).

## 실행 순서

| 순서 | 노트북 | 커널 | 하는 일 | 시간 | 결과 파일 |
|---|---|---|---|---|---|
| 1 | `01_data.ipynb` | `.venv` | 리포트 패널: 목표가·추정치 변경, 실적발표·SUE, KIND 공시, 규모·B/M | 1분 | `report_panel.parquet` |
| 2 | `02_text.ipynb` | `.venv` | 1페이지 -> 문장 분리, Kiwi 형태소 | 12분 | `sentences.parquet`, `report_text_info.parquet` |
| 3 | `03_tone.ipynb` | **tone (py3.12, MPS)** | KR-FinBERT 문장 감성 (끊겨도 이어서 계산) | 2~3시간 | `tone.parquet`, `sentence_tone.parquet` |
| 4 | `04_hedge_dict.ipynb` | `.venv` | 사전 지수(완곡 표현·축소 프레이밍), 사람 라벨 집계, 두 지수 정답 | 50분 | `text_measures.parquet`, `sentence_flags.parquet`, `dict/hedge_candidates.csv`, `label_gold.parquet`, `label_gold_v3.parquet` |
| 5 | `05_llm.ipynb` | `.venv` | LLM 라벨. 메인은 마지막 두 셀: GPT 전체 문장 라벨(`llm_handoff/main_buy_kept_full_luna/`)을 리포트 지수로 묶고 정답 대비 정확도 계산, 1차·2차 판정 일치도 | 1분 | `llm_measures.parquet` |
| 6 | `07_nb.ipynb` | `.venv` | 나이브 베이즈 SNL (보조) | 수 분 | `nb_measures.parquet` |
| 7 | `06_analysis.ipynb` | `.venv` | RQ1~RQ6 회귀 (결과 정리는 `docs/REPORT.md`) | 30분 내외 | 노트북 출력 |

- 커널 두 개: `.venv`(Python 3.14, 프로젝트 공용)와 `.venv_tone`(Python 3.12, torch 2.7.1). 메인 `.venv`의 torch는 macOS 14에서 애플 GPU를 쓰지 못해 03만 따로 돈다.
- 03은 충전기를 연결하고 덮개를 연 상태에서 실행할 것. 잠자기에 들어가면 GPU 작업이 멈춘다. 터미널에서 실행 예:
  `caffeinate -i ../.venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=36000 --ExecutePreprocessor.kernel_name=tone312 03_tone.ipynb`
- 팀이 고치는 파일 (12/2 폴더 정리 후 경로)
  - `data/dict/hedge_dict_seed.csv`: 시드 사전
  - `data/dict/neg_words.csv`: 부정어·직설·추측 목록. 12/2 펀더멘털 악재 목록 `neg_words_v3`는 04 셀 11 안에 있다.
  - `data/dict/hedge_dict.csv`: Judge 후 최종 사전. 있으면 04가 시드 대신 쓴다(현재 없음).
  - `data/labels/label_sheet_1~6.xlsx`: 사람별 검증 라벨(v2 기준)
  - `data/labels/V3_REVIEW.xlsx`: 두 지수 재판정 160문장. 기준은 `docs/LABEL_GUIDE.md`.
- 사전을 바꾸면 04 → 06 순서로 다시 실행한다. `label_sheet_*.xlsx`는 하나라도 있으면 덮어쓰지 않는다.

## 원천 데이터 (`data/raw/`)

폴더 전체 구조는 프로젝트 루트의 `README.md`를 본다.

| 폴더 | 파일 | 내용 | 기간 |
|---|---|---|---|
| `naver/` | `reports_<연도>.parquet` | 네이버 종목분석 리포트 89,785건: 메타·의견·목표가·본문 | 2007-12 ~ 2026-11 |
| | `estimates.parquet` | 리포트 요약표 추정치 (리포트×지표×회계연도) | 〃 |
| | `analysts.parquet` | 리포트별 애널리스트 이름·이메일 | 〃 |
| `pead/` | `pead_ml_dataset.csv` | 실적발표 이벤트 13,255건 × 85열 (QuantiWise, 추정기관 4곳 이상) | 2011-01 ~ 2026-07 |
| | `unzipped/.../numeric_events_enriched.json` | 실적발표 이벤트 13,480건 (발표일, SUE, 추정기관 수) | 2011-01 ~ 2026-08 |
| | `unzipped/.../benchmark_db_snapshot.csv` | KOSPI·KOSDAQ 일별 지수 | 2015-01 ~ 2026-09-15 |
| `kind/` | `capital_change`, `cb_bw`, `self_stock`, `supply_contract` `.csv` | KIND 공시 이벤트 | 2015-01 ~ 2026-08 |
| `quantiwise/` | (업로드 예정) STOCK_PEAD_DATA·BM_INDEX_DATA 엑셀 | 일별 수정주가·시총·거래정지·지수 | 2010-12 ~ 2026-09-15 |
| `KR_주가데이터_20261117/` | 일별 수정주가(quantdb, 폴더 안 README) | 일별 주가·시장 | 2010-12 ~ 2026-11-17 |
| `../case2-20260919/` | `DataGuide_Korea_2000_2025.csv` | 연간 재무 (자본·주식수·주가) | ~2025 |

## 가공 데이터 (`data/`)

### `report_panel.parquet` — 01_data

**키**
| 변수 | 정의 |
|---|---|
| `report_id` | 네이버 리포트 번호 (모든 파일 조인 키) |
| `write_date`, `event_date` | 작성일 / 작성일 이후 첫 거래일 |
| `item_code`, `broker_code`, `analyst_id` | 종목(6자리), 증권사, 대표 애널리스트(이메일, 없으면 이름) |
| `build` | 1 = 사전 구축 표본(`≤ BUILD_END`) |

**목표가·의견 (같은 증권사·같은 종목 직전/다음 리포트 기준)**
| 변수 | 정의 |
|---|---|
| `tp_chg` | 목표가 / 직전 목표가 − 1. \|변화\|>50%는 분할·무상증자로 보고 결측(`tp_flag`=1) |
| `tp_cut`, `tp_raise` | 하향 / 상향 더미 |
| `upside` | 목표가 / 작성일 주가 − 1 (네이버 주가, 2020년 이후만 있음) |
| `tp_dev` | 목표가 / 타 증권사 최근 90일 목표가 평균 − 1 |
| `n_peer` | 최근 90일 커버 증권사 수 |
| `opinion_chg` | 의견 상향 +1 / 유지 0 / 하향 −1 |
| `initiation`, `days_since_prev`, `report_type` | 첫 커버, 직전 리포트 간격, 제목 기준 review/preview/initiation/other |
| **`next_tp_cut`** (H2) | 다음 리포트(180일 이내)에서 목표가 하향 = 1 |
| `next_tp_chg`, `days_to_next`, `analyst_chg` | 다음 목표가 변화율, 간격, 애널리스트 교체 여부 |

**실적 추정치 (요약표, FY1 = 표의 첫 추정 연도)**
| 변수 | 정의 |
|---|---|
| `op_fy1`, `op_fy2`, `eps_fy1`, `eps_fy2`, `ni_fy1`, `rev_fy1` | 영업이익(원)·EPS(원)·지배순이익·매출 추정치 |
| `op_rev_fy1`, `eps_rev_fy1`, `op_rev_fy2`, … | 직전 리포트의 같은 회계연도 추정치 대비 변화율 (해가 바뀌면 직전 FY2와 비교), 1/99% 윈저 |
| `est_rev`, `est_cut`, `est_raise` | `op_rev_fy1` (없으면 `eps_rev_fy1`) 기준 |
| `next_est_cut` | 다음 리포트에서 추정치 하향 = 1 |
| `next_est_rev` | 다음 리포트의 추정치 변화율 (`est_rev`와 같은 정의, 180일 이내) |
| `next_op_rev`, `next_eps_rev` | 다음 리포트의 영업이익만 / EPS만 추정치 변화율 |
| `cons_rev_60`, `cons_cut_60` | 리포트 이후 60일 안에 리포트를 낸 다른 증권사들의 추정치 변화율 평균 / 하향 비율 (고정 집단 컨센서스 아님) (증권사별 첫 리포트, 표본 끝 60일은 결측) |
| `est_dev` | 영업이익 추정 / 타 증권사 최근 90일 평균 − 1 |
| `fe_op_fy1` | 사후 예측오차 = (추정 − 실제) / \|실제\|, 실제 = 이후 리포트들의 `A` 값 중앙값 |

요약표가 추출되지 않은 리포트(세로형 표 등)는 결측. EPS 커버리지가 가장 높음(약 67%).

**실적 발표 (PEAD)**
| 변수 | 정의 |
|---|---|
| `last_t0`, `days_since_earn`, `near_earn` | 직전 실적 발표일, 경과 거래일, 발표 후 3거래일 이내 = 1 |
| `sue_op` | 직전 실적의 SUE = (잠정 영업이익 − 전일 컨센서스) / 컨센서스 표준편차 |
| `sue_ni`, `surprise_pct`, `cons_uncertainty`, `rev_20d`, `rev_60d`, `num_level` | 순이익 SUE, 서프라이즈 %, 컨센서스 이견도, 발표 전 20·60일 컨센서스 변화, 추정기관 수 |
| `reaction_t0`, `reaction_t1`, `runup_20d`, `mom_12m`, `vol_60d` | 발표일 반응, 발표 전 상승, 12-1 모멘텀, 60일 변동성 |
| `log_mktcap`, `per_fwd_rk`, `pbr_fwd_rk`, `roe_ttm` | 규모, 선행 PER·PBR 백분위, ROE |
| `foreign_net_20d`, `inst_net_20d`, `short_ratio_20d` | 외국인·기관 순매수, 공매도 비중 |
| `kospi_ret_1m`, `kospi_dd`, `sector`, `market` | 시장 국면, 업종, 시장 |
| `next_t0`, `days_to_earn`, `next_sue`, `next_reaction` | 리포트 이후 첫 실적 발표 (추가 RQ용) |
| `drift_20`, `drift_60` | 직전 실적 발표 다음 거래일 종가부터 20/60거래일 시장 대비 초과수익 (PEAD `fwd_excess_20`, `fwd_excess`) |
| `next_drift_20`, `next_drift_60` | 다음 실적 발표 기준 같은 값 |
| `in_pead` | PEAD 유니버스(추정기관 4곳 이상 종목) 여부 |

직전 실적이 130거래일보다 오래됐으면 PEAD 통제변수는 결측.

**기타 통제**
| 변수 | 정의 |
|---|---|
| `kind_capital_change`, `kind_cb_bw`, `kind_self_stock`, `kind_supply_contract`, `kind_event` | 리포트 후 [0,+40] 거래일 안에 해당 공시 (2015년 이후) |
| `size`, `bm`, `log_bm` | DataGuide 직전 회계연도 시가총액(log) · 장부/시가 (4월 이후 반영) |
| `n_rep_day`, `ym` | 같은 종목 당일 리포트 수, 연-월 (FE용) |

### `sentences.parquet` — 02_text
| 변수 | 정의 |
|---|---|
| `report_id`, `sent_id` | 리포트, 1페이지 문장 순서 (0 = 제목) |
| `is_title` | 제목 행 |
| `sent` | 문장 원문 (줄바꿈 복원, 표·면책 줄 제거) |
| `morph` | Kiwi 형태소 `원형/품사` (예: `아쉽/VA-I 이익/NNG 증가/NNG`) |

### `report_text_info.parquet` — 02_text
`n_sent` (1페이지 문장 수), `ocr_all` (모든 페이지 OCR).

### `tone.parquet` / `sentence_tone.parquet` — 03_tone
| 변수 | 정의 |
|---|---|
| `fb_pos`, `fb_neg`, `fb_tone` | 문장별 KR-FinBERT 긍정·부정 확률, `fb_tone = fb_pos - fb_neg` (-1 ~ +1) |
| `tone` | 1페이지 본문 문장 `fb_tone` 평균 (일반 감성, 통제변수) |
| `fb_neg_share` | 부정 확률 > 0.5인 문장 비율 |
| `tone_title` | 제목의 `fb_tone` |

### `text_measures.parquet` — 04_hedge_dict (리포트 단위)
| 변수 | 정의 |
|---|---|
| **`hedge`** | 축소 프레이밍 문장 비율 (12/2). 12/1 v3 정의에서 시간·인내 표현을 뺀 것. 12/1 정의: 펀더멘털 악재(주가·밸류에이션만 언급 제외) + 약하게 만드는 장치(전환 구조, 일회성·일시적 탓, 이미 반영·우려 과도, 시간·인내) |
| `hedge_v2` | 11/30 규칙의 완곡 문장 비율 (정도 표현·완곡 평가어·부담 포함, 비교용) |
| `soft_dict` | 완곡 표현 (12/2): 펀더멘털 악재 + 부드러운 말 (`d_degree` 정도 표현, `d_softword` 완곡 평가어·부진을 돌려 부르는 말) |
| `d_turn`, `d_oneoff`, `d_priced` | 축소 프레이밍 장치별 문장 비율 (`hedge` = 셋 중 하나). `d_patience`는 시간·인내 표현 비율(완곡 표현에 포함) |
| `hedge_degree`, `hedge_temporary`, `hedge_soft_eval`, `hedge_concession`, `hedge_burden` | 범주별 문장 비율 (정도 완화, 시간 한정, 완곡 평가어, 양보·전환, 부담·제한) |
| `hedge_title` | 제목이 완곡표현이면 1 |
| `hedge_abn` | `hedge` - 같은 애널리스트의 직전 1년 평균 (없으면 증권사 평균) |
| `hedge_ratio` | 완곡 / (완곡 + 직설) 문장 |
| `blunt`, `neg_share`, `uncertain` | 직설 부정, 부정어 포함, 추측 표현 문장 비율 |
| `n_sent`, `n_hedge`, `n_blunt`, `n_neg`, `n_unc`, `any_hedge` | 문장 수 집계 |
| `neg_all`, `n_negall` | 펀더멘털 악재 문장 비율 / 수 (v3, 12/1) |
| `snl_share` | 축소 프레이밍 / 악재 문장 (악재 문장이 없으면 NaN). `hedge = neg_all × snl_share` |
| **`snl_any`**, `n_snl`, `snl_any_share` | 사전 대표 SNL (12/2): 완곡 표현 또는 축소 프레이밍 문장 비율 / 수 / 악재 문장 대비 비율 |

문장 판정 규칙 (11/28 라벨 기준과 통일): 사전 패턴이 있고, (`needs_neg` = 0 이거나 같은 문장에 부정어 또는 직설 부정어가 있으면) 완곡 문장. 그 문장만 본다. 직설 부정어와 완화 장치가 같이 있으면 완곡으로 본다. 패턴은 형태소 원형 또는 원문 문자열로 찾는다(12/1, 형태소 쪼개짐 버그 수정). 양보·전환은 원문에서 부정 표현이 전환 표현보다 앞에 있고 뒤에는 없을 때만 인정(부정 + 전환 + 긍정 → 1).

### `sentence_flags.parquet` — 04_hedge_dict (문장 단위)
`sentences.parquet` + `neg_anchor`, `neg_prev`, `blunt`, `uncertain`, 범주별 `h_<범주>`, `hedge`.

### `llm_measures.parquet` — 05_llm 마지막 셀 (12/2, **메인 지수**)
매수 유지 리포트 30,313건. 원자료는 `llm_handoff/main_buy_kept_full_luna/sentence_labels.parquet`(문장 632,976개, `report_id`·`sent_id`로 연결)이다. 분모는 1페이지 본문 문장 수다.
| 변수 | 정의 |
|---|---|
| **`snl_llm`** | GPT가 완곡 표현 또는 축소 프레이밍으로 본 문장 비율 (06 메인 SNL) |
| `soft_llm`, `hedge_llm` | 완곡 표현(`softened`) / 축소 프레이밍(`euphemism`) 문장 비율 |
| `neg_llm`, `blunt_llm` | 펀더멘털 악재 / 직설 부정 문장 비율 |
| `snl_llm_share` | `snl_llm / neg_llm` (악재 문장이 없으면 NaN) |
| `t_plain`, `t_blunt`, `t_soft`, `t_frame`, `t_both` | (12/3) 악재 문장을 겹치지 않게 나눈 유형별 문장 비율: 그냥 악재, 직설, 완곡 표현만, 축소 프레이밍만, 둘 다 |
| `frame_concession`, `frame_temporary`, `frame_other` | (12/3) 축소 프레이밍 장치별 문장 비율: 양보·전환, 일회성·일시적 탓, 이미 반영·우려 과도 |
| `c_miss`, `c_delay`, `c_cost`, `c_demand`, `c_earn`, `c_other` | (12/3) 악재의 내용 유형별 문장 비율 (규칙): 기대 대비 미달, 지연·더딤, 비용, 수요·업황, 실적 감소, 그 밖. `cs_`는 그중 완곡 표현만 있는 문장, `cp_`는 그냥 쓴 악재 문장 |

### 사람 라벨·정답
| 파일 | 내용 |
|---|---|
| `label_key.parquet` | 검증 300문장(`vid`, `report_id`, `sent_id`, 층, 가중치) |
| `labels/label_sheet_1~6.xlsx`, `labels/web_raw/` | 6명 독립 라벨(v2 한 지수 기준, 11/28~30), 웹페이지 원본 JSON |
| `label_adjudication.csv`, `label_gold.parquet` | 3:3 문장 판정, v2 다수결 정답 |
| `labels/V3_REVIEW.xlsx` → `label_gold_v3.parquet` | 두 지수 정답(`gold_soft`, `gold_frame`). 160문장 재판정, 나머지 140문장은 0 |

## 일별 주가 (11/30 추가)
`data/raw/KR_주가데이터_20261117/`(quantdb, README 참고)로 01에서 `data/daily.parquet`(`date`, `item_code`, `ret`, `mkt_ret`)를 만든다. 수익률은 `adj_close_linked`, 시장은 종목 소속 지수(KOSPI/KOSDAQ, 2015-01 ~ 2026-09-15). QuantiWise 대조 불일치 493건과 |수익률| > 31%는 결측. 06의 H3에서 `car_0_1`, `car_1_1`, `car_1_5`, `car_2_40`, `car_m20_m1`(시장조정 누적초과수익)을 종목-일 단위로 계산.
아직 안 한 것: 리포트일 기준 `size`·`mom_12_1`·`vol_60d`, 2020년 이전 `upside`(원주가 `close`로 가능).
