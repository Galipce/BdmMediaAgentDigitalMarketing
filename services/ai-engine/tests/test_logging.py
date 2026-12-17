import subprocess
import sys
from pathlib import Path

SERVICE = Path(__file__).resolve().parents[1]


def test_outcome_lines_reach_the_process_log_at_info():
    """Plan 0020 H1: with no logging set up elsewhere (as under uvicorn), an INFO outcome line is written."""
    code = (
        "import logging, main\n"
        "logging.getLogger('ai_engine.discovery').info('creator discovery outcome=ok input_tokens=%d', 7)\n"
        "logging.getLogger('ai_engine.discovery').debug('debug line stays out')\n"
        "main.configure_logging()\n"
        "logging.getLogger('ai_engine.creator').info('second line once')\n"
    )
    r = subprocess.run(
        [sys.executable, "-c", code], check=False, cwd=SERVICE, capture_output=True, text=True, encoding="utf-8", timeout=60
    )
    assert r.returncode == 0, r.stderr
    assert "INFO:     ai_engine.discovery creator discovery outcome=ok input_tokens=7" in r.stderr
    assert "debug line stays out" not in r.stderr
    assert r.stderr.count("second line once") == 1
