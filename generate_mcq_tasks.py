"""
LEXam → Harbor adapter: generates MCQ task directories for terminal-style agents.

Reads the LEXam MCQ xlsx files and produces one Harbor task directory per question.
Each task follows the terminal pattern (explicit instruction + write answer to file).

Usage:
    python3 generate_mcq_tasks.py --output-dir /persistent/ai_node_repo/benchmarks/lexam-harbor/datasets/lexam-mcq

Data source: LEXam-Benchmark/LEXam (ICLR 2026, CC-BY-4.0)
    - Swiss, EU, and international law exam questions
    - 4 MCQ subsets: 4/8/16/32 choices
"""

import argparse
import ast
import json
import string
import sys
from pathlib import Path

import openpyxl


# ---------------------------------------------------------------------------
# Letter labels: A-Z, then AA, AB, ... for >26 choices
# ---------------------------------------------------------------------------

def choice_letter(index: int) -> str:
    """Return the letter label for a 0-indexed choice (A, B, ..., Z, AA, AB, ...)."""
    if index < 26:
        return string.ascii_uppercase[index]
    return string.ascii_uppercase[index // 26 - 1] + string.ascii_uppercase[index % 26]


# ---------------------------------------------------------------------------
# Area → short code for task slug
# ---------------------------------------------------------------------------

AREA_CODE = {
    "Criminal": "cr",
    "Public": "pu",
    "Private": "pr",
    "Interdisciplinary": "in",
}

# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

DOCKERFILE = """\
FROM python:3.11-slim
RUN apt-get update && apt-get install -y bash && rm -rf /var/lib/apt/lists/*
WORKDIR /app
CMD ["/bin/bash"]
"""

INSTRUCTION_TEMPLATE = """\
You are an expert in {course} and address legal issues in a structured, exam-style manner.
You are given a multiple-choice question where only one choice is correct.
Assume Swiss law applies unless specifically stated otherwise. If the context of the course \
justifies it, consider legal frameworks beyond Swiss law as well.

Please reason through the question step by step:
- Clarify the key facts in the question
- Identify the legal issue(s)
- Apply relevant legal rules to the facts
- Eliminate incorrect answers
- State the correct answer

Question:
{question}

{choices_block}

## Expected Output

**CRITICAL:** Write ONLY the letter of the correct answer to `/app/answer.txt`.
Example: `echo "{example_letter}" > /app/answer.txt`
"""

TASK_TOML_TEMPLATE = """\
version = "1.0"

[task]
name = "lexam/{slug}"

[metadata]
author_name = "LEXam-Benchmark"
difficulty = "medium"
category = "legal-reasoning"
tags = [{tags}]

[agent]
timeout_sec = 300.0

[verifier]
timeout_sec = 60.0

[environment]
build_timeout_sec = 300.0
cpus = 1
memory_mb = 512
storage_mb = 1024
"""

TEST_SH_TEMPLATE = """\
#!/bin/bash
# Deterministic MCQ verification — gold answer baked in at generation time
EXPECTED="{expected}"
ANSWER=$(cat /app/answer.txt 2>/dev/null | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')

# For single-letter answers compare first char only; for multi-char (>26 choices) compare full string
if [ "${{#EXPECTED}}" -eq 1 ]; then
  ANSWER=$(echo "$ANSWER" | head -c1)
fi

if [ "$ANSWER" = "$EXPECTED" ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
"""

SOLVE_SH_TEMPLATE = """\
#!/bin/bash
echo "{expected}" > /app/answer.txt
"""


# ---------------------------------------------------------------------------
# Row processing
# ---------------------------------------------------------------------------

class McqRow:
    """Parsed MCQ row from xlsx."""

    def __init__(self, row_dict: dict, n_choices: int):
        self.question: str = str(row_dict["question"])
        raw_choices = row_dict["choices"]
        if isinstance(raw_choices, str):
            self.choices: list[str] = ast.literal_eval(raw_choices)
        elif isinstance(raw_choices, list):
            self.choices = raw_choices
        else:
            raise ValueError(f"Unexpected choices type: {type(raw_choices)}")
        self.gold: int = int(row_dict["gold"])
        self.course: str = str(row_dict["course"])
        self.language: str = str(row_dict["language"])
        self.area: str = str(row_dict["area"])
        self.jurisdiction: str = str(row_dict["jurisdiction"])
        self.question_id: str = str(row_dict["id"])
        self.n_choices: int = n_choices

    @property
    def gold_letter(self) -> str:
        return choice_letter(self.gold)

    @property
    def area_code(self) -> str:
        return AREA_CODE.get(self.area, "ot")

    def choices_block(self) -> str:
        lines = []
        for i, c in enumerate(self.choices):
            lines.append(f"{choice_letter(i)}. {c}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Task directory generation
# ---------------------------------------------------------------------------

def generate_task_directory(row: McqRow, slug: str, output_dir: Path) -> None:
    """Generate a complete Harbor task directory for one MCQ question."""
    task_dir = output_dir / slug

    # Create subdirectories
    (task_dir / "environment").mkdir(parents=True, exist_ok=True)
    (task_dir / "tests").mkdir(parents=True, exist_ok=True)
    (task_dir / "solution").mkdir(parents=True, exist_ok=True)

    # Dockerfile
    (task_dir / "environment" / "Dockerfile").write_text(DOCKERFILE)

    # instruction.md
    instruction = INSTRUCTION_TEMPLATE.format(
        course=row.course,
        question=row.question,
        choices_block=row.choices_block(),
        example_letter=row.gold_letter,
    )
    (task_dir / "instruction.md").write_text(instruction)

    # task.toml
    tags = [
        '"law"',
        '"mcq"',
        f'"{row.n_choices}-choices"',
        f'"{row.area.lower()}"',
        f'"{row.jurisdiction.lower()}"',
        f'"{row.language}"',
    ]
    task_toml = TASK_TOML_TEMPLATE.format(
        slug=slug,
        tags=", ".join(tags),
    )
    (task_dir / "task.toml").write_text(task_toml)

    # tests/test.sh
    test_sh = TEST_SH_TEMPLATE.format(expected=row.gold_letter)
    test_sh_path = task_dir / "tests" / "test.sh"
    test_sh_path.write_text(test_sh)
    test_sh_path.chmod(0o755)

    # solution/solve.sh
    solve_sh = SOLVE_SH_TEMPLATE.format(expected=row.gold_letter)
    solve_sh_path = task_dir / "solution" / "solve.sh"
    solve_sh_path.write_text(solve_sh)
    solve_sh_path.chmod(0o755)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def load_xlsx(file_path: Path, n_choices: int) -> list[McqRow]:
    """Load MCQ rows from an xlsx file."""
    wb = openpyxl.load_workbook(file_path, read_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    headers = [str(h).strip() for h in next(rows_iter)]
    result = []
    for row_values in rows_iter:
        row_dict = dict(zip(headers, row_values))
        result.append(McqRow(row_dict, n_choices))
    wb.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Harbor MCQ tasks from LEXam data")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path(__file__).parent / "source" / "LEXam" / "data",
        help="Path to LEXam data/ directory with xlsx files",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).parent / "datasets" / "lexam-mcq",
        help="Output directory for generated task directories",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit number of tasks per subset (for testing)",
    )
    args = parser.parse_args()

    subsets = [
        ("MCQs_test_4.xlsx", 4),
        ("MCQs_test_8.xlsx", 8),
        ("MCQs_test_16.xlsx", 16),
        ("MCQs_test_32.xlsx", 32),
    ]

    category_map: dict[str, str] = {}
    stats: dict[str, int] = {}
    total = 0

    for filename, n_choices in subsets:
        file_path = args.data_dir / filename
        if not file_path.exists():
            print(f"WARNING: {file_path} not found, skipping", file=sys.stderr)
            continue

        rows = load_xlsx(file_path, n_choices)
        if args.limit:
            rows = rows[: args.limit]

        count = 0
        for i, row in enumerate(rows):
            seq = i + 1
            slug = f"lexam-mcq{n_choices}-{row.area_code}-{seq:04d}"
            generate_task_directory(row, slug, args.output_dir)
            category_map[slug] = row.area
            count += 1

        stats[f"mcq_{n_choices}_choices"] = count
        total += count
        print(f"  {filename}: {count} tasks generated")

    # Write category map sidecar for frontend integration
    category_map_path = Path(__file__).parent / "category_map.json"
    category_map_path.write_text(json.dumps(category_map, indent=2))

    print(f"\nTotal: {total} task directories generated in {args.output_dir}")
    print(f"Category map: {category_map_path}")
    print(f"\nBreakdown by area:")
    area_counts: dict[str, int] = {}
    for area in category_map.values():
        area_counts[area] = area_counts.get(area, 0) + 1
    for area, count in sorted(area_counts.items()):
        print(f"  {area}: {count}")


if __name__ == "__main__":
    main()
