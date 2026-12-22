"""호환 경로: 실제 모듈은 meditip.collect.mfds이다. 기존 import 경로를 유지한다."""
import sys as _sys
from meditip.collect import mfds as _real
_sys.modules[__name__] = _real
