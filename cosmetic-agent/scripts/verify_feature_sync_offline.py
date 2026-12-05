"""Run one feature delivery suite with the existing strict offline guard."""
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
SUITES = {
    "email": "scripts/check_email_flows_offline.py",
    "products": "scripts/verify_product_display_offline.py",
    "trace-export": "tests/test_trace_export_offline.py",
    "trace-sampling": "tests/test_chat_trace_sampling_offline.py",
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in SUITES:
        raise SystemExit("Choose one suite: " + ", ".join(SUITES))
    path = ROOT / SUITES[sys.argv[1]]
    guard = runpy.run_path(str(ROOT / "scripts/verify_turn_runtime_offline.py"))
    sys.argv = [str(path), *sys.argv[2:]]
    try:
        runpy.run_path(str(path), run_name="__main__")
    finally:
        if guard["violations"]:
            raise RuntimeError("Offline guard blocked external access or startup")
