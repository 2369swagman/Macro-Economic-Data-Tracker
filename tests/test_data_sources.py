"""Offline tests for the automatic-source parsers. Run: python -m pytest tests  (or python tests/test_data_sources.py)"""
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import data_sources as ds  # noqa: E402


def test_parse_ff_value():
    assert ds.parse_ff_value("188K") == 188000
    assert ds.parse_ff_value("4.1%") == 4.1
    assert ds.parse_ff_value("-0.2%") == -0.2
    assert ds.parse_ff_value("7.44M") == 7440000
    assert ds.parse_ff_value("") is None
    assert ds.parse_ff_value("n/a") is None


def test_ff_title_mapping():
    assert ds.ff_metric_for_title("Non-Farm Employment Change") == "Nonfarm Payrolls"
    assert ds.ff_metric_for_title("ADP Non-Farm Employment Change") is None
    assert ds.ff_metric_for_title("ISM Services PMI") == "ISM Non-Manufacturing PMI"
    assert ds.ff_metric_for_title("Final Manufacturing PMI") is None
    assert ds.ff_metric_for_title("Prelim UoM Consumer Sentiment") == "Consumer Confidence"
    assert ds.ff_metric_for_title("CB Consumer Confidence") is None


def test_latest_ism_links_picks_most_recent_month():
    html = ('<a href="/supply-management-news-and-reports/reports/ism-pmi-reports/pmi/december/">'
            '<a href="/supply-management-news-and-reports/reports/ism-pmi-reports/pmi/november/">'
            '<a href="/supply-management-news-and-reports/reports/ism-pmi-reports/services/december/">')
    links = ds.latest_ism_links(html, today=date(2027, 1, 6))
    assert links["pmi"].endswith("/pmi/december/")
    assert links["services"].endswith("/services/december/")


def test_parse_ism_reports():
    mfg = ("<h1>November 2026 ISM&reg; Manufacturing PMI&reg; Report</h1><p>The Manufacturing PMI&reg; "
           "registered 52.1 percent in November, 3.4 percentage points below the October figure of "
           "55.5 percent.</p>")
    r = ds.parse_ism_report(mfg, "pmi")
    assert r == {"value": 52.1, "previous_value": 55.5, "period": "Nov 2026"}
    svc = ("<p>November 2026 ISM&reg; Services PMI&reg; Report</p><p>In November, the Services PMI&reg; "
           "registered 53.0 percent, a decrease of 1.5 percentage points compared to October&rsquo;s "
           "figure of 54.5 percent.</p>")
    r = ds.parse_ism_report(svc, "services")
    assert r == {"value": 53.0, "previous_value": 54.5, "period": "Nov 2026"}


def _rec(metric, release, forecast, previous, hour=10):
    dt = datetime(*map(int, release.split("-")), hour, tzinfo=timezone(timedelta(hours=-5)))
    return {"metric": metric, "release_date": release, "release_datetime": dt.isoformat(),
            "forecast": forecast, "previous": previous}


def test_consensus_prefers_upcoming_release_and_keeps_history():
    h = {
        "a": _rec("Nonfarm Payrolls", "2026-11-06", 100000, 50000),
        "b": _rec("Nonfarm Payrolls", "2026-12-04", 92000, 165000),
        "c": _rec("CPI (YoY)", "2026-11-12", 3.0, 2.9),
    }
    now = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
    c = ds.consensus_from_history(h, now)
    assert c["Nonfarm Payrolls"]["value"] == 92000 and not c["Nonfarm Payrolls"]["released"]
    assert c["CPI (YoY)"]["value"] == 3.0 and c["CPI (YoY)"]["released"]


def test_latest_print_periods():
    h = {
        "a": _rec("Chicago PMI", "2026-10-30", 50.0, 52.0),
        "b": _rec("Chicago PMI", "2026-11-30", 54.2, 55.3),
        "c": _rec("ISM Manufacturing PMI", "2026-12-01", 55.0, 55.5),
    }
    chi = ds.latest_print_from_history(h, "Chicago PMI")
    assert (chi["value"], chi["previous_value"], chi["period"]) == (55.3, 52.0, "Oct 2026")
    ism = ds.latest_print_from_history(h, "ISM Manufacturing PMI")
    assert (ism["value"], ism["period"]) == (55.5, "Oct 2026")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
