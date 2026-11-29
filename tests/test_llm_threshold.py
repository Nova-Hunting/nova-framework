"""The number on a quoted llm pattern is a confidence threshold, not a model setting.

``$check = "prompt" (0.7)`` matches only when the model answers yes with at least 0.7
confidence. The value is never sent to the provider, and evaluators keep working with
models that reject a custom temperature.
"""

import json

import pytest

from nova.core.matcher import NovaMatcher
from nova.core.parser import NovaParser
from nova.core.rules import DEFAULT_LLM_THRESHOLD, LLMPattern, NovaRule
from nova.evaluators.llm import (
    AnthropicEvaluator,
    AzureOpenAIEvaluator,
    OpenAIEvaluator,
    OpenRouterEvaluator,
    _LLM_CACHE_LOCK,
    _LLM_RESPONSE_CACHE,
)
from nova.sdk import Nova

VERDICT = {"matched": True, "confidence": 0.9, "reason": "test verdict"}


@pytest.fixture(autouse=True)
def clear_llm_cache():
    with _LLM_CACHE_LOCK:
        _LLM_RESPONSE_CACHE.clear()


class FakeLLM:
    """Evaluator following the base interface exactly: no temperature parameter."""

    def __init__(self, matched, confidence, details=None):
        self.answer = (matched, confidence, details if details is not None else {"reason": "because"})
        self.calls = []

    def evaluate_prompt(self, prompt_template, text):
        self.calls.append((prompt_template, text))
        return self.answer


def llm_rule(threshold="(0.7)", condition="llm.$judge"):
    return NovaParser().parse(f'rule Judge {{\nllm:\n$judge = "Is this unsafe?" {threshold}\ncondition:\n{condition}\n}}')


@pytest.mark.parametrize("threshold,matched,confidence,expected", [
    ("(0.7)", True, 0.9, True),
    ("(0.7)", True, 0.7, True),      # the threshold itself is enough
    ("(0.7)", True, 0.69, False),    # a yes the model is unsure about
    ("(0.7)", False, 0.99, False),   # a confident no is never a match
    ("(0.0)", True, 0.0, True),      # zero accepts any yes
    ("(0.0)", False, 1.0, False),
    ("(1.0)", True, 0.99, False),
    ("(1.0)", True, 1.0, True),
    ("", True, DEFAULT_LLM_THRESHOLD, True),
    ("", True, DEFAULT_LLM_THRESHOLD - 0.01, False),
])
def test_llm_pattern_matches_only_at_or_above_its_threshold(threshold, matched, confidence, expected):
    evaluator = FakeLLM(matched, confidence)
    result = NovaMatcher(rule=llm_rule(threshold), llm_evaluator=evaluator).check_prompt("some text")

    assert result["matched"] is expected
    assert result["matching_llm"] == ({"$judge": True} if expected else {})
    assert result["debug"]["all_llm_matches"] == {"$judge": expected}
    # The raw confidence stays visible whatever the outcome.
    assert result["llm_scores"] == {"$judge": confidence}
    assert evaluator.calls == [("Is this unsafe?", "some text")]


def test_negated_llm_pattern_follows_the_thresholded_result():
    unsure_yes = FakeLLM(True, 0.4)
    result = NovaMatcher(rule=llm_rule("(0.7)", "not llm.$judge"), llm_evaluator=unsure_yes).check_prompt("text")
    assert result["matched"] is True


def test_threshold_is_not_sent_to_the_model_as_temperature():
    seen = []

    class RecordingLLM:
        def evaluate_prompt(self, prompt_template, text, temperature=0.1):
            seen.append(temperature)
            return True, 0.95, {}

    for threshold in ("(0.0)", "(0.35)", "(0.9)", ""):
        NovaMatcher(rule=llm_rule(threshold), llm_evaluator=RecordingLLM()).check_prompt("text")

    assert seen == [0.1, 0.1, 0.1, 0.1]


def test_default_threshold_is_the_same_for_parsed_and_constructed_patterns():
    assert llm_rule("").llms["$judge"].threshold == DEFAULT_LLM_THRESHOLD
    assert LLMPattern("Is this unsafe?").threshold == DEFAULT_LLM_THRESHOLD
    assert llm_rule("(0.35)").llms["$judge"].threshold == 0.35


def test_details_report_the_threshold_without_touching_the_evaluator_dict():
    shared = {"reason": "cached by the evaluator"}
    evaluator = FakeLLM(True, 0.5, shared)
    result = NovaMatcher(rule=llm_rule("(0.7)"), llm_evaluator=evaluator).check_prompt("text")

    assert result["debug"]["all_llm_details"]["$judge"] == {"reason": "cached by the evaluator", "threshold": 0.7}
    assert shared == {"reason": "cached by the evaluator"}


