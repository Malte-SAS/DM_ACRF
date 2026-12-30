"""Streamlit entry point for the existing Phase 1 application."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
source = str(Path(__file__).resolve().parent / "clinical-crf-to-cdisc")
if source not in sys.path:
    sys.path.insert(0, source)

from app import main

if __name__ == "__main__":
    main()
