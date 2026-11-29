# NOVA Framework Changelog

## [0.4.1] - 2026-11-29

### Fixed
- Rules whose condition needs both a semantic pattern and an LLM check, such as `semantics.$a and llm.$b` or `(keywords.* or semantics.*) and llm.$c`, now evaluate both. When deciding whether semantics could still change the result, the engine assumed every LLM check was false, so it skipped the semantic patterns and then the LLM check as well. Such a rule could not match through its semantic patterns and reported no warning. This affected `novarun`, `NovaMatcher`, `NovaScanner` and the SDK in every earlier release. Rules of this shape now run the embedding model and, when a semantic pattern matches, the LLM check, so they can produce matches and model calls they did not produce before.
- When the semantic extra is not installed, such a rule now reports that it requires semantic evaluation instead of silently not matching.

### Changed
- The analysis that decides whether semantic patterns can still change a rule's result is cached per condition and keyword outcome, which makes repeated scans faster.

## [0.4.0] - 2026-11-29

### Security
- The optional semantic extra no longer resolves `sentence-transformers` versions affected by PYSEC-2026-4164 (CVE-2026-68770), which was fixed in 5.6.0; the extra now requires `~=6.0.1`.

### Dependencies
- Updated the optional semantic stack to `sentence-transformers~=6.0.1` and `transformers~=5.17.0`.
- Updated development tooling: `pytest~=9.1.1`, `pytest-asyncio~=1.4.0`, `ruff~=0.16.8`, `pip-audit~=2.10.1`, `build~=1.6.1`, `twine~=7.0.0`, `pymdown-extensions~=12.0`, and a `setuptools>=84.0.0` build requirement. The ruff rule set is now pinned in `pyproject.toml` to the rules the gates already enforced, because newer ruff releases enable many more by default.
- Updated CI actions: `actions/checkout@v7`, `actions/setup-python@v7`, `github/codeql-action@v4`.

### Added
- Decision model questions (`noul`, `choice`, and `score`) under `llm:` through OpenRouter Decisions or Ollama, alongside fully supported quoted LLM checks.
- Explicit typed-model activation, provider/model configuration, and caller-supplied context through the CLI and SDK.
- Native typed answers and diagnostics, including probabilities and confidence when supplied. Required checks that fail at runtime raise `NovaEvaluationError` instead of becoming nonmatches.
- `ScanResult.incomplete_rules` and `scan_with_details()["incomplete_rules"]` list rules whose required checks were not run (Decision disabled or skipped), as `"llm.$name: reason"` entries. These scans return normally with `evaluation_complete`, `allowed` and `clean` all False, so a missing Decision configuration cannot break scanning for unrelated rules. The SDK logs one `nova.decision` warning when typed rules load while Decision is disabled, and the CLI prints a `--decision` hint.
- Runnable examples in `examples/decision/` (rules, fixture demo, quality and provider-comparison harnesses), referenced from the guides.

### Changed
- LLM checks are evaluated at a fixed low temperature (`0.1`) instead of the rule's number, so verdicts no longer become more random as a threshold is raised.
- For rule files without typed questions, the CLI's verbose output shows each LLM verdict and confidence next to the rule's threshold.
- Rule parsing supports nested typed declarations while preserving existing quoted LLM syntax.
- Rule files are read by one shared lexer. Across 281 real rule files, parses are unchanged except where a rule was malformed: an unclosed string or stray text outside a rule is now an error instead of being silently accepted. Files whose only content before the first rule is a comment header now load in the SDK.
- Policy and global `on_block`/`on_flag` callbacks run after the scan result is final, and never for a scan that raises `NovaEvaluationError`.

