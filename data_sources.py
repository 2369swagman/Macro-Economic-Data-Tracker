"""Free, automatic sources for consensus forecasts and PMI readings.

Sources (all free, no API key):
  * ForexFactory weekly calendar feed (nfs.faireconomy.media/ff_calendar_thisweek.json):
    consensus forecast + previous print for each US release this week. The feed only covers
    the current week, so every snapshot is persisted to DATA_DIR/ff_history.json to build history.
  * ISM Report On Business press releases (ismworld.org): headline Manufacturing and Services
    PMI plus the prior month's figure, parsed from the public monthly report pages.
  * Chicago PMI has no free publisher feed, so it comes from the ForexFactory "previous" value
    (the latest print as of each release week), persisted across weeks.
  * Regional Fed manufacturing surveys on FRED (Philadelphia, Empire State, Dallas) as a
    context composite that is always available.

Every fetcher degrades gracefully: on failure it falls back to the last good value persisted on
disk and reports the error instead of raising, so the dashboard keeps rendering.
"""
import html
import json
import os
import re
import threading
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).parent / "data"))
AUTO_CACHE_TTL_SECONDS = int(os.getenv("AUTO_CACHE_TTL_SECONDS", os.getenv("CACHE_TTL_SECONDS", "3600")))
HTTP_TIMEOUT = 15
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120 Safari/537.36"
)

FF_FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
ISM_BASE = "https://www.ismworld.org"
ISM_INDEX_URL = ISM_BASE + "/supply-management-news-and-reports/reports/ism-pmi-reports/"

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
MONTH_NUM = {m.lower(): i + 1 for i, m in enumerate(MONTHS)}

PMI_METRICS = ["ISM Manufacturing PMI", "ISM Non-Manufacturing PMI", "Chicago PMI"]

_lock = threading.RLock()
_mem_cache: Dict[str, Tuple[float, Any]] = {}


# --------------------------------------------------------------------------- persistence

