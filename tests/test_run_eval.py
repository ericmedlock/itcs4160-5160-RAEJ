"""Tests for evaluation/metrics.py and evaluation/run_eval.py (SCRUM-113). No DB, no LLM."""

import csv
import json

import pytest

from app.llm.base import LLMClient, LLMError, LLMReply
from app.models.schemas import TranslationResult
from evaluation import metrics, run_eval


# --- metrics -----------------------------------------------------------------

def test_normalize_strips_case_and_punctuation():
    assert metrics.normalize("Al kigch, mba GELUB akhu?!") == "al kigch mba gelub akhu"
    assert metrics.tokens(None) == []


def test_word_f1_uses_multisets():
    assert metrics.word_f1("Kid chakhipkhe ngahki.", "kid chakhipkhe ngahki") == 1.0
    # output "a a b" vs gold "a b": overlap 2, precision 2/3, recall 1
    assert metrics.word_f1("a a b", "a b") == pytest.approx(0.8)
    assert metrics.word_f1("", "a b") == 0.0
    assert metrics.word_f1(None, "a b") == 0.0


def test_exact_match():
    assert metrics.exact_match("kid chakhipkhe ngahki", "Kid chakhipkhe ngahki.")
    assert not metrics.exact_match("kid ngahki", "Kid chakhipkhe ngahki.")
    assert not metrics.exact_match("", "")


def test_ipa_and_unk():
    assert metrics.has_ipa("kid ʧakhipkhe")
    assert metrics.has_ipa("ᵐba")
    assert not metrics.has_ipa("kid chakhipkhe mba")
    assert metrics.unk_count("kid [UNK:umbrella] [unk:x] ngahki") == 2


def test_vocabulary_accepts_dictionary_words_with_affixes():
    vocab = metrics.Vocabulary({"lub", "kid", "nohisu", "tsewch tsunw"}, prefixes={"ge", "otna", "mba"},
                               suffixes={"ulch"})
    assert vocab.is_valid("lub")
    assert vocab.is_valid("Gelub")         # person prefix + stem
    assert vocab.is_valid("otnanohisu")    # plural
    assert vocab.is_valid("geotnalub")     # two prefixes
    assert vocab.is_valid("lubulch")       # suffix
    assert not vocab.is_valid("xyzzy")
    assert not vocab.is_valid("ge")        # a bare affix is not a word
    assert vocab.validity("kid gelub [UNK:umbrella] xyzzy.") == (2, 3)


def test_missing_person_prefix():
    words = [{"yo": "gelub", "rule": ["VERB.PRESENT.3SG"]},
             {"yo": "kigch", "rule": ["DET.POSS.1SG"]},
             {"yo": "tsewch tsunw", "rule": ["COMPOUND"]}]
    assert metrics.missing_person_prefix("al kigch lub", words, {"lub"}) == (1, 1)
    assert metrics.missing_person_prefix("al kigch gelub", words, {"lub"}) == (0, 1)
    # a word that isn't a dictionary verb stem doesn't count
    assert metrics.missing_person_prefix("al kigch ub", words, {"lub"}) == (0, 1)
    assert metrics.missing_person_prefix(None, words, {"lub"}) == (0, 1)


def test_consistency():
    identical, similarity = metrics.consistency([["a b", "A b.", "a b"], ["a b", "a c", "a b"]])
    assert identical == 0.5
    assert 0.5 < similarity < 1.0
    assert metrics.consistency([["only one run"]]) == (None, None)


GOLD_YO = "Kid chakhipkhe ngahki ngahki."


@pytest.mark.parametrize("output, expected", [
    ("ngahki kid ngahki chakhipkhe", True),     # swapped order
    ("Kid chakhipkhe ngahki ngahki.", False),   # identical: that is exact, not order-only
    ("ngahki kid chakhipkhe", False),           # a word missing
    ("ngahki kid ngahki chakhipkhe yald", False),  # an extra word
    ("ngahki kid chakhipkhe chakhipkhe", False),   # same words, different duplicate counts
    (None, False),
    ("", False),
])
def test_order_only_match(output, expected):
    """SCRUM-158: same normalized word multiset, not exact."""
    assert metrics.order_only_match(output, GOLD_YO) is expected


