"""The bulk write goes up a byte a request, and every request runs the bulk write that is active by then: other code
uploaded over it at the same place hangs the Floor half-way."""
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_send_speed import fp  # noqa: E402

# When the code changes, give it a place no version used, and write both here
PLACE = (0x29F00D00, "c133a0d03323edfe")


def test_changed_code_needs_a_new_place():
    assert (fp.BULK_AT, hashlib.sha256(fp.BULK_BIN).hexdigest()[:16]) == PLACE