### Breaking
- The number on a quoted `llm:` pattern, as in `$check = "prompt" (0.7)`, is now the confidence threshold the documentation describes: the pattern matches only when the LLM answers yes with at least that confidence. Until now the value was sent to the model as its temperature and the reported confidence was never checked, so any yes matched. Rules can stop matching where the model answers yes below the stated threshold; lower the number to keep the previous behaviour, and `(0.0)` accepts any yes. A yes that comes without a usable confidence fails closed with a warning unless the threshold is `0.0`; reported confidences are clamped to 0-1 on every provider. A pattern without a number uses `0.6`, for rules parsed from `.nov` files and for `LLMPattern` objects built in code (previously `0.1`).
- The `decision:`, `sys1:`, `jev:` and `detection:` sections are rejected with a message to move declarations under `llm:` and reference them as `llm.$name`. The Laya provider was removed; serve compatible models through Ollama instead.
- `@nova.protect()` binds arguments by signature. Previously a missing argument skipped the scan and the scanner fell back to the first positional argument. Now a missing, `None` or non-string scan argument raises `NovaEvaluationError` (`missing_scan_text`) before the function runs, and a `param_name` that the function does not accept raises `NovaConfigError` at decoration time. Functions taking `**kwargs` are scanned through the keyword named by `param_name`.

### Fixed
- Replaced provider default models that no longer exist: Anthropic now defaults to `claude-opus-5-5` (was the retired `claude-3-sonnet-20240229`) and Groq to `openai/gpt-oss-120b` (was `llama-3.3-70b-versatile`). Override with `--model`, `llm_model=`, or the `ANTHROPIC_LLM_MODEL` / `GROQ_LLM_MODEL` environment variables.
- Included `examples/openai_example.py` in the source distribution so the test that loads it can run from the archive.
- OpenAI, Azure OpenAI, OpenRouter and Anthropic evaluators no longer fail every LLM check on models that accept only their default sampling settings. When a model rejects the temperature with HTTP 400, the request is retried once without it and the evaluator stops sending it. Previously these rules failed closed and never matched.
- The Anthropic evaluator reads the verdict from the response's text blocks, so a leading thinking block is no longer parsed as an empty non-match, and a response with no text is reported as an evaluation error. Its output limit was raised from 200 to 1024 tokens for models that think before answering.
- `@nova.protect()` scans default argument values and bound-method arguments, applies rules added after decoration, and respects `skip_decision`.
- In the SDK, a malformed rule in a multi-rule file no longer hides its valid siblings when `ignore_invalid_rules=True`; the broken block is reported by number.

## [0.3.1] - 2026-09-21

### Security
- Raised the optional semantic dependency to `transformers~=5.10.0` to exclude versions affected by CVE-2026-9856.
- Includes the documentation dependency updates to `mkdocs~=1.6.1`, `mkdocs-material~=9.7.7`, and `pymdown-extensions~=11.0`, excluding versions affected by CVE-2026-73295 and CVE-2026-61632.

### Fixed
- Included `nova/sdk/README.md` in source and wheel distributions so the SDK guide ships with the package and the source distribution's metadata tests can run.
- Added the SDK guide to required artifact contents to catch future packaging omissions.

## [0.3.0] - 2026-07-07

### Security
- Updated the `docs` extra to `mkdocs~=1.6.1` and `mkdocs-material~=9.7.7`, and added an explicit `pymdown-extensions~=11.0` floor so documentation builds cannot resolve versions vulnerable to CVE-2026-61632. Runtime dependencies were never affected.

### Added
- Added optional OpenRouter app attribution headers through `OPENROUTER_HTTP_REFERER` and `OPENROUTER_APP_TITLE` environment variables, or the `http_referer` and `app_title` `OpenRouterEvaluator` constructor arguments.
- Added `ARCHITECTURE.md` describing the repository layout, detection pipeline, and configuration precedence.
- Added a troubleshooting guide to `INSTALLATION.md`.
- Added SDK quick-start and testing sections to `README.md`.

### Fixed
- Fixed CLI startup so keyword-only scans and `novarun --help` do not import optional `transformers` or `torch` packages.

### Changed
- Promoted the package development status from Beta to Production/Stable and removed beta disclaimers from the README, documentation, and governance docs.
- Restructured `nova/evaluators/llm.py` (1,372 lines) into the `nova/evaluators/llm/` package with per-provider modules and shared cache/session infrastructure. All public imports from `nova.evaluators.llm` are unchanged.
- Moved `NovaRuleFileParser` into `nova/core/rule_file.py`; it remains importable from `nova.core.parser`.
- Split `tests/test_sdk.py` into `tests/test_sdk.py` (engine, decorator, async, debug) and `tests/test_sdk_components.py` (policy, scan results, redaction).