def test_order_only_summary_counts_calls_and_sentences_in_at_least_one_run():
    calls = [("gs-001", True), ("gs-001", True), ("gs-001", True),    # all 3 runs
             ("gs-002", False), ("gs-002", True), ("gs-002", False),  # 1 of 3 runs
             ("gs-003", False), ("gs-003", False), ("gs-003", None)]  # never (None: not scored)
    assert metrics.order_only_summary(calls) == {"order_only_count": 4, "order_only_rate": 4 / 9,
                                                 "order_only_sentences": 2}


# --- runner -----------------------------------------------------------------

GOLD = {"version": 1, "lang": "yopowi", "sentences": [
    {"id": "gs-001", "en": "I eat bread.", "yo": "Kid chakhipkhe ngahki.",
     "words": [{"yo": "chakhipkhe", "rule": ["VERB.PRESENT.1SG"]}]},
    {"id": "gs-002", "en": "You drink water.", "yo": "Lus tsegakhku yald.",
     "words": [{"yo": "tsegakhku", "rule": ["VERB.PRESENT.2SG"]}]},
]}

# What the fake LLM answers, per prompt version: v2 is right, v1 drops a prefix
# on the first sentence, and its first reply to the second sentence is not JSON.
REPLIES = {
    ("v1", "I eat bread."): ['{"translation": "Kid khipkhe ngahki."}'],
    ("v1", "You drink water."): ["not json", '{"translation": "lus tsegakhku yald"}'],
    ("v2", "I eat bread."): ['{"translation": "Kid chakhipkhe ngahki."}'],
    ("v2", "You drink water."): ['{"translation": "Lus tsegakhku yald."}'],
}


class FakeLLM(LLMClient):
    provider, model, temperature = "lmstudio", "fake-model", 0.0

    def generate(self, messages):
        raise AssertionError("FakeBackend.translate drives the replies")


class FakeBackend(run_eval.Backend):
    def __init__(self, fail_first=None):
        self.next_id = 100
        self.logged = []
        self.modes = []
        self.fail_first = fail_first

    def make_llm(self, provider, model):
        return FakeLLM()

    def translate(self, text, prompt_version, llm, mode="rag"):
        self.modes.append(mode)
        if self.fail_first:
            return TranslationResult(translated_text="", direction="en_to_target", is_fallback=True,
                                     fallback_code=self.fail_first, fallback_reason="down")
        replies = REPLIES[(prompt_version, text)]
        llm.replies.extend(replies)
        llm.reported_model = "fake-model"
        self.next_id += 1
        self.logged.append((prompt_version, text))
        output = json.loads(replies[-1])["translation"]
        return TranslationResult(translated_text=output, direction="en_to_target", latency_ms=1000)

    def template_hash(self, prompt_version):
        return f"hash-{prompt_version}"

    def grammar_format(self):
        return "text"

    def check_tables(self):
        pass

    def max_translation_id(self):
        return self.next_id

    def fact_stats(self, start_id, end_id, lang, sources):
        assert (start_id, end_id) == (100, self.next_id)
        assert sources == sorted(s["en"] for s in GOLD["sentences"])
        return [{"provider": "lmstudio", "model_name": "fake-model", "version": v, "template_hash": f"hash-{v}",
                 "n": 4, "latency_p50": 1000.0, "latency_p95": 1200.0, "tokens_in_mean": 600,
                 "tokens_out_mean": 100, "tokens_in_total": 2400, "tokens_out_total": 400, "oov_total": 1}
                for v in ("v1", "v2")]

    def vocabulary(self, lang):
        words = {"kid", "khipkhe", "ngahki", "lus", "gakhku", "yald"}
        return metrics.Vocabulary(words, prefixes={"cha", "tse"}), {"khipkhe", "gakhku"}

    def recall(self, lang, probes, k=5):
        return {"k": k, "n": len(probes), "recall_at_1": 0.5, "recall_at_k": 1.0, "rows": []}


