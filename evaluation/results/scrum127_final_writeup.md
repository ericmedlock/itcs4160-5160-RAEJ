# SCRUM-127 write-up: full context vs. RAG (scrum127_final)

## Run

- Command:
  `nohup python -m evaluation.run_eval --modes full,rag --prompts v1 --runs 3 --prompt-cache unknown --tag scrum127_final > evaluation/results/scrum127_final_run.txt 2>&1 &`
- Date: 2026-11-20, started 11:59 EST (16:59:17 UTC), finished 14:07 EST.
- Provider: LM Studio (`lmstudio`), OpenAI-compatible API at `http://localhost:1234/v1`.
- Model: `openai/gpt-oss-20b` (MLX, MXFP4), temperature 0.
- Machine: local LM Studio on Eric's Mac (not the Mac mini used for earlier runs).
- Context length as reported by LM Studio (`/api/v0/models/openai/gpt-oss-20b`): `loaded_context_length` 40960
  (`max_context_length` 131072).
- Prompt-cache setting: `unknown` (recorded, not measured).
- Grammar format `text`, SIMILARITY_THRESHOLD 0.69, gold set `data/gold_set.json` (25 sentences × 3 runs per mode,
  150 calls), fact_translation ids 968–1117.
- Code commit the run was made on: `13053afa0ba1ea4ac86356537fa0cce19729df61` (branch `justin`).

## Full context vs. RAG (copied from scrum127_final.md)

| Metric | RAG | Full context | Full ÷ RAG |
|---|---|---|---|
| Word F1 (mean) | 0.775 | 0.278 |  |
| Exact match | 4.0% | 0.0% |  |
| chrF++ (mean across runs) | 56.92 | 18.65 |  |
| Latency median (ms) | 2,835 | 9,660 | 3.4× |
| Latency p95 (ms) | 4,335 | 43,760 | 10.1× |
| Tokens in (mean) | 1,177 | 27,508 | 23.4× |
| Tokens out (mean) | 382 | 449 | 1.2× |

## Checks

**Truncation:** `possibly_truncated` is 0 of 75 for the full group (and 0 of 75 for RAG). Full-mode prompts were
estimated at 27,434 tokens (o200k, mean) and the server reported reading 27,504–27,510 tokens on every call, so the
whole prompt fit in the 40,960 context. The full-mode results are valid on this criterion.

**Fallbacks:** full 0 / 75, RAG 0 / 75. JSON valid on first reply: 100% in both groups.

**Quality regression check (RAG group vs. the existing RAG baseline, scrum136_after_rerun / scrum158_order):**

| Metric | Baseline (scrum158_order) | This run (scrum127_final, RAG) | Difference |
|---|---|---|---|
| Word F1 (mean) | 0.775 | 0.775 | 0.000 |
| Exact match | 0.0% | 4.0% | +4.0 points (3 of 75 calls) |
| chrF++ (mean across runs) | 55.83 | 56.92 | +1.09 |
| Tokens in (mean) | 1,177 | 1,177 | 0 |
| Latency p50 / p95 (different hardware) | 11.3 s / 18.1 s | 2.8 s / 4.3 s | not comparable |

Word F1 and chrF++ are within the ~0.03 / ~3 point tolerance: no regression. Latency is not comparable because
the baseline ran on the Mac mini and this run ran on Eric's Mac.

Observation, not a regression under the stated criteria: identical output across the 3 runs was 40% for RAG here
vs. 100% in the baseline, at temperature 0 in both. Full mode was 100% identical in this run. Not investigated.

**Latency caveat for the full group:** the Mac went to sleep on battery partway through the full-mode third run
(roughly 12:20–14:00 EST) and the run only advanced during short maintenance wakes until it was plugged in. The
first 50 full-mode calls (machine awake) had p50 9,482 ms / p95 31,883 ms; the last 25 (overlapping the
sleep/battery period) had p50 20,147 ms / p95 44,609 ms. The overall full-mode median (9,660 ms) is barely affected;
the full-mode p95 (43,760 ms) is inflated by that period and should not be quoted as a clean number. The RAG group
ran entirely on AC power after the machine was awake. Token counts and quality are unaffected.

## Full ÷ RAG ratios (for the poster)

- Tokens in (mean): 27,507.6 ÷ 1,177.36 = **23.4**
- Latency p50: 9,660 ms ÷ 2,835 ms = **3.4**

## The earlier LM Studio full-mode failure (F1 0.05–0.07)

**Truncation ruled out as the cause.** The prototype runs are `evaluation/results/gold_full_38k_oom.json`
(EN→YO word F1 0.050) and `gold_full_38k.json` (0.072), both LM Studio `openai/gpt-oss-20b` at 38,447 context on the
Mac mini. In those runs 21 of 25 and 19 of 25 calls failed with HTTP 400
`[METAL] Command buffer execution failed: Insufficient Memory`, and each failed call was scored as an empty output.
The 4 and 6 calls that did complete show the server reading 29,251–29,254 prompt tokens, i.e. the whole prompt
(about 28.5K–29.2K tokens), so those prompts were not cut off. The low F1 came mostly from GPU out-of-memory errors.
This run supports that: with enough memory and a 40,960 context, LM Studio read every full prompt (0 / 75 truncated,
0 fallbacks) and full mode scored word F1 0.278. That is still well below RAG, so the remaining gap is model quality
with the whole dictionary in the prompt, not truncation.

## Trade-off (preliminary: n = 25 sentences, one constructed language, one model, temperature 0)

Putting the whole dictionary and grammar in the prompt cost 23.4× more input tokens (27,508 vs. 1,177 per call)
and was 3.4× slower at the median (9.7 s vs. 2.8 s), yet translated worse: word F1 0.278 vs. 0.775, chrF++ 18.65
vs. 56.92, and 0% vs. 4% exact match. RAG was cheaper, faster and more accurate on every measured quality metric.
Full context also had a much longer tail (p95 43.8 s vs. 4.3 s), though that figure is inflated by the machine
sleeping mid-run. On this evidence retrieval is the better design for dictionary-only translation of a
low-resource language, pending larger and multi-model tests.
