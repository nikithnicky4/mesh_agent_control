"""Export the paper's parameter table and the environment record from the code.

Run it whenever a parameter changes:

    .venv\\Scripts\\python.exe -m experiments.parameters_table

It writes ``docs/parameter-table.md`` (for the paper), ``results/raw/parameters.csv``
(for a script) and ``results/raw/environment.json`` (the machine and commit that
produced them). None of the three is ever edited by hand -- they are generated, so the
table in the paper cannot drift away from the code it claims to describe.
"""

from __future__ import annotations

from pathlib import Path

from meshsim import parameters

from experiments.environment import write_json

ROOT = Path(__file__).resolve().parent.parent
TABLE_PATH = ROOT / "docs" / "parameter-table.md"
CSV_PATH = ROOT / "results" / "raw" / "parameters.csv"
ENVIRONMENT_PATH = ROOT / "results" / "raw" / "environment.json"


def main() -> None:
    TABLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TABLE_PATH.write_text(parameters.to_table() + "\n", encoding="utf-8")
    parameters.write_csv(CSV_PATH)
    write_json(ENVIRONMENT_PATH)
    print(f"{len(parameters.PARAMETERS)} parameters in {len(parameters.groups())} groups")
    for path in (TABLE_PATH, CSV_PATH, ENVIRONMENT_PATH):
        print(f"wrote {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