class WordEncoder:
    """Stand-in for tiktoken: one token per whitespace-separated word."""

    def encode(self, text):
        return text.split()


@pytest.fixture(autouse=True)
def offline_token_estimate(monkeypatch):
    # RecordingLLM estimates prompt tokens with tiktoken's o200k_base, which downloads on first use.
    monkeypatch.setattr(run_eval, "_encoding", WordEncoder)


@pytest.fixture
def gold_file(tmp_path):
    path = tmp_path / "gold_set.json"
    path.write_text(json.dumps(GOLD), encoding="utf-8")
    probes = tmp_path / "probes.json"
    probes.write_text(json.dumps({"probes": [{"probe": "devour", "expected": "eat"}]}), encoding="utf-8")
    return path, probes


def run(gold_file, tmp_path, backend=None, **kw):
    gold, probes = gold_file
    args = dict(prompts=["v1", "v2"], runs=2, models=[("lmstudio", None)], gold_path=gold, probes_path=probes,
                out_dir=tmp_path / "results", tag="t", backend=backend or FakeBackend(), log=lambda *_: None)
    return run_eval.evaluate(**{**args, **kw})


def test_evaluate_scores_each_prompt_version(gold_file, tmp_path):
    results = run(gold_file, tmp_path)
    v1, v2 = (g["summary"] for g in results["groups"])

    assert v2["word_f1"] == 1.0 and v2["exact_match"] == 1.0
    assert v1["word_f1"] == pytest.approx((2 / 3 + 1.0) / 2)
    assert v1["exact_match"] == 0.5
    assert v1["missing_person_prefix"] == 0.5 and v1["missing_person_prefix_count"] == 2
    assert v1["json_first_try"] == 0.5 and v2["json_first_try"] == 1.0
    assert v1["consistency_identical"] == 1.0
    assert v1["word_validity"] == 1.0
    assert v1["latency_p50_ms"] == 1000.0 and v1["tokens_in_mean"] == 600 and v1["oov_count"] == 1
    assert v1["recall_at_1"] == 0.5 and v1["recall_at_5"] == 1.0
    assert v1["calls"] == 4 and v1["fallbacks"] == 0
    assert v1["translated"] == 4 and v1["fallback_codes"] == {}
    assert "SCRUM-112" in v1["round_trip"]


def test_run_metadata_records_temperature_format_and_prompt(gold_file, tmp_path):
    results = run(gold_file, tmp_path)
    assert results["grammar_format"] == "text"
    assert results["models"] == [{"provider": "lmstudio", "model": "fake-model", "temperature": 0.0}]
    assert [(g["prompt_version"], g["template_hash"]) for g in results["groups"]] == [("v1", "hash-v1"),
                                                                                     ("v2", "hash-v2")]
    assert results["fact_translation_ids"] == [101, 108]


def test_reports_written_with_word_f1_first(gold_file, tmp_path):
    run(gold_file, tmp_path)
    out = tmp_path / "results"
    assert {p.name for p in out.iterdir()} == {"t.md", "t.csv", "t.json", "t_word_f1.svg", "t_latency.svg",
                                              "t_sentences.csv"}

    md = (out / "t.md").read_text(encoding="utf-8")
    table = [line for line in md.splitlines() if line.startswith("| ")]
    assert table[0] == "| Metric | v1 | v2 |"
    assert table[1].startswith("| Word F1 (mean) | 0.833 | 1.000 |")
    assert table[2].startswith("| Exact match | 50.0% | 100.0% |")
    assert "temperature 0" in md and "Grammar format: `text`" in md
    assert "gs-001 (F1 0.67)" in md

    rows = list(csv.DictReader(open(out / "t.csv", encoding="utf-8")))
    assert [r["prompt_version"] for r in rows] == ["v1", "v2"]
    assert list(rows[0])[6] == "word_f1"
    assert rows[0]["temperature"] == "0" and rows[0]["grammar_format"] == "text"
    assert (out / "t_word_f1.svg").read_text(encoding="utf-8").startswith("<svg")


