# LEXam → Harbor Adapter

Harbor-compatible adaptation of the [LEXam benchmark](https://github.com/LEXam-Benchmark/LEXam) for evaluating LLM legal reasoning on Swiss, EU, and international law.

**This is not an original dataset.** It is a mechanical transformation of LEXam's MCQ data into Harbor's task directory format. All questions, answers, and metadata originate from the LEXam benchmark.

The purpose of this adaptation is to make LEXam testable with Harbor's ecosystem of agents (Claude Code, Codex, Gemini CLI, etc.) and potentially MCP tools — enabling standardized legal reasoning evaluation across different agent architectures and tool configurations.

## Original Dataset

- **Paper:** LEXam: A Comprehensive Benchmark for Legal Reasoning (ICLR 2026)
- **Repository:** https://github.com/LEXam-Benchmark/LEXam
- **HuggingFace:** https://huggingface.co/datasets/LEXam-Benchmark/LEXam
- **License:** CC-BY-4.0 (data), Apache 2.0 (code)
- **Authors:** See [CITATION.bib](https://github.com/LEXam-Benchmark/LEXam/blob/main/CITATION.bib)

## What's included

| Dataset | Tasks | Verification | Status |
|---------|-------|-------------|--------|
| `lexam-mcq` | 4,696 | Deterministic (exact match) | Ready |
| `lexam-oq` | ~2,840 | LLM-as-a-Judge | Not yet adapted |

### MCQ breakdown

| Subset | Tasks |
|--------|-------|
| 4-choice | 1,655 |
| 8-choice | 1,463 |
| 16-choice | 1,028 |
| 32-choice | 550 |

### Categories (for radar chart)

| Category | Tasks | Description |
|----------|-------|-------------|
| Criminal | 1,238 | Strafrecht, Nebenstrafrecht, Jugendstrafrecht |
| Public | 1,352 | Steuerrecht, Rechtsetzungslehre |
| Private | 524 | Nachlassplanung, Lizenzrecht, Wirtschaftsrecht |
| Interdisciplinary | 1,582 | Swiss Law overview, cross-cutting topics |

Questions are in German and English, covering Swiss and international jurisdictions.

## How it was generated

The adapter script `generate_mcq_tasks.py` reads LEXam's xlsx files and produces one Harbor task directory per question:

```bash
python3 generate_mcq_tasks.py --output-dir datasets/lexam-mcq
```

Each task directory contains:

```
lexam-mcq4-cr-0001/
├── task.toml           # Harbor metadata (area, jurisdiction, language as tags)
├── instruction.md      # Question + lettered choices + "write answer to /app/answer.txt"
├── environment/
│   └── Dockerfile      # python:3.11-slim (minimal, shared across all tasks)
├── tests/
│   └── test.sh         # Compares /app/answer.txt against the gold answer letter
└── solution/
    └── solve.sh        # Writes the correct letter
```

The task slug encodes the subset and legal area: `lexam-mcq{N}-{area_code}-{index}` where area codes are `cr` (Criminal), `pu` (Public), `pr` (Private), `in` (Interdisciplinary).

No modifications were made to the question content or gold answers. The instruction prompt follows LEXam's original style (adapted from their `lexam_mcq_evals.py`).

## Running

### Full dataset (local path)

```bash
curl -X POST http://<harbor>:9717/api/runs \
  -H "Authorization: Bearer $HB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "datasets": [{"path": "/persistent/lexam-harbor/datasets/lexam-mcq"}],
    "model": "your-model",
    "apiBase": "http://your-inference-endpoint/v1",
    "apiKey": "sk-..."
  }'
```

### Subset (e.g. 4-choice criminal law only)

```bash
curl -X POST http://<harbor>:9717/api/runs \
  -H "Authorization: Bearer $HB_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "datasets": [{
      "path": "/persistent/lexam-harbor/datasets/lexam-mcq",
      "task_names": ["lexam-mcq4-cr-*"]
    }],
    "model": "your-model",
    "apiBase": "http://your-inference-endpoint/v1",
    "apiKey": "sk-..."
  }'
```

## Regenerating

Clone the original LEXam dataset into `source/` (gitignored), then run the adapter:

```bash
git clone https://github.com/LEXam-Benchmark/LEXam.git source/LEXam
pip install openpyxl
python3 generate_mcq_tasks.py
```

This reads `source/LEXam/data/*.xlsx` and writes task directories to `datasets/lexam-mcq/`.

To regenerate after upstream changes:

```bash
cd source/LEXam && git pull && cd ../..
rm -rf datasets/lexam-mcq
python3 generate_mcq_tasks.py
```
