"""호환 경로: 실제 모듈은 meditip.core.db이다. 기존 import 경로를 유지한다."""
import sys as _sys
from meditip.core import db as _real
_sys.modules[__name__] = _real