def test_reports_include_chrf_without_moving_existing_columns(gold_file, tmp_path):
    """SCRUM-157: chrF++ row in the report, columns after the existing ones in the CSV, a score per call."""
    run(gold_file, tmp_path)
    out = tmp_path / "results"

    md = (out / "t.md").read_text(encoding="utf-8")
    table = [line for line in md.splitlines() if line.startswith("| ")]
    assert table[3].startswith("| chrF++ mean (min–max across runs), preliminary: n=2, one constructed language, "
                               "one model | ")
    assert table[3].endswith("| 100.00 (identical across 2 runs, temperature 0) |")  # v2 is exact in both runs

    rows = list(csv.DictReader(open(out / "t.csv", encoding="utf-8")))
    columns = list(rows[0])
    i = columns.index("round_trip")
    assert columns[i:i + 4] == ["round_trip", "chrf_mean", "chrf_min", "chrf_max"]
    assert 0 < float(rows[0]["chrf_mean"]) < 100 and float(rows[1]["chrf_mean"]) == 100

    sentences = list(csv.DictReader(open(out / "t_sentences.csv", encoding="utf-8")))
    assert list(sentences[0]) == ["id", "run", "provider", "model", "prompt_version", "output", "gold", "word_f1",
                                  "exact", "order_only", "chrf", "mode"]  # mode: SCRUM-127
    assert [r["prompt_version"] for r in sentences] == ["v1"] * 4 + ["v2"] * 4
    assert {(r["provider"], r["model"]) for r in sentences} == {("lmstudio", "fake-model")}
    assert len(sentences) == 8  # 2 sentences x 2 runs x 2 prompt versions
    calls = json.loads((out / "t.json").read_text(encoding="utf-8"))["groups"][1]["calls"]
    assert all(c["chrf"] == 100 for c in calls)


def test_reports_include_order_only(gold_file, tmp_path):
    """SCRUM-158: a row after chrF++, three columns after the chrF ones, a column after `exact`."""
    run(gold_file, tmp_path)
    out = tmp_path / "results"

    table = [line for line in (out / "t.md").read_text(encoding="utf-8").splitlines() if line.startswith("| ")]
    assert table[4] == ("| Correct words, order differs (not a validity judgement), preliminary "
                        "| 0 / 4 (0 of 2 sentences) | 0 / 4 (0 of 2 sentences) |")

    columns = list(csv.DictReader(open(out / "t.csv", encoding="utf-8")).fieldnames)
    i = columns.index("chrf_mean")  # SCRUM-127 appends its mode columns after these six
    assert columns[i:i + 6] == ["chrf_mean", "chrf_min", "chrf_max", "order_only_count", "order_only_rate",
                                "order_only_sentences"]
    sentences = list(csv.DictReader(open(out / "t_sentences.csv", encoding="utf-8")))
    assert list(sentences[0]).index("order_only") == list(sentences[0]).index("exact") + 1
    assert {r["order_only"] for r in sentences} == {"False"}


def test_rerun_on_fresh_tables_works_first_time(gold_file, tmp_path):
    backend = FakeBackend()
    backend.next_id = 0  # empty fact_translation: max id 0
    backend.fact_stats = lambda start, end, lang, sources: []
    results = run(gold_file, tmp_path, backend=backend, prompts=["v1"], runs=1)
    s = results["groups"][0]["summary"]
    assert s["word_f1"] is not None and s["latency_p50_ms"] is None and s["fact_rows"] == 0
    assert s["consistency_identical"] is None  # one run: no consistency


def test_first_call_failure_stops_with_reason(gold_file, tmp_path):
    with pytest.raises(SystemExit, match="llm_unavailable"):
        run(gold_file, tmp_path, backend=FakeBackend(fail_first="llm_unavailable"))