def _load_json(name: str, default: Any) -> Any:
    try:
        with open(DATA_DIR / name, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save_json(name: str, value: Any) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = DATA_DIR / (name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=1, sort_keys=True)
        os.replace(tmp, DATA_DIR / name)
    except OSError:
        pass  # read-only filesystem etc.: we still work, just without history


def _cached(key: str, fn, force: bool = False):
    # One fetch at a time, so concurrent page loads don't hammer rate-limited sources.
    with _lock:
        hit = _mem_cache.get(key)
        if not force and hit and time.time() - hit[0] < AUTO_CACHE_TTL_SECONDS:
            return hit[1]
        value = fn()
        _mem_cache[key] = (time.time(), value)
        return value


def _get(url: str) -> requests.Response:
    resp = requests.get(url, timeout=HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return resp


def _get_ism(url: str) -> str:
    """One plain request per page. ismworld.org sometimes answers anonymous visitors with a
    redirect to a reCAPTCHA check; we never try to get past it. That refresh just fails, the
    last stored value (or the ForexFactory print) is used, and the next refresh tries again."""
    resp = requests.get(url, timeout=HTTP_TIMEOUT, headers={"User-Agent": USER_AGENT}, allow_redirects=False)
    if resp.status_code in (301, 302, 303, 307, 308):
        raise RuntimeError("ismworld.org asked for a bot check this time")
    resp.raise_for_status()
    return resp.text


def _month_label(d: date) -> str:
    return d.strftime("%b %Y")


def _prev_month(year: int, month: int) -> Tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


# Months between the data month and its release: ISM reports a month on the first business days
# of the next month; Chicago PMI is released on the last business day of the month it covers.
RELEASE_LAG_MONTHS = {"ISM Manufacturing PMI": 1, "ISM Non-Manufacturing PMI": 1, "Chicago PMI": 0}


def _period_key(period: Optional[str]) -> Tuple[int, int]:
    try:
        d = datetime.strptime(period or "", "%b %Y")
        return (d.year, d.month)
    except ValueError:
        return (0, 0)


def previous_print_period(metric: str, release_date: str) -> str:
    """Data month of the 'previous' value listed for a release on `release_date`."""
    rel = date.fromisoformat(release_date)
    y, m = rel.year, rel.month
    for _ in range(RELEASE_LAG_MONTHS.get(metric, 1) + 1):
        y, m = _prev_month(y, m)
    return _month_label(date(y, m, 1))


def _is_released(rec: Dict[str, Any], now: Optional[datetime] = None) -> bool:
    try:
        when = datetime.fromisoformat(rec["release_datetime"])
        return when <= (now or datetime.now(when.tzinfo))
    except (KeyError, TypeError, ValueError):
        return rec.get("release_date", "") < date.today().isoformat()


# --------------------------------------------------------------------------- ForexFactory

def parse_ff_value(s: Optional[str]) -> Optional[float]:
    """'188K' -> 188000, '4.1%' -> 4.1, '7.44M' -> 7440000, '-0.2%' -> -0.2."""
    if not s:
        return None
    s = s.strip().upper().replace(",", "")
    mult = 1.0
    if s.endswith("%"):
        s = s[:-1]
    elif s.endswith("K"):
        s, mult = s[:-1], 1e3
    elif s.endswith("M"):
        s, mult = s[:-1], 1e6
    elif s.endswith("B"):
        s, mult = s[:-1], 1e9
    try:
        return round(float(s) * mult, 4)
    except ValueError:
        return None


def ff_metric_for_title(title: str) -> Optional[str]:
    """Maps a ForexFactory US event title to the dashboard metric it forecasts."""
    t = title.lower().strip()
    if t == "unemployment rate":
        return "Unemployment Rate"
    if t == "unemployment claims":
        return "Initial Jobless Claims"
    if t == "non-farm employment change":  # excludes "ADP Non-Farm Employment Change"
        return "Nonfarm Payrolls"
    if t == "core cpi y/y":
        return "Core CPI (YoY)"
    if t == "cpi y/y":
        return "CPI (YoY)"
    if t == "ppi m/m":
        return "PPI (MoM)"
    if t == "ism manufacturing pmi":
        return "ISM Manufacturing PMI"
    if t in ("ism services pmi", "ism non-manufacturing pmi"):
        return "ISM Non-Manufacturing PMI"
    if t == "chicago pmi":
        return "Chicago PMI"
    # The dashboard's "Consumer Confidence" row is the UMich sentiment index (FRED UMCSENT),
    # so match the UoM release, not the Conference Board one.
    if t in ("prelim uom consumer sentiment", "revised uom consumer sentiment", "uom consumer sentiment"):
        return "Consumer Confidence"
    return None


def _fetch_ff_feed() -> Dict[str, Any]:
    """Downloads this week's feed and merges its US events into the persisted history."""
    with _lock:  # re-entrant: also held by _cached
        history: Dict[str, Any] = _load_json("ff_history.json", {})
        error = None
        try:
            events = _get(FF_FEED_URL).json()
            now = datetime.utcnow().isoformat() + "Z"
            for ev in events:
                if ev.get("country") != "USD":
                    continue
                metric = ff_metric_for_title(ev.get("title", ""))
                if not metric:
                    continue
                release = (ev.get("date") or "")[:10]
                key = f"{metric}|{release}"
                rec = history.get(key, {"first_seen": now})
                rec.update({
                    "metric": metric,
                    "title": ev.get("title"),
                    "release_datetime": ev.get("date"),
                    "release_date": release,
                    "forecast": parse_ff_value(ev.get("forecast")),
                    "previous": parse_ff_value(ev.get("previous")),
                    "last_seen": now,
                })
                # Keep the last non-empty forecast if FF blanks it after the release.
                if rec["forecast"] is None and history.get(key, {}).get("forecast") is not None:
                    rec["forecast"] = history[key]["forecast"]
                history[key] = rec
            _save_json("ff_history.json", history)
        except Exception as e:  # network, JSON or rate-limit failure: use stored history
            status = getattr(getattr(e, "response", None), "status_code", None)
            why = "rate-limited, try again in a few minutes" if status == 429 else e.__class__.__name__
            error = f"ForexFactory feed unavailable ({why}); showing saved forecasts"
        return {"history": history, "error": error}


def get_ff(force: bool = False) -> Dict[str, Any]:
    return _cached("ff", _fetch_ff_feed, force)


def _records_for(history: Dict[str, Any], metric: str) -> List[Dict[str, Any]]:
    return sorted((r for r in history.values() if r.get("metric") == metric),
                  key=lambda r: r.get("release_date", ""))


def consensus_from_history(history: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Dict[str, Any]]:
    """For each metric: the forecast for the next upcoming release, or else the most recent one."""
    out: Dict[str, Dict[str, Any]] = {}
    for metric in {r.get("metric") for r in history.values() if r.get("metric")}:
        recs = [r for r in _records_for(history, metric) if r.get("forecast") is not None]
        if not recs:
            continue
        upcoming = [r for r in recs if not _is_released(r, now)]
        rec = upcoming[0] if upcoming else recs[-1]
        out[metric] = {
            "value": rec["forecast"],
            "release_date": rec["release_date"],
            "released": _is_released(rec, now),
            "source": "ForexFactory",
        }
    return out


def latest_print_from_history(history: Dict[str, Any], metric: str) -> Optional[Dict[str, Any]]:
    """Latest known print = the 'previous' value of the most recent release seen in the feed."""
    recs = [r for r in _records_for(history, metric) if r.get("previous") is not None]
    if not recs:
        return None
    latest = recs[-1]
    prior = recs[-2]["previous"] if len(recs) >= 2 else None
    return {
        "value": latest["previous"],
        "previous_value": prior,
        "period": previous_print_period(metric, latest["release_date"]),
        "source": "ForexFactory (latest print)",
        "as_of": latest["release_date"],
    }


# --------------------------------------------------------------------------- ISM

def _html_to_text(raw: str) -> str:
    raw = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return re.sub(r"\s+", " ", text)


def latest_ism_links(index_html: str, today: Optional[date] = None) -> Dict[str, str]:
    """Picks the most recent month's report link for 'pmi' (manufacturing) and 'services'."""
    today = today or date.today()
    best: Dict[str, Tuple[int, str]] = {}
    for kind, month in re.findall(r'href="[^"]*/ism-pmi-reports/(pmi|services)/([a-z]+)/?"', index_html, flags=re.I):
        m = MONTH_NUM.get(month.lower())
        if not m:
            continue
        months_ago = (today.month - m) % 12 or 12  # a report is never for the current month
        kind = kind.lower()
        if kind not in best or months_ago < best[kind][0]:
            best[kind] = (months_ago, month.lower())
    return {k: f"{ISM_INDEX_URL}{k}/{v[1]}/" for k, v in best.items()}


def parse_ism_report(page_html: str, kind: str, today: Optional[date] = None) -> Dict[str, Any]:
    """Extracts the headline PMI, the report month/year and the prior month's figure."""
    text = _html_to_text(page_html)
    label = "Manufacturing" if kind == "pmi" else "Services"
    m = re.search(label + r" PMI\W*registered (\d{2}\.\d) percent", text)
    if not m:
        m = re.search(label + r" PMI\W*at (\d{2}\.\d)\s*%", text)
    if not m:
        raise ValueError(f"headline {label} PMI not found in ISM report")
    value = float(m.group(1))

    months_re = "|".join(MONTHS)
    # The prior month's figure is quoted in the sentence right after the headline.
    pm = re.search(r"(" + months_re + r")(?:’s|'s)? figure of (\d{2}\.\d) percent", text[m.end():m.end() + 400])
    previous = float(pm.group(2)) if pm else None

    period = None
    ym = re.search(r"(" + months_re + r") (20\d\d) ISM", text)
    if ym:
        period = f"{ym.group(1)[:3]} {ym.group(2)}"
    else:
        mm = re.search(r"percent in (" + months_re + r")", text)
        if mm:
            today = today or date.today()
            mnum = MONTH_NUM[mm.group(1).lower()]
            year = today.year if mnum < today.month else today.year - 1
            period = f"{mm.group(1)[:3]} {year}"
    return {"value": value, "previous_value": previous, "period": period}


def _fetch_ism() -> Dict[str, Any]:
    stored: Dict[str, Any] = _load_json("ism_latest.json", {})
    errors: List[str] = []
    try:
        links = latest_ism_links(_get_ism(ISM_INDEX_URL))
    except Exception as e:
        links = {}
        errors.append(f"ISM site unavailable ({e}); showing the last saved ISM values")
    for kind, metric in (("pmi", "ISM Manufacturing PMI"), ("services", "ISM Non-Manufacturing PMI")):
        url = links.get(kind)
        if not url:
            if links or not errors:
                errors.append(f"No {metric} report link found on ISM index")
            continue
        try:
            parsed = parse_ism_report(_get_ism(url), kind)
            stored[metric] = {**parsed, "source": "ISM Report On Business", "url": url,
                              "fetched_at": datetime.utcnow().isoformat() + "Z"}
        except Exception as e:
            errors.append(f"{metric} report unavailable ({e}); showing the last saved value")
    if stored:
        _save_json("ism_latest.json", stored)
    return {"values": stored, "errors": errors}


def get_ism(force: bool = False) -> Dict[str, Any]:
    return _cached("ism", _fetch_ism, force)


# --------------------------------------------------------------------------- Regional Fed

REGIONAL_FED_SERIES = {
    "GACDFSA066MSFRBPHI": "Philadelphia Fed",
    "GACDISA066MSFRBNY": "Empire State (NY Fed)",
    "BACTSAMFRBDAL": "Dallas Fed (Texas)",
}


def regional_fed_composite(fetch_series) -> Optional[Dict[str, Any]]:
    """Average of the regional Fed manufacturing general-activity diffusion indexes (0 = no change).
    `fetch_series(series_id)` returns a pandas Series; failures of individual surveys are skipped."""
    parts = []
    for sid, name in REGIONAL_FED_SERIES.items():
        try:
            s = fetch_series(sid)
            if len(s) == 0:
                continue
            parts.append({
                "series_id": sid, "name": name,
                "value": round(float(s.iloc[-1]), 1),
                "previous_value": round(float(s.iloc[-2]), 1) if len(s) >= 2 else None,
                "period": s.index[-1].strftime("%b %Y"),
            })
        except Exception:
            continue
    if not parts:
        return None
    latest_period = max(parts, key=lambda p: datetime.strptime(p["period"], "%b %Y"))["period"]
    avg = round(sum(p["value"] for p in parts) / len(parts), 1)
    prevs = [p["previous_value"] for p in parts if p["previous_value"] is not None]
    return {
        "value": avg,
        "previous_value": round(sum(prevs) / len(prevs), 1) if len(prevs) == len(parts) else None,
        "period": latest_period,
        "reading": "Expanding" if avg > 0 else "Contracting",
        "components": parts,
        "source": "FRED (regional Fed surveys)",
    }


# --------------------------------------------------------------------------- combined

def get_auto_data(force: bool = False) -> Dict[str, Any]:
    """Everything automatic in one call: PMI readings, consensus, and source status."""
    ff = get_ff(force)
    ism = get_ism(force)
    history = ff["history"]

    pmi: Dict[str, Dict[str, Any]] = {}
    for metric in PMI_METRICS:
        candidates = [c for c in (ism["values"].get(metric), latest_print_from_history(history, metric)) if c]
        if candidates:
            # Prefer the newest data month; on a tie the ISM release (listed first) wins.
            pmi[metric] = max(candidates, key=lambda c: _period_key(c.get("period")))

    errors = ([ff["error"]] if ff["error"] else []) + ism["errors"]
    return {
        "pmi": pmi,
        "consensus": consensus_from_history(history),
        "source_errors": errors,
    }
