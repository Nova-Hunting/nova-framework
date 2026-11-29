"""A semantic pattern must be evaluated when an LLM check can still make it matter.

Semantics run before LLM checks. Deciding whether semantics can change the outcome
while assuming every LLM check is false skipped them for any condition that needs
both, such as ``semantics.$a and llm.$b``. Nothing was evaluated and the rule could
never match.
"""

import pytest

from nova.core.matcher import NovaMatcher
from nova.core.parser import NovaParser
from nova.evaluators.condition import can_semantics_change_outcome
from nova.sdk import Nova


class FakeSemantics:
    last_error = None

    def __init__(self, matched):
        self.matched, self.calls = matched, 0

    def evaluate(self, pattern, text):
        self.calls += 1
        return self.matched, 0.9 if self.matched else 0.1


class FakeLLM:
    def __init__(self, matched=True):
        self.matched, self.calls = matched, 0

    def evaluate_prompt(self, prompt_template, text):
        self.calls += 1
        return self.matched, 0.95, {"reason": "test"}


def rule(condition, keywords=True):
    keyword_section = 'keywords:\n $k = "trigger"\n $k2 = "second"\n' if keywords else ""
    return NovaParser().parse(
        f'rule Layered {{\n{keyword_section}semantics:\n $s = "meaning" (0.5)\n'
        f'llm:\n $j = "Is it bad?" (0.5)\ncondition:\n {condition}\n}}'
    )


@pytest.mark.parametrize("condition,keyword_matches,expected", [
    # Needs both: the LLM answer is unknown, so semantics still matter.
    ("semantics.$s and llm.$j", {}, True),
    ("(any of semantics.*) and llm.$j", {}, True),
    ("keywords.$k and semantics.$s and llm.$j", {"$k": True}, True),
    ("(keywords.$k or semantics.$s) and llm.$j", {"$k": False}, True),
    ("(2 of keywords.* or any of semantics.*) and llm.$j", {"$k": False, "$k2": False}, True),
    ("keywords.$k and not (semantics.$s and llm.$j)", {"$k": True}, True),
    ("semantics.$s and not llm.$j", {}, True),
    # Already decided by keywords: skipping semantics is still correct.
    ("(keywords.$k or semantics.$s) and llm.$j", {"$k": True}, False),
    ("keywords.$k and semantics.$s and llm.$j", {"$k": False}, False),
    ("keywords.$k or (semantics.$s and llm.$j)", {"$k": True}, False),
    ("(2 of keywords.* or any of semantics.*) and llm.$j", {"$k": True, "$k2": True}, False),
    # No semantic reference at all.
    ("llm.$j", {}, False),
])
def test_semantics_matter_when_an_llm_check_is_still_unknown(condition, keyword_matches, expected):
    assert can_semantics_change_outcome(condition, keyword_matches) is expected


@pytest.mark.parametrize("condition,text", [
    ("semantics.$s and llm.$j", "no keyword here"),
    ("(any of semantics.*) and llm.$j", "no keyword here"),
    ("(keywords.$k or semantics.$s) and llm.$j", "no keyword here"),
    ("keywords.$k and semantics.$s and llm.$j", "a trigger word"),
])
def test_rule_needing_semantics_and_llm_matches(condition, text):
    semantics, llm = FakeSemantics(True), FakeLLM(True)
    matcher = NovaMatcher(rule(condition), llm_evaluator=llm)
    matcher.semantic_evaluator = semantics

    result = matcher.check_prompt(text)

    assert result["matched"] is True
    assert result["matching_semantics"] == {"$s": True}
    assert result["matching_llm"] == {"$j": True}
    assert (semantics.calls, llm.calls) == (1, 1)


def test_llm_is_not_called_when_the_semantic_pattern_does_not_match():
    semantics, llm = FakeSemantics(False), FakeLLM(True)
    matcher = NovaMatcher(rule("semantics.$s and llm.$j"), llm_evaluator=llm)
    matcher.semantic_evaluator = semantics

    assert matcher.check_prompt("some text")["matched"] is False
    assert (semantics.calls, llm.calls) == (1, 0)


def test_semantics_are_still_skipped_when_a_keyword_already_decides():
    semantics, llm = FakeSemantics(True), FakeLLM(True)
    matcher = NovaMatcher(rule("(keywords.$k or semantics.$s) and llm.$j"), llm_evaluator=llm)
    matcher.semantic_evaluator = semantics

    assert matcher.check_prompt("a trigger word")["matched"] is True
    assert (semantics.calls, llm.calls) == (0, 1)


def test_missing_semantic_evaluator_is_reported_not_silent():
    matcher = NovaMatcher(rule("semantics.$s and llm.$j"), llm_evaluator=FakeLLM(True))
    matcher.semantic_evaluator = None

    result = matcher.check_prompt("some text")

    assert result["matched"] is False
    assert any("requires semantic evaluation" in warning for warning in result["debug"]["evaluation_warnings"])


def test_sdk_scan_matches_a_semantics_and_llm_rule():
    nova = Nova(rules=[rule("semantics.$s and llm.$j", keywords=False)])
    matcher = nova._matchers["Layered"]
    matcher.semantic_evaluator, matcher.llm_evaluator = FakeSemantics(True), FakeLLM(True)

    result = nova.scan("no keyword here")

    assert [match.rule_name for match in result.matches] == ["Layered"]
    assert result.matches[0].matching_llm == {"$j": True}
