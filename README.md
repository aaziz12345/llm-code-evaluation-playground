# llm-code-evaluation-playground

Lightweight, production-style repository evaluator that simulates a simplified LLM code evaluation pipeline used in AI-assisted code review and benchmark workflows.

## Why This Project

Modern AI coding systems need repeatable ways to evaluate generated or submitted code across languages. This project demonstrates a practical CI-style evaluator that can:

- Clone target repositories
- Detect project stack (Python, Node, .NET)
- Install dependencies
- Run tests and capture normalized metrics
- Compute coverage where available
- Produce a weighted evaluation score
- Run consistently inside Docker

## Architecture

```text
+---------------------------+
| scripts/evaluate_repo.py  |  <- CLI orchestration only
+-------------+-------------+
              |
              v
+---------------------------+      +---------------------------+
| core/repo_cloner.py       |----->| target repo (temp dir)   |
+---------------------------+      +---------------------------+
              |
              v
+---------------------------+
| core/repo_analyzer.py     |
+---------------------------+
              |
              v
+---------------------------+      +---------------------------+
| core/test_runner.py       |----->| language-specific tools   |
+---------------------------+      | pytest / npm / dotnet     |
              |
              v
+---------------------------+
| core/coverage_calculator.py|
+---------------------------+
              |
              v
+---------------------------+
| core/evaluator.py         |  <- pluggable metrics + scoring
+-------------+-------------+
              |
              v
+---------------------------+
| output/reports/*.json     |
+---------------------------+
```

## Repository Layout

```text
/core
  repo_cloner.py
  repo_analyzer.py
  test_runner.py
  coverage_calculator.py
  evaluator.py
  models.py
  logging_utils.py
/runners
  docker_runner.py
/scripts
  evaluate_repo.py
/output
  reports/
Dockerfile
docker-compose.yml
requirements.txt
README.md
```

## Evaluation Flow

1. Clone a GitHub repository into a temporary directory.
2. Analyze repository structure and detect language/framework metadata.
3. Install dependencies and run tests.
4. Calculate coverage when supported tools are available.
5. Collect static metrics (file count, LOC, large files, missing README).
6. Compute weighted score and write JSON report.

## Scoring Formula

`score = (tests_passed_ratio * 0.4 + coverage_ratio * 0.3 + has_tests * 0.2 + structure_quality * 0.1) * 100`

Where:

- `tests_passed_ratio` is passed/total tests
- `coverage_ratio` is line coverage percentage normalized to 0..1
- `has_tests` is binary (1 or 0)
- `structure_quality` is derived from static project hygiene signals

## Local Run

Prerequisites:

- Python 3.11+
- git
- language runtimes as needed (Node/.NET for those targets)

Install evaluator dependencies:

```bash
pip install -r requirements.txt
```

Run evaluation:

```bash
python scripts/evaluate_repo.py https://github.com/user/repo
```

Optional markdown report:

```bash
python scripts/evaluate_repo.py https://github.com/user/repo --write-markdown
```

## Docker Run

Build image:

```bash
docker compose build
```

Run evaluator:

```bash
docker compose run --rm evaluator https://github.com/user/repo
```

Reports are persisted to local `output/reports` via mounted volume.

## Sample JSON Output

```json
{
  "repo_url": "https://github.com/user/repo",
  "repo_name": "repo",
  "evaluated_at_utc": "2026-03-01T10:00:00+00:00",
  "language": "python",
  "tests": {
    "exit_code": 0,
    "tests_total": 42,
    "tests_failed": 1,
    "tests_passed": 41
  },
  "coverage": {
    "line_coverage_pct": 78.5,
    "branch_coverage_pct": 64.2,
    "tool": "pytest-cov",
    "available": true
  },
  "static_metrics": {
    "file_count": 87,
    "loc": 10342,
    "large_files": ["src/legacy_module.py"],
    "has_readme": true
  },
  "score": 74.96,
  "summary": "Repository 'repo' (python) scored 74.96/100. Tests passed: 41/42; 78.50% line coverage."
}
```

## CI-Style Usage

The evaluator is deterministic and scriptable, so it can be used in pipelines for:

- AI-generated code evaluation
- benchmark harnesses
- PR validation prototypes
- coding-assistant quality gates

Use [`runners/docker_runner.py`](/d:/Side%20Work/GitHub/Repos/llm-code-evaluation-playground/runners/docker_runner.py) if you want to trigger Docker runs from another Python orchestration layer.

## Extensibility

`core/evaluator.py` exposes a pluggable metric interface:

```python
class EvaluationMetric(ABC):
    def evaluate(self, repo_context) -> float:
        ...
```

This enables adding future metrics such as:

- LLM code quality scoring
- security scanning score
- complexity/maintainability score
- style/lint conformance score

## Roadmap

1. Add AST-based complexity metrics per language.
2. Integrate optional LLM rubric scoring with prompt + trace logging.
3. Emit JUnit and SARIF outputs for richer CI integrations.
4. Add policy thresholds for automated pass/fail gates.

## Why It Matters for AI Systems

This project demonstrates practical AI infrastructure concerns: reliable execution isolation, reproducible metrics, language-aware evaluation, and extensible scoring design. Those are core capabilities for shipping trustworthy AI coding tools.