def test_first_call_failure_never_prints_the_base_url(gold_file, tmp_path, monkeypatch, capsys):
    sentinel = "http://SENTINEL.invalid"
    monkeypatch.setenv("LLM_BASE_URL", sentinel)

    with pytest.raises(SystemExit) as stop:
        run(gold_file, tmp_path, backend=FakeBackend(fail_first="llm_unavailable"))

    captured = capsys.readouterr()
    assert "SENTINEL" not in captured.out + captured.err + str(stop.value)
    assert "lmstudio fake-model" in str(stop.value)


def test_missing_probe_file_skips_recall(gold_file, tmp_path):
    results = run(gold_file, tmp_path, probes_path=tmp_path / "none.json", prompts=["v1"], runs=1)
    assert "skipped" in results["recall"]
    assert results["groups"][0]["summary"]["recall_at_5"] is None


def test_recording_llm_keeps_every_reply():
    class Inner(LLMClient):
        provider, model, temperature = "ollama", "m", 0.6
        answers = [LLMReply(text="x", model="m-served")]

        def generate(self, messages):
            if not self.answers:
                raise LLMError("down")
            return self.answers.pop()

    llm = run_eval.RecordingLLM(Inner())
    assert llm.generate([]).text == "x"
    with pytest.raises(LLMError):
        llm.generate([])
    assert llm.replies == ["x", None]
    assert (llm.provider, llm.temperature, llm.reported_model) == ("ollama", 0.6, "m-served")


def test_parse_models():
    assert run_eval.parse_models("lmstudio, ollama=gpt-oss:20b") == [("lmstudio", None), ("ollama", "gpt-oss:20b")]


def test_cli_rejects_zero_runs():
    with pytest.raises(SystemExit):
        run_eval.main(["--runs", "0"])


# --- SCRUM-127: --modes full,rag and --prompt-cache ------------------------------
class ModesBackend(FakeBackend):
    """Full mode answers like v2 (right), RAG like the REPLIES table; fact rows per mode."""

    def translate(self, text, prompt_version, llm, mode="rag"):
        return super().translate(text, "v2" if mode == "full" else prompt_version, llm, mode=mode)

    def fact_stats(self, start_id, end_id, lang, sources):
        rows = []
        for enabled, latency, tokens in ((True, 1000.0, 600), (False, 6000.0, 29000)):
            for v in ("v1", "v2"):
                rows.append({"provider": "lmstudio", "model_name": "fake-model", "version": v,
                             "template_hash": f"hash-{v}", "retrieval_enabled": enabled, "n": 4,
                             "latency_p50": latency, "latency_p95": latency * 1.2, "tokens_in_mean": tokens,
                             "tokens_out_mean": 100, "tokens_in_total": tokens * 4, "tokens_out_total": 400,
                             "oov_total": 1 if enabled else 0})
        return rows


def test_modes_run_every_mode_and_prompt_version(gold_file, tmp_path):
    backend = ModesBackend()
    results = run(gold_file, tmp_path, backend=backend, prompts=["v1"], modes=["rag", "full"])

    assert [(g["mode"], g["prompt_version"]) for g in results["groups"]] == [("rag", "v1"), ("full", "v1")]
    assert backend.modes == ["rag"] * 4 + ["full"] * 4
    rag, full = (g["summary"] for g in results["groups"])
    # The SQL rows are matched by retrieval_enabled: RAG gets the RAG row, full the full row.
    assert rag["tokens_in_mean"] == 600 and full["tokens_in_mean"] == 29000
    assert rag["latency_p50_ms"] == 1000.0 and full["latency_p50_ms"] == 6000.0
    assert full["word_f1"] == 1.0 and rag["word_f1"] < 1.0
    assert results["modes"] == ["rag", "full"] and results["prompt_cache"] == "unknown"


def test_default_mode_is_rag_only(gold_file, tmp_path):
    backend = FakeBackend()
    results = run(gold_file, tmp_path, backend=backend, prompts=["v1"], runs=1)

    assert {g["mode"] for g in results["groups"]} == {"rag"} and set(backend.modes) == {"rag"}
    md = (tmp_path / "results" / "t.md").read_text(encoding="utf-8")
    assert md.startswith("# RAG translator evaluation") and "Full context vs. RAG" not in md


