from datetime import datetime
from mailbox_monitor.dashboard import render_dashboard
from mailbox_monitor.domain import JST
from mailbox_monitor.storage import Store


def test_occupancy_statistics_render_historical_decisions(tmp_path):
    store = Store(tmp_path / "db")
    def at(hour):
        return datetime(2026, 12, 18, hour, tzinfo=JST)
    for hour, occupancy in [(8, "EMPTY"), (10, "OCCUPIED"), (12, "UNKNOWN"),
                            (14, "OCCUPIED"), (16, "EMPTY"), (20, "OCCUPIED")]:
        store.ingest(at(hour), at(hour), str(hour), b"x", 4000, -89, occupancy, "test")
    now = at(21)
    state, latest, today, rows, more = store.dashboard(now, 1)
    html = render_dashboard(state, latest, today, rows, more, now, 1)
    assert html.count('class="occupancy-cell"') == 56
    assert 'data-state="UNKNOWN" title="12/18 12:00 判定不能"' in html
    assert 'data-state="MISSING" title="12/18 18:00 未撮影"' in html
    assert 'title="10時検出 1回"' in html
    assert 'title="14時検出 0回"' in html
    assert 'title="20時検出 0回"' in html
    assert '電池電圧' in html and 'Wi-Fi RSSI' in html
