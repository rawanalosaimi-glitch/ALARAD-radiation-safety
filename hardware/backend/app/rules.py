"""
Re-exports the Phase 1 processing rules (hardware/server_rules/processing_rules.py)
unchanged, so Phase 2 never re-implements logic that is already written and
unit-tested. This is the only file in the backend that knows the on-disk
layout of Phase 1's artifacts.
"""
import sys
from pathlib import Path

_SERVER_RULES_DIR = Path(__file__).resolve().parents[2] / "server_rules"
_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema" / "alarad-reading.schema.json"

if str(_SERVER_RULES_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVER_RULES_DIR))

from processing_rules import (  # noqa: E402,F401
    is_delayed,
    classify_sequence,
    classify_duplicate,
    is_frozen,
    should_count_toward_official_dose,
    DELAYED_THRESHOLD_SECONDS,
    FROZEN_REPEAT_COUNT,
)

SCHEMA_PATH = _SCHEMA_PATH