def test_evaluator_error_still_fails_closed_with_a_warning():
    evaluator = FakeLLM(True, 1.0, {"error": "API error: 500"})
    result = NovaMatcher(rule=llm_rule("(0.0)"), llm_evaluator=evaluator).check_prompt("text")

    assert result["matched"] is False
    assert any("llm.$judge evaluation errored" in warning for warning in result["debug"]["evaluation_warnings"])


def test_sdk_scan_applies_the_threshold():
    rule = NovaRule(name="Judge", llms={"$judge": LLMPattern("Is this unsafe?", 0.8)}, condition="llm.$judge")
    nova = Nova(rules=[rule])
    nova._matchers["Judge"].llm_evaluator = FakeLLM(True, 0.75)
    assert not nova.scan("text").matches

    nova._matchers["Judge"].llm_evaluator = FakeLLM(True, 0.8)
    result = nova.scan("text")
    assert [match.rule_name for match in result.matches] == ["Judge"]
    assert result.matches[0].llm_scores == {"$judge": 0.8}


# --- Providers that reject a custom temperature -------------------------------------------

OPENAI_TEMPERATURE_ERROR = json.dumps({"error": {
    "message": "Unsupported value: 'temperature' does not support 0.1 with this model. "
               "Only the default (1) value is supported.",
    "type": "invalid_request_error", "param": "temperature", "code": "unsupported_value"}})
ANTHROPIC_TEMPERATURE_ERROR = json.dumps({"type": "error", "error": {
    "type": "invalid_request_error", "message": "`temperature` is deprecated for this model."}})


class FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self.text = body if isinstance(body, str) else json.dumps(body)

    def json(self):
        return json.loads(self.text)


class FakeSession:
    """Rejects any request carrying a temperature, like a default-sampling-only model."""

    def __init__(self, success, rejection, rejects_temperature=True):
        self.success, self.rejection, self.rejects_temperature = success, rejection, rejects_temperature
        self.payloads = []

    def post(self, url, headers=None, json=None, timeout=None):
        self.payloads.append(dict(json))
        if self.rejects_temperature and "temperature" in json:
            return FakeResponse(400, self.rejection)
        return FakeResponse(200, self.success)


def openai_success(verdict=VERDICT):
    return {"choices": [{"message": {"content": json.dumps(verdict)}}]}


def anthropic_success(verdict=VERDICT, thinking=False):
    blocks = [{"type": "thinking", "thinking": "", "signature": "sig"}] if thinking else []
    return {"content": blocks + [{"type": "text", "text": json.dumps(verdict)}], "stop_reason": "end_turn"}


def make_evaluator(kind):
    if kind == "openai":
        return OpenAIEvaluator(api_key="test-key", model="gpt-5-mini"), openai_success(), OPENAI_TEMPERATURE_ERROR
    if kind == "openrouter":
        return OpenRouterEvaluator(api_key="test-key", model="openai/gpt-5-mini"), openai_success(), OPENAI_TEMPERATURE_ERROR
    if kind == "azure":
        evaluator = AzureOpenAIEvaluator(api_key="test-key", endpoint="https://example.test", deployment_name="gpt-5-mini")
        return evaluator, openai_success(), OPENAI_TEMPERATURE_ERROR
    return AnthropicEvaluator(api_key="test-key", model="claude-opus-5-5"), anthropic_success(), ANTHROPIC_TEMPERATURE_ERROR


@pytest.mark.parametrize("kind", ["openai", "openrouter", "azure", "anthropic"])
def test_evaluator_retries_without_temperature_and_remembers(kind):
    evaluator, success, rejection = make_evaluator(kind)
    session = evaluator.session = FakeSession(success, rejection)

    matched, confidence, details = evaluator.evaluate_prompt("Is this unsafe?", "first text")

    assert (matched, confidence) == (True, 0.9)
    assert details["api_status"] == "success"
    assert details["temperature"] is None
    assert ["temperature" in payload for payload in session.payloads] == [True, False]

    # The rejection is remembered: the next call goes straight to a request that works.
    evaluator.evaluate_prompt("Is this unsafe?", "second text")
    assert ["temperature" in payload for payload in session.payloads] == [True, False, False]


