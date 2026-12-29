"""Runs Cypher from a checkout: ``uv run main.py``. The program itself lives in src/cypher."""
from cypher.main import main

if __name__ == "__main__":
    raise SystemExit(main())
