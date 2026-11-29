"""
NOVA: The Prompt Pattern Matching
Author: Thomas Roccia 
twitter: @fr0gger_
License: MIT License
Version: see nova._version
Description: Rule definitions and pattern classes for pattern matching
"""

from dataclasses import dataclass, field
from typing import Dict
from nova.core.decision import DecisionPattern


@dataclass
class KeywordPattern:
    """
    Pattern for keyword-based matching with support for regex and case sensitivity.
    
    Attributes:
        pattern: The string or regex pattern to match
        is_regex: Whether the pattern should be treated as a regular expression
        case_sensitive: Whether the match should be case-sensitive
    """
    pattern: str
    is_regex: bool = False
    case_sensitive: bool = False  # Default to case-insensitive


@dataclass
class SemanticPattern:
    """
    Pattern for semantic similarity matching.
    
    Attributes:
        pattern: The reference text for semantic comparison
        threshold: The minimum similarity score to consider a match (0.0 to 1.0)
    """
    pattern: str
    threshold: float = 0.1  # Default threshold


# Confidence an LLM "yes" needs when a quoted llm pattern gives no threshold.
DEFAULT_LLM_THRESHOLD = 0.6


@dataclass
class LLMPattern:
    """
    Pattern for LLM-based evaluation.

    Attributes:
        pattern: The prompt template for LLM evaluation
        threshold: The minimum confidence (0.0 to 1.0) the LLM must report with a
            positive verdict for the pattern to match. It is not sent to the model.
    """
    pattern: str
    threshold: float = DEFAULT_LLM_THRESHOLD

    def is_match(self, matched: bool, confidence: float) -> bool:
        """Whether an LLM verdict satisfies this pattern: a yes at or above the threshold."""
        return bool(matched) and confidence >= self.threshold

    def lacks_confidence(self, matched: bool, details) -> bool:
        """True for a yes that cannot be weighed: the evaluator flagged that the model
        reported no usable confidence, and this pattern has a threshold to meet."""
        return (bool(matched) and self.threshold > 0
                and isinstance(details, dict) and bool(details.get("confidence_missing")))


@dataclass
class NovaRule:
    """
    Complete rule definition containing patterns and condition logic.
    
    Attributes:
        name: The name of the rule
        meta: Metadata key-value pairs
        keywords: Dictionary of keyword patterns
        semantics: Dictionary of semantic patterns
        llms: Dictionary of LLM patterns
        condition: Logical condition for combining pattern matches
    """
    name: str
    meta: Dict[str, str] = field(default_factory=dict)
    keywords: Dict[str, KeywordPattern] = field(default_factory=dict)
    semantics: Dict[str, SemanticPattern] = field(default_factory=dict)
    llms: Dict[str, LLMPattern] = field(default_factory=dict)
    condition: str = ""
    # Decision model questions under llm: use a separate evaluator internally.
    decision: Dict[str, DecisionPattern] = field(default_factory=dict)
