"""End-to-end reproducible analytics pipeline for Zippto Night Owl Analytics.

Executes:
  Phase 2: Reproducible data cleaning (src/data_cleaning.py)
  Phase 3: DuckDB analytical data model (src/build_duckdb.py)
  Phase 4: All 12 business questions & SQL files (src/business_questions.py)
  Phase 5: Unit economics & dashboard aggregate cubes (src/unit_economics.py)
  Phase 6: A/B experiment statistical analysis (src/experiment_analysis.py)
"""

from __future__ import annotations

import time

from data_cleaning import run_cleaning
from build_duckdb import build_database
from business_questions import run_questions
from unit_economics import run_unit_economics
from experiment_analysis import run_experiment_analysis


def main() -> None:
    t0 = time.perf_counter()
    print(">>> Phase 2: Data Cleaning")
    run_cleaning()
    print("\n>>> Phase 3: DuckDB Analytical Model")
    con = build_database()
    con.close()
    print("\n>>> Phase 4: All 12 Business Questions")
    run_questions()
    print("\n>>> Phase 5: Unit Economics & Dashboard Cubes")
    run_unit_economics()
    print("\n>>> Phase 6: A/B Experiment Analysis")
    run_experiment_analysis()
    print(f"\n=== ALL PIPELINE PHASES COMPLETED IN {time.perf_counter() - t0:.1f}s ===")


if __name__ == "__main__":
    main()
