# AI evaluation

* `dataset.json`: 20 hand-labelled enquiries. The rules were developed against these, so scores here are **not** an independent measure.
* `holdout.json`: 12 enquiries written after tuning and scored with no further changes. **Report this one.**
* `run_eval.py`: runs extraction, qualification, matching and drafting against the demo inventory, and writes `results-<set>.json`.

```powershell
cd ..\backend
.venv\Scripts\python ..\evaluations\run_eval.py holdout.json
```

Measured on 2026-12-03, rules mode (no LLM key), holdout set:

| Metric | Result |
|---|---|
| Field-level extraction accuracy (11 fields x 12 cases) | 99.2% |
| Cases with every field correct | 11 / 12 |
| Qualification status correct | 83.3% (10 / 12) |
| Top-ranked match correct, including "no match" cases | 100% (12 / 12) |
| Drafts judged relevant (names top match, or asks for what's missing) | 12 / 12 |
| Unsupported claims in drafts | 0 |
| Crashes | 0 |

Misses: "max 38000" with no unit or "rent"/"budget" keyword was not read as a budget (h02); "Can I come see ... tomorrow" was not recognised as a site-visit request or an urgent timeline (h08).

### With Gemini (`gemini-3.5-flash-lite`), measured 2026-12-04, holdout set

| Metric | Rules | Gemini + rules |
|---|---|---|
| Field-level extraction accuracy | 99.2% | 97.0% |
| Cases with every field correct | 11 / 12 | 8 / 12 |
| Qualification status correct | 83.3% | 83.3% |
| Top-ranked match correct | 100% | 100% |
| Unsupported claims / crashes | 0 / 0 | 0 / 0 |

The first Gemini run scored 94.7%: it invented a budget minimum from a single figure, a bedroom count from "studio", and amenity names the listings do not use. `merge_llm` now drops those (test: `test_llm_guesses_are_dropped`). The remaining Gemini misses are inferences the labels count as wrong: intent "buy" from "finalise" or "sale price", "house" as independent house, and "tomorrow" as a timeline (arguably right; the label was strict). On these short, labelled messages the rules are as good or better; the LLM's value is wording the rules do not cover, which this set barely tests.

Twelve cases is a small sample. Treat these as a regression baseline, not a production accuracy claim. Re-run with an LLM key set to compare providers, and grow the holdout set from real (anonymised) customer messages.
