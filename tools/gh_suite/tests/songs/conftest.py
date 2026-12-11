import sys
from pathlib import Path
_SUITE = str(Path(__file__).resolve().parents[2])
if _SUITE not in sys.path:
    sys.path.insert(0, _SUITE)
import gh_suite  # noqa: F401