### Removed
- Removed legacy manual test harnesses that predated the pytest suite: `tests/novatest.py`, `tests/novatester.py`, `tests/testerror.py`, `tests/validateerror.py`, and `tests/prompts_testing.txt`.
- Removed the obsolete root `test.py` scratch script (it referenced a nonexistent rules path and private matcher APIs) and dropped it from the lint/compile gates in CI and documentation.
- Removed the unused `first.gif` asset.

## [0.2.1] - 2026-05-15

### Added
- Added `OpenRouterEvaluator` for OpenRouter's OpenAI-compatible chat completions API.
- Added `llm_type="openrouter"` and `--llm openrouter` support.
- Added `NovaScanner` LLM provider selection and injected evaluator reuse.
- Added `OPENROUTER_API_KEY`, `OPENROUTER_LLM_MODEL`, and `OPENROUTER_MODEL` environment variable support.
- Added CLI smoke tests for `novarun` help output, OpenRouter argument support, and keyword-only scans.
- Added regression tests for quantified condition wildcards, condition-change helper behavior, matcher short-circuiting, and package metadata.
- Added GitHub Actions CI for Python 3.10-3.13, pytest, Ruff correctness checks, bytecode compilation, and package builds.
- Added Twine package metadata validation for release builds.
- Added isolated wheel install smoke testing for built package artifacts.
- Added CodeQL and Dependabot configuration.
- Added `security` and `semantic` package extras, plus CI dependency audits with `pip-audit`.
- Added `scripts/audit_dependencies.py` to audit runtime, semantic, and development dependency groups from package metadata without auditing ambient runner packages.
- Added `SECURITY.md`, `CONTRIBUTING.md`, `RELEASE.md`, pull request template, and issue templates.
- Added SDK `ScanResult.warnings`, `ScanResult.rule_warnings`, and `ScanResult.has_warnings` so callers can detect degraded semantic/LLM coverage even when no rules match.

