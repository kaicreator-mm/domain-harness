"""``python -m dh_oracle`` entry point — delegates to the manifest CLI (see ``dh_oracle/manifest.py``)."""
from .manifest import main

if __name__ == "__main__":
    raise SystemExit(main())