def test_mode_report_has_a_side_by_side_table_with_ratios(gold_file, tmp_path):
    run(gold_file, tmp_path, backend=ModesBackend(), prompts=["v1"], modes=["rag", "full"], prompt_cache="on")
    out = tmp_path / "results"
    md = (out / "t.md").read_text(encoding="utf-8")

    assert md.startswith("# Full-context vs. RAG evaluation · t")
    assert "- Modes: `rag`, `full` · prompt caching: on (as configured on the server; recorded, not measured)" in md
    assert "| Metric | rag · v1 | full · v1 |" in md
    assert "## Full context vs. RAG: lmstudio `fake-model`, prompt v1" in md
    assert "| Latency median (ms) | 1,000 | 6,000 | 6.0× |" in md
    assert "| Tokens in (mean) | 600 | 29,000 | 48.3× |" in md
    assert "| Word F1 (mean) | 0.833 | 1.000 |  |" in md
    assert "chrF++ (mean across runs)" in md


def test_mode_columns_in_both_csvs(gold_file, tmp_path):
    run(gold_file, tmp_path, backend=ModesBackend(), prompts=["v1"], modes=["rag", "full"], prompt_cache="off")
    out = tmp_path / "results"

    rows = list(csv.DictReader(open(out / "t.csv", encoding="utf-8")))
    assert list(rows[0])[6] == "word_f1"  # existing columns stay put
    assert list(rows[0])[-5:] == ["mode", "prompt_cache", "prompt_tokens_estimate_mean", "tokens_in_reported_mean",
                                  "possibly_truncated"]
    assert [(r["mode"], r["prompt_cache"]) for r in rows] == [("rag", "off"), ("full", "off")]
    sentences = list(csv.DictReader(open(out / "t_sentences.csv", encoding="utf-8")))
    assert [r["mode"] for r in sentences] == ["rag"] * 4 + ["full"] * 4


def test_recall_is_n_a_for_full_mode(gold_file, tmp_path):
    # Full mode does no retrieval, so only the RAG group gets the synonym-probe recall.
    results = run(gold_file, tmp_path, backend=ModesBackend(), prompts=["v1"], modes=["full", "rag"])
    by_mode = {g["mode"]: g["summary"] for g in results["groups"]}
    out = tmp_path / "results"

    assert (by_mode["rag"]["recall_at_1"], by_mode["rag"]["recall_at_5"]) == (0.5, 1.0)
    assert (by_mode["full"]["recall_at_1"], by_mode["full"]["recall_at_5"]) == (None, None)
    saved = {g["mode"]: g["summary"] for g in json.loads((out / "t.json").read_text(encoding="utf-8"))["groups"]}
    assert (saved["rag"]["recall_at_5"], saved["full"]["recall_at_5"]) == (1.0, None)
    rows = {r["mode"]: r for r in csv.DictReader(open(out / "t.csv", encoding="utf-8"))}
    assert (rows["rag"]["recall_at_1"], rows["rag"]["recall_at_5"]) == ("0.5", "1.0")
    assert (rows["full"]["recall_at_1"], rows["full"]["recall_at_5"]) == ("", "")
    md = (out / "t.md").read_text(encoding="utf-8")
    assert "| Metric | full · v1 | rag · v1 |" in md
    assert "| Recall@1 (synonym probes) | n/a | 50.0% |" in md
    assert "| Recall@5 (synonym probes) | n/a | 100.0% |" in md


def test_report_header_names_scrum127_for_full_mode(gold_file, tmp_path):
    run(gold_file, tmp_path, backend=ModesBackend(), prompts=["v1"], modes=["rag", "full"])
    assert "- Story: SCRUM-113, SCRUM-127 · started" in (tmp_path / "results" / "t.md").read_text(encoding="utf-8")
    run(gold_file, tmp_path, prompts=["v1"], runs=1)
    assert "- Story: SCRUM-113 · started" in (tmp_path / "results" / "t.md").read_text(encoding="utf-8")


