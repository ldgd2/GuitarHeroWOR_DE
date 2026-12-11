import sys
from pathlib import Path
_ROOT = Path(__file__).resolve().parents[2]
_FMT = _ROOT / "gh_suite" / "formats"
for _p in (_ROOT, _FMT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import gh_suite  # noqa: F401
import gh_suite.formats.ui_script as wui
sys.modules.setdefault("wui", wui)
