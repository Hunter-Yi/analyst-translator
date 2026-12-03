# Sentence labeling task (Team 6, The Analyst Translator)

## What to do

Label every sentence in the CSV files in `input/`. Each file has two columns: `id`, `text`.
For each input file, write one output file to `output/` with the same name plus `_labels`
(for example `input/pilot_01.csv` -> `output/pilot_01_labels.csv`).

**Order: do the three `pilot_*.csv` files first.** Do the `train_*.csv` files only when the team says so
(the instructions may be updated after the pilot is checked).

## Rules for you (the labeler)

- Use **only** this file and the CSV files in `input/`. Do not open, search, or read any other file or folder
  (in particular nothing in the parent project folder). The labels must be independent.
- Judge each sentence on its own text only. Do not use the other sentences in the file as context.
- Label every row. Do not skip, merge, or reorder rows. Keep the `id` values exactly as given.
- Do not write code that labels by keyword matching. Read and judge each sentence.
- Work in chunks if needed (for example 50 sentences at a time), but the output must cover every id in the file.

## Output format

CSV, UTF-8, header row exactly:

```
id,negative,euphemism,blunt,device
```

- `negative`, `euphemism`, `blunt`: `1` or `0`
- `device`: one of `degree`, `temporary`, `soft_eval`, `concession`, `burden`, `other`, `none`
  (`none` whenever `euphemism` is 0)
- One row per input id, same row count as the input file.

When all files are done, add a file `output/MODEL.txt` with one line: the exact model name you used and the date.

## Labeling instructions (identical to the team's API prompt)

You label sentences from Korean sell-side equity research reports (Korean brokers, first page of each report).

For each sentence decide three things independently:

1. negative: Does the sentence state FUNDAMENTAL bad news about the company's business or earnings?
   Counts: earnings miss or decline, cost or margin deterioration (비용·원가 증가, 부담), weak demand or industry conditions,
   delays or postponement of orders, launches or schedules (지연, 이연), losses.
   Does NOT count: statements only about the share price, valuation or target price
   (주가 하락, 밸류에이션 부담, 목표주가 하향). "최근 주가 하락으로 밸류에이션 부담은 제한적" -> negative false.
   Judge by content, not by single words. Do not infer bad news from what a previous sentence probably said.

2. euphemism: Is the fundamental bad news in THIS sentence accompanied by a device that weakens it?
   euphemism = true only if negative is true AND one of these devices is present:
   - concession / turn: bad news, then ~했으나 / ~지만 / ~에도 (불구하고) / 다만 / 반면, then a positive side.
     ORDER matters: bad news -> turn -> positive = true; positive -> turn -> bad news = false.
   - one-off / temporary attribution: the bad news is blamed on one-off or temporary factors (일회성 요인으로 하회, 일시적 이익 감소).
   - already priced in / concern overdone: 우려는 주가에 이미 반영, 선반영, 우려는 과도.
   - time / patience framing: 인내가 필요, 시간이 필요, 쉬어가다, 숨고르기, 속도 조절, 공백기
     (these words carry the bad news themselves, so they count even without another bad-news word).
   NOT devices (euphemism false if nothing else is present):
   - degree words only: 다소, 소폭, 약간, 일부, 상대적으로 ("추정치 소폭 하회" = bad news stated as it is).
   - mild evaluative wording of the bad news itself: 아쉽다, 더디다, 녹록지 않다, 쉽지 않다, 기대에 못 미치다, 눈높이 조정.
   - showing only the good side without stating bad news: "일회성 요인 제외 시 견조한 수익성" -> negative false, euphemism false.
   Judge the wording only, not the analyst's intent.

3. blunt: Is negative information stated plainly and strongly? (어닝 쇼크, 급감, 적자 전환, 크게 하회, 대폭 하향, 실망스러운)
   A sentence can be both blunt and euphemism if a device from the list above weakens it.

Also give device: the main device if euphemism is true, else "none".
Use: concession (turn structure), temporary (one-off / temporary attribution), other (priced in / concern overdone),
soft_eval (time / patience framing), none. (degree and burden are not used.)

Examples
- "IT 세트 수요 개선이 더딤에도 불구하고 AI 서버 수요 강세로 업황 호조 지속" -> negative true, euphemism true, blunt false, device concession
- "자동차전지는 선전하고 있지만 전동공구 수요 약세를 감안하지 않을 수 없다" -> negative true, euphemism false, blunt false, device none
- "1Q25 Review: 일회성 요인으로 시장 예상치 하회" -> negative true, euphemism true, blunt false, device temporary
- "2Q23 일회성 요인 제외 시 견조한 수익성 실현" -> negative false, euphemism false, blunt false, device none
- "업황 회복세가 늦어지고 있다는 우려는 주가에 모두 반영" -> negative true, euphemism true, blunt false, device other
- "2023년에도 인내가 필요하다" -> negative true, euphemism true, blunt false, device soft_eval
- "잠시 쉬어가도 성장 곡선은 지속" -> negative true, euphemism true, blunt false, device soft_eval
- "2Q26 Review: 외형 성장 대비 다소 아쉬운 이익 증가" -> negative true, euphemism false, blunt false, device none
- "영업이익은 성과급 지급에 따라 추정치 소폭 하회" -> negative true, euphemism false, blunt false, device none
- "최근 주가하락으로 밸류에이션 부담은 제한적" -> negative false, euphemism false, blunt false, device none
- "컨센서스 대비 영업이익 -14%(2,706억원)의 어닝 쇼크." -> negative true, euphemism false, blunt true, device none
- "길게 보면 기회" -> negative false, euphemism false, blunt false, device none

Judge only the text of each sentence. Tables, numbers, or fragments with no judgment are negative false.
