"""Cross-language contract checks (actual compiled schedule and API behavior)."""
from pathlib import Path
import subprocess
from datetime import datetime
from mailbox_monitor.domain import HOURS, JST, next_slot, accepts
from mailbox_monitor.imaging import MAX_BYTES, MAX_PIXELS

ROOT=Path(__file__).resolve().parents[2]

def test_compiled_firmware_schedule_parity(tmp_path):
    executable=tmp_path/"schedule"
    subprocess.run(["g++","-std=c++17",str(ROOT/"firmware/tests/contract.cpp"),"-o",str(executable)],check=True)
    output=subprocess.check_output([str(executable)],text=True).splitlines()
    assert len(output)==1440
    for minute,line in enumerate(output):
        delta,scheduled=map(int,line.split())
        now=datetime(2026,12,16,minute//60,minute%60,tzinfo=JST)
        assert delta==int((next_slot(now)-now).total_seconds()/60)
        expected=now.hour in HOURS and now.minute<5
        assert bool(scheduled)==expected

def test_api_contract_limits():
    contract=(ROOT/"contracts/openapi.yaml").read_text()
    assert str(MAX_BYTES) in contract
    assert str(MAX_PIXELS) in contract
    assert "accepted, duplicate" in contract
    assert "exclusive" in contract