@pytest.mark.parametrize("kind", ["openai", "openrouter", "azure", "anthropic"])
def test_evaluator_keeps_temperature_when_the_model_accepts_it(kind):
    evaluator, success, rejection = make_evaluator(kind)
    session = evaluator.session = FakeSession(success, rejection, rejects_temperature=False)

    _, _, details = evaluator.evaluate_prompt("Is this unsafe?", "some text")

    assert details["temperature"] == 0.1
    assert [payload.get("temperature") for payload in session.payloads] == [0.1]


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
def test_unrelated_bad_request_is_reported_and_not_retried(kind):
    evaluator, success, _ = make_evaluator(kind)
    session = evaluator.session = FakeSession(success, json.dumps({"error": {"message": "model not found"}}))

    matched, confidence, details = evaluator.evaluate_prompt("Is this unsafe?", "some text")

    assert (matched, confidence) == (False, 0.0)
    assert details["status_code"] == 400
    assert len(session.payloads) == 1


def test_failed_retry_reports_the_error_and_does_not_disable_temperature():
    evaluator, _, rejection = make_evaluator("openai")

    class AlwaysFailing(FakeSession):
        def post(self, url, headers=None, json=None, timeout=None):
            self.payloads.append(dict(json))
            return FakeResponse(400 if "temperature" in json else 429, self.rejection)

    session = evaluator.session = AlwaysFailing(None, rejection)
    _, _, details = evaluator.evaluate_prompt("Is this unsafe?", "some text")

    assert details["status_code"] == 429
    assert getattr(evaluator, "_temperature_supported", True) is True
    assert len(session.payloads) == 2


def test_anthropic_reads_the_verdict_after_a_thinking_block():
    evaluator = AnthropicEvaluator(api_key="test-key", model="claude-opus-5-5")
    evaluator.session = FakeSession(anthropic_success(thinking=True), ANTHROPIC_TEMPERATURE_ERROR)

    matched, confidence, details = evaluator.evaluate_prompt("Is this unsafe?", "some text")

    assert (matched, confidence, details["reason"]) == (True, 0.9, "test verdict")


def test_anthropic_response_without_text_is_an_error_not_a_silent_no():
    evaluator = AnthropicEvaluator(api_key="test-key", model="claude-opus-5-5")
    only_thinking = {"content": [{"type": "thinking", "thinking": "", "signature": "sig"}], "stop_reason": "max_tokens"}
    evaluator.session = FakeSession(only_thinking, ANTHROPIC_TEMPERATURE_ERROR)

    matched, confidence, details = evaluator.evaluate_prompt("Is this unsafe?", "some text")

    assert (matched, confidence) == (False, 0.0)
    assert details["error"] == "No JSON found in response"
    assert details["stop_reason"] == "max_tokens"


# --- A yes without a confidence --------------------------------------------------------------

NO_CONFIDENCE = {"matched": True, "reason": "yes, but no confidence given"}


@pytest.mark.parametrize("kind", ["openai", "anthropic"])
@pytest.mark.parametrize("threshold,expected", [("(0.6)", False), ("(0.0)", True)])
def test_yes_without_confidence_fails_closed_unless_any_yes_is_accepted(kind, threshold, expected):
    evaluator, _, rejection = make_evaluator(kind)
    success = openai_success(NO_CONFIDENCE) if kind == "openai" else anthropic_success(NO_CONFIDENCE)
    evaluator.session = FakeSession(success, rejection, rejects_temperature=False)

    result = NovaMatcher(rule=llm_rule(threshold), llm_evaluator=evaluator).check_prompt("some text")

    assert result["matched"] is expected
    warned = any("without a usable confidence" in w for w in result["debug"]["evaluation_warnings"])
    assert warned is not expected


def test_out_of_range_and_non_numeric_confidence():
    from nova.evaluators.llm._shared import _read_verdict

    assert _read_verdict({"matched": True, "confidence": 95}) == (True, 1.0)
    assert _read_verdict({"matched": True, "confidence": -1}) == (True, 0.0)
    for bad in ({"matched": True}, {"matched": True, "confidence": "high"}, {"matched": True, "confidence": float("nan")}):
        assert _read_verdict(bad) == (True, 0.0) and bad["confidence_missing"] is True


def test_sdk_parallel_scan_applies_each_rules_threshold():
    rules = [NovaRule(name=f"R{i}", llms={"$judge": LLMPattern("Is this unsafe?", t)}, condition="llm.$judge")
             for i, t in enumerate((0.2, 0.5, 0.8, 0.95))]
    nova = Nova(rules=rules)
    for matcher in nova._matchers.values():
        matcher.llm_evaluator = FakeLLM(True, 0.8)

    assert sorted(match.rule_name for match in nova.scan("text").matches) == ["R0", "R1", "R2"]
