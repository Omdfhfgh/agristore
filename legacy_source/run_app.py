"""
Convenience Launcher for AgriStore Customer Application
Run `python run_app.py` for normal startup (with license verification),
or `python run_app.py --dev-mode` during development.
"""
from __future__ import annotations
from app.main import main

if __name__ == "__main__":
    main()
