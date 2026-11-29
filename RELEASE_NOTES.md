# Nova Hunting v0.4.1 Release Notes

NOVA 0.4.1 fixes rules that combine a semantic pattern and an LLM check. It follows 0.4.0, which added typed decision-model questions to the `llm:` section, made the number on an LLM pattern a real confidence threshold, and restored LLM rules on provider models that reject a custom temperature. 0.4.0 contains breaking changes; read "Upgrading from 0.3.1" before deploying.

## Fixed in 0.4.1
- **Semantics joined to an LLM check with `and`.** A condition such as `semantics.$a and llm.$b`, or `(keywords.* or semantics.*) and llm.$c` when no keyword matched, evaluated neither pattern, so the rule could not match that way and gave no warning. Both are now evaluated. The bug was present in every earlier release.
- **What to expect.** Rules of this shape can now match, and they call the embedding model and the LLM where they previously did nothing. Review them on sample prompts after upgrading.
- Repeated scans are slightly faster, because the short-circuit analysis is cached.

## Highlights of 0.4
- **Typed questions in `llm:`.** `noul` (yes/no), `choice` (categories) and `score` (ordered levels) questions are answered by a decision model through OpenRouter Decisions or Ollama, and referenced in conditions as `llm.$name` next to the existing quoted checks. They are off by default; enable them with `--decision`, `decision_config={"enabled": True}` or `NOVA_DECISION_ENABLED=true`. See `docs/decision.md` and `examples/decision/`.
- **Incomplete scans are reported, not hidden.** `ScanResult.evaluation_complete` and `ScanResult.incomplete_rules` show when a required typed check did not run. A typed check that ran and failed raises `NovaEvaluationError` carrying the partial result.
- **LLM thresholds are enforced.** `$check = "prompt" (0.7)` now matches only when the model answers yes with at least 0.7 confidence. Earlier releases sent the number to the model as its temperature and never checked the confidence.
- **LLM rules work on current models.** OpenAI, Azure OpenAI, OpenRouter and Anthropic evaluators retry without `temperature` when a model rejects it, so these rules no longer fail closed. The Anthropic evaluator also reads answers that follow a thinking block.
- **Working provider defaults.** Anthropic defaults to `claude-opus-5-5` and Groq to `openai/gpt-oss-120b`; the previous defaults no longer exist.

## Upgrading from 0.3.1
- **LLM pattern numbers.** A rule can stop matching where the model answers yes below its number. Lower the number to keep the previous behaviour; `(0.0)` accepts any yes. A pattern without a number uses `0.6`. A yes that comes without a usable confidence fails closed with a warning unless the threshold is `0.0`.
- **Removed sections.** `decision:`, `sys1:`, `jev:` and `detection:` are rejected. Move their declarations under `llm:` and reference them as `llm.$name`. The Laya provider was removed; serve compatible models through Ollama.
- **`@nova.protect()`.** Arguments are bound by signature. A missing, `None` or non-string scan argument raises `NovaEvaluationError` before the function runs, and a `param_name` the function does not accept raises `NovaConfigError` at decoration time.
- **Stricter rule files.** An unclosed string or stray text outside a rule is now a parse error. Well-formed rule files parse as before.
- **SDK callers.** Check `result.evaluation_complete` before treating a scan as allowed or clean when your rules contain typed questions. `allowed` and `clean` are False for an incomplete scan.
- **Anthropic cost.** The new Anthropic default is a larger model than the retired one. For high-volume scanning, set a smaller model with `--model`, `llm_model=` or `ANTHROPIC_LLM_MODEL`.

## Dependencies
- Optional semantic extra: `sentence-transformers~=6.0.1`, `transformers~=5.17.0`. This excludes `sentence-transformers` versions affected by PYSEC-2026-4164 (CVE-2026-68770).
- Runtime dependencies are unchanged: `requests~=2.34.2`, `colorama~=0.4.6`.
- Development tooling and CI actions were updated; see `CHANGELOG.md`.

## Compatibility
- Existing keyword, semantic and quoted LLM rule syntax is unchanged. Detection semantics change only for LLM pattern thresholds, as described above.
- Supported LLM providers: OpenAI, Anthropic, Azure OpenAI, Ollama, Groq and OpenRouter. Decision providers: OpenRouter Decisions and Ollama.
- The public package version is `0.4.1`; `nova.__version__` and package metadata share a single source of truth in `nova/_version.py`.
- Supported Python versions are 3.10 and newer.

## Known limitations
- Typed questions through OpenRouter use its alpha Decisions route, which may change.
- For quoted LLM checks, `evaluation_complete` stays True when the check could not run (no API key or a provider error). The rule fails closed and the scan carries a warning. Typed checks are reported in `incomplete_rules`.
- LLM and semantic verdicts are provider-dependent. Validate thresholds and model choices against representative prompts before enforcement.
- Release verification exercised OpenAI, OpenRouter and Groq against live services. Anthropic, Azure OpenAI and Ollama were covered by tests with simulated responses only.

For detailed changes, see `CHANGELOG.md`. Review `SECURITY.md` before reporting vulnerabilities or publishing downstream deployments.
