"""Spawn-safe entry point. Child processes inherit the adjusted import path."""

if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from driver import main

    sys.exit(main())
