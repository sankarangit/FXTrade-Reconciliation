from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag import RagService  # noqa: E402

if __name__ == "__main__":
    count = RagService().build()
    print(f"Indexed {count} synthetic policy and historical-case chunks.")