class TokenBackend(FakeBackend):
    """Calls the LLM for real, so RecordingLLM sees the prompt and the server's token count."""

    def __init__(self, tokens_in):
        super().__init__()
        self.tokens_in = tokens_in

    def make_llm(self, provider, model):
        backend = self

        class Server(LLMClient):
            provider, model, temperature = "lmstudio", "fake-model", 0.0

            def generate(self, messages):
                return LLMReply(text='{"translation": "Kid chakhipkhe ngahki."}', model="fake-model",
                                tokens_in=backend.tokens_in, tokens_out=5)

        return Server()

    def translate(self, text, prompt_version, llm, mode="rag"):
        from langchain_core.messages import HumanMessage

        self.next_id += 1
        prompt = "word " * (1000 if mode == "full" else 100)
        reply = llm.generate([HumanMessage(content=prompt)])
        return TranslationResult(translated_text=json.loads(reply.text)["translation"], direction="en_to_target",
                                 latency_ms=10, mode=mode)


def test_truncated_prompts_are_flagged(gold_file, tmp_path):
    logs = []
    # The server says it read 300 tokens: fine for the 100-word RAG prompt, far short of the full one.
    results = run(gold_file, tmp_path, backend=TokenBackend(tokens_in=300), prompts=["v1"], runs=1,
                  modes=["rag", "full"], log=logs.append)
    rag, full = (g["summary"] for g in results["groups"])

    assert rag["possibly_truncated"] == 0 and full["possibly_truncated"] == 2
    assert full["prompt_tokens_estimate_mean"] > rag["prompt_tokens_estimate_mean"]
    assert full["tokens_in_reported_mean"] == 300
    assert any("context length is too small" in line for line in logs)
    md = (tmp_path / "results" / "t.md").read_text(encoding="utf-8")
    assert "**Warning:** full v1: 2 of 2 prompts were cut off" in md and "these results are not valid" in md


def test_no_warning_when_the_server_reads_the_whole_prompt(gold_file, tmp_path):
    results = run(gold_file, tmp_path, backend=TokenBackend(tokens_in=5000), prompts=["v1"], runs=1,
                  modes=["rag", "full"])

    assert all(g["summary"]["possibly_truncated"] == 0 for g in results["groups"])
    assert "**Warning:**" not in (tmp_path / "results" / "t.md").read_text(encoding="utf-8")


def test_recording_llm_records_the_prompt_estimate_and_the_first_reply_tokens():
    from langchain_core.messages import HumanMessage

    class Inner(LLMClient):
        provider, model, temperature = "ollama", "m", 0.0
        counts = [40, 99]

        def generate(self, messages):
            return LLMReply(text="x", model="m", tokens_in=self.counts.pop(0))

    llm = run_eval.RecordingLLM(Inner())
    llm.generate([HumanMessage(content="one two three")])
    llm.generate([HumanMessage(content="a much longer retry prompt " * 10)])
    assert llm.prompt_tokens_estimate > 0 and llm.tokens_in_reported == 40  # first attempt only


@pytest.mark.parametrize("argv", [["--modes", "hybrid"], ["--modes", ""], ["--prompt-cache", "maybe"]])
def test_cli_rejects_bad_modes_and_prompt_cache(argv):
    with pytest.raises(SystemExit):
        run_eval.main(argv)


def test_results_saved_before_scrum127_still_write_reports(gold_file, tmp_path):
    """rescore_chrf re-writes old results files: no modes, no prompt_cache, no mode per group."""
    results = run(gold_file, tmp_path, prompts=["v1"], runs=1)
    for key in ("modes", "prompt_cache"):
        del results[key]
    for g in results["groups"]:
        del g["mode"]

    run_eval.write_reports(results, tmp_path / "old")
    md = (tmp_path / "old" / "t.md").read_text(encoding="utf-8")
    assert md.startswith("# RAG translator evaluation") and "prompt caching: unknown" in md
    rows = list(csv.DictReader(open(tmp_path / "old" / "t.csv", encoding="utf-8")))
    assert rows[0]["mode"] == "rag"