### Fixed
- Restored working `can_llm_change_outcome()` and `can_semantics_change_outcome()` behavior after upstream placeholder stubs.
- Fixed `N of keywords.*`, `N of semantics.*`, and `N of llm.*` condition evaluation order.
- Fixed `all of ...` and quantified prefix wildcard conditions across parser, matcher, and condition helpers.
- Fixed matcher short-circuiting so cross-stage quantified wildcards cannot match before later stages run.
- Fixed rules that require unavailable semantic or LLM evaluation to fail closed when that stage could affect the outcome.
- Fixed LLM response cache keys to include provider context and temperature.
- Fixed regex case sensitivity: `/pattern/` is case-sensitive and `/pattern/i` is case-insensitive.
- Restored `nova.utils.log_buffer` with ring-buffer log streaming helpers.
- Restored logger format presets, JSON formatting, and `set_log_format()`.
- Restored provider-specific LLM model environment overrides such as `OPENAI_LLM_MODEL` and `ANTHROPIC_LLM_MODEL`.
- Fixed `.gitignore` so `tests/` is no longer ignored.
- Fixed README and installation quick-start CLI flags.
- Fixed README license link.
- Fixed public `nova.__version__` to match package metadata from a single source of truth.
- Fixed advertised Python support to require Python 3.10+, matching the audited runtime dependency floor.
- Fixed SDK rule loading to fail closed on missing, malformed, or duplicate rule files unless `ignore_invalid_rules=True`.
- Fixed SDK directory loading to discover nested `.nov` files.
- Fixed `NovaScanner` duplicate rule handling so constructor and batch additions cannot overwrite or partially mutate scanner state.
- Fixed SDK fast-path LLM scans so they no longer mutate shared matcher evaluator state during concurrent scans.
- Fixed SDK dynamic LLM rule additions to use the configured provider/model instead of falling back to matcher defaults.
- Fixed SDK scans to apply Unicode normalization before matching, closing a homoglyph and zero-width keyword evasion gap.
- Fixed SDK keyword redaction to fall back to normalized text when a match only exists after Unicode normalization.
- Fixed SDK keyword redaction to honor literal, regex, and case-sensitive keyword semantics.
- Fixed single-rule parser and CLI loading so leading header comments before `rule` declarations are accepted.
- Fixed multi-rule CLI loading to use the shared rule-file parser and fail closed on malformed or duplicate rules.
- Fixed CLI output so fail-closed semantic/LLM evaluation warnings are visible even without verbose mode.
- Fixed parser handling for unknown rule sections so typos now fail closed instead of being silently ignored.
- Fixed parser validation so variable names must be unique across `keywords`, `semantics`, and `llm`, preventing ambiguous standalone references and cross-section wildcard collisions.
- Fixed parser validation so malformed variable names are rejected before they can produce ambiguous condition behavior.
- Fixed parser comment handling so `#` whole-line comments are accepted consistently inside rule sections.
- Fixed multi-rule boundary detection so `rule` inside metadata or prompts is not mistaken for a rule declaration.
- Fixed matcher scheduling for bare section quantifiers such as `any of keywords`, `all of semantics`, and `2 of llm`.
- Fixed short-circuit analysis so bare semantic and LLM quantifiers are not skipped before their evaluators run.
- Fixed condition variable replacement so similarly named variables such as `$a` and `$aa` cannot corrupt each other during evaluation.
- Fixed parser validation so unsupported raw standalone wildcards like `$risk*` are rejected instead of being mistaken for shorter variable names.
- Fixed matcher and parser variable-reference analysis so section prefix wildcards like `keywords.$risk*` are not also treated as shorter direct variables.
- Fixed explicit `skip_llm=True` matching so skipped LLM values fail closed when they could change the condition outcome.
- Fixed matcher evaluator error handling so keyword, semantic, and LLM evaluator failures fail closed instead of turning into `False` values that can satisfy negated conditions.
- Fixed high-level SDK scans so fail-closed matcher warnings are surfaced instead of being hidden when a degraded rule does not match.
- Fixed SDK `RuleMatch.matched_patterns` population and `ScanResult.to_dict()` so serialized matches preserve LLM match evidence, source files, and matched pattern names.
- Fixed SDK parallel LLM evaluation so worker exceptions are surfaced as rule warnings instead of being silently swallowed.
- Fixed SDK policy action normalization so string defaults, severity actions, setters, and `PolicyRule` objects behave like `Action` enum values.
- Fixed SDK policy config validation so malformed policy shapes fail with clear errors, and added string action shorthand such as `{"RuleName": "block"}`.
- Fixed configuration loading so `GROQ_API_KEY` is captured consistently with other supported LLM provider credentials.
- Fixed `novarun --config` so provider, model, credentials, Azure endpoints, and Ollama hosts are applied while preserving CLI and environment precedence.
- Fixed explicit config loading so missing or malformed `--config` files fail fast instead of silently falling back to defaults.
- Fixed `NovaConfig.save()` so write failures raise an exception instead of being hidden behind a printed message.

### Changed
- Moved test, lint, documentation, security-audit, semantic-model, provider-SDK example, and release tooling out of default runtime dependencies.
- Removed unused `pyyaml`, `openai`, and `anthropic` packages from the standard install footprint; provider evaluation uses Nova's HTTP evaluators.
- Updated default `requests` and optional semantic stack dependency pins to versions that pass a clean `pip-audit` check.
- Removed Python 3.8 and 3.9 from the CI matrix because audited runtime dependencies no longer support them.
- Removed the deprecated license classifier while keeping MIT license metadata.
- Hardened condition evaluation with a restricted AST evaluator instead of Python `eval()`.
- Broadened the Ruff gate to cover the maintained source, test, and script surface.

### Notes
- Live provider checks should use temporary API keys and should never commit secrets.
- NOVA remains beta software; review `SECURITY.md` and `RELEASE.md` before publishing production releases.

## [0.1.4] - 2025-04-13

### Fixed
- Reduced tokenizer warning noise from the transformers stack.
- Updated warning handling around tokenization cleanup.

## [0.1.2] - 2024-12-18

### Added
- Renamed the package to `nova-hunting`.
- Added LLM evaluator sharing across scanner runs.
- Added lazy initialization of LLM resources.
- Added Groq Cloud evaluator support.

### Fixed
- Fixed invalid regex pattern validation in the parser.
- Added error handling for malformed regex patterns.
