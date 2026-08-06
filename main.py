import os
import math
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
import pandas as pd
import requests
import xml.etree.ElementTree as ET
from fastapi import FastAPI, HTTPException, Query, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from fredapi import Fred
import yfinance as yf
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = FastAPI(
    title="Macroeconomic Dashboard & Fed Policy Predictor API",
    description="Backend API for tracking FRED & Yahoo Finance indicators, predicting Fed policy actions, and calculating market quadrant strategies.",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory storage for manual PMI overrides
PMI_OVERRIDES: Dict[str, Optional[float]] = {
    "ism_manufacturing": None,
    "ism_non_manufacturing": None,
    "chicago_pmi": None
}

PREVIOUS_OVERRIDES: Dict[str, Optional[float]] = {
    "ism_manufacturing": None,
    "ism_non_manufacturing": None,
    "chicago_pmi": None
}

EXPECTED_OVERRIDES: Dict[str, Optional[float]] = {
    "Unemployment Rate": None,
    "Initial Jobless Claims": None,
    "Nonfarm Payrolls": None,
    "CPI (YoY)": None,
    "Core CPI (YoY)": None,
    "PPI (MoM)": None,
    "ISM Manufacturing PMI": None,
    "ISM Non-Manufacturing PMI": None,
    "Chicago PMI": None,
    "Consumer Confidence": None
}

class OverridesRequest(BaseModel):
    ism_manufacturing: Optional[float] = Field(None, description="ISM Manufacturing PMI value")
    ism_non_manufacturing: Optional[float] = Field(None, description="ISM Non-Manufacturing PMI value")
    chicago_pmi: Optional[float] = Field(None, description="Chicago PMI value")
    expected_values: Optional[Dict[str, Optional[float]]] = Field(None, description="Expected/Consensus values for indicators")

# Helper to fetch Fred client
def get_fred_client(api_key: Optional[str] = None) -> Fred:
    key = api_key or os.getenv("FRED_API_KEY")
    if not key:
        raise HTTPException(
            status_code=400,
            detail="FRED_API_KEY is missing. Please set FRED_API_KEY environment variable or pass ?fred_api_key=YOUR_KEY in the query parameter."
        )
    return Fred(api_key=key)

# Helper to fetch latest series value and history safely
def fetch_fred_series(fred: Fred, series_id: str, limit_months: int = 24) -> pd.Series:
    try:
        series = fred.get_series(series_id)
        series = series.dropna()
        return series
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch FRED series '{series_id}': {str(e)}"
        )

# Helper to fetch VIX via yfinance
def fetch_vix_data() -> Dict[str, Any]:
    try:
        ticker = yf.Ticker("^VIX")
        hist = ticker.history(period="5d")
        if hist.empty:
            return {"latest_vix": 18.5, "status": "Optimism (Low Fear)", "alert": False}
        latest_val = float(hist["Close"].iloc[-1])
        alert = latest_val > 30.0
        return {
            "latest_vix": round(latest_val, 2),
            "status": "High Fear Alert" if alert else "Optimism / Low Fear",
            "alert": alert
        }
    except Exception as e:
        return {
            "latest_vix": 18.5,
            "error": str(e),
            "status": "Optimism (Low Fear)",
            "alert": False
        }

# Categorize individual metrics
def evaluate_metric(category: str, metric_name: str, value: Optional[float], observation_period: str = "", previous_value: Optional[float] = None) -> Dict[str, Any]:
    # Returns score: -1 = Expansionary, 0 = Neutral, +1 = Contractionary
    score = 0
    status = "Pending Input" if value is None else "Neutral"
    threshold_info = ""
    
    if metric_name == "Unemployment Rate":
        threshold_info = "> 5.5% (Exp), 4.0-5.5% (Neu), < 4.0% (Con)"
        if value is not None:
            if value > 5.5:
                score, status = -1, "Expansionary"
            elif 4.0 <= value <= 5.5:
                score, status = 0, "Neutral"
            else:
                score, status = 1, "Contractionary"
            
    elif metric_name == "Initial Jobless Claims":
        threshold_info = "> 350k (Exp), 250-350k (Neu), < 250k (Con)"
        if value is not None:
            if value > 350000:
                score, status = -1, "Expansionary"
            elif 250000 <= value <= 350000:
                score, status = 0, "Neutral"
            else:
                score, status = 1, "Contractionary"
            
    elif metric_name == "Nonfarm Payrolls":
        threshold_info = "< 50k (Exp), 50-250k (Neu), > 250k (Con)"
        if value is not None:
            if value < 50000:
                score, status = -1, "Expansionary"
            elif 50000 <= value <= 250000:
                score, status = 0, "Neutral"
            else:
                score, status = 1, "Contractionary"
            
    elif metric_name in ["CPI (YoY)", "Core CPI (YoY)"]:
        threshold_info = "< 2.0% (Exp), ~2.0% (Neu), > 2.0% (Con)"
        if value is not None:
            if value < 2.0:
                score, status = -1, "Expansionary"
            elif abs(value - 2.0) < 0.05:
                score, status = 0, "Neutral"
            else:
                score, status = 1, "Contractionary"
            
    elif metric_name == "PPI (MoM)":
        threshold_info = "< 0.0% (Exp), 0.0-0.2% (Neu), > 0.2% (Con)"
        if value is not None:
            if value < 0.0:
                score, status = -1, "Expansionary"
            elif 0.0 <= value <= 0.2:
                score, status = 0, "Neutral"
            else:
                score, status = 1, "Contractionary"
            
    elif metric_name in ["ISM Manufacturing PMI", "ISM Non-Manufacturing PMI", "Chicago PMI"]:
        threshold_info = "< 50.0 (Exp), 50.0-55.0 (Neu), > 55.0 (Con)"
        if value is not None:
            if value < 50.0:
                score, status = -1, "Expansionary"
            elif 50.0 <= value <= 55.0:
                score, status = 0, "Neutral"
            else:
                score, status = 1, "Contractionary"
            
    elif metric_name == "Consumer Confidence":
        threshold_info = "< 100.0 (Exp), 100-120 (Neu), > 120 (Con)"
        if value is not None:
            if value < 100.0:
                score, status = -1, "Expansionary"
            elif 100.0 <= value <= 120.0:
                score, status = 0, "Neutral"
            else:
                score, status = 1, "Contractionary"
            
    return {
        "category": category,
        "metric": metric_name,
        "value": value,
        "previous_value": previous_value,
        "observation_period": observation_period,
        "expected_value": EXPECTED_OVERRIDES.get(metric_name),
        "score": score,
        "status": status,
        "threshold_info": threshold_info
    }

# Compute Fed Policy Prediction based on aggregate scores
def predict_fed_policy(evaluations: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_score = sum(e["score"] for e in evaluations)
    exp_count = sum(1 for e in evaluations if e["status"] == "Expansionary")
    neu_count = sum(1 for e in evaluations if e["status"] == "Neutral")
    con_count = sum(1 for e in evaluations if e["status"] == "Contractionary")
    
    if total_score <= -2:
        action = "Expansionary"
        desc = "The Federal Reserve is likely to CUT interest rates and/or initiate Quantitative Easing (QE) to stimulate economic activity."
        badge_color = "green"
    elif total_score >= 2:
        action = "Contractionary"
        desc = "The Federal Reserve is likely to HIKE interest rates and/or execute Quantitative Tightening (QT) to combat inflationary pressure."
        badge_color = "red"
    else:
        action = "Neutral"
        desc = "The Federal Reserve is expected to HOLD interest rates steady (Do Nothing) and maintain a pause."
        badge_color = "gray"
        
    return {
        "overall_action": action,
        "aggregate_score": total_score,
        "description": desc,
        "badge_color": badge_color,
        "breakdown": {
            "expansionary_indicators": exp_count,
            "neutral_indicators": neu_count,
            "contractionary_indicators": con_count,
            "total_indicators": len(evaluations)
        }
    }

# Calculate Market Quadrant (Step 3)
def calculate_market_quadrant(val_ffr: float, ffr_trend: str, walcl_latest: float, walcl_change_pct: float, rate_hike_risk: bool) -> Dict[str, Any]:
    # X-Axis: Interest Rates (Low vs High)
    high_rates = val_ffr >= 3.5 or ffr_trend == "Rising"
    x_label = "High Interest Rates" if high_rates else "Low Interest Rates"
    
    # Y-Axis: Balance Sheet Liquidity (Increasing vs Decreasing)
    high_liquidity = walcl_change_pct > 0
    y_label = "High Liquidity (Increasing Balance Sheet)" if high_liquidity else "Low Liquidity (Decreasing Balance Sheet)"
    
    # Map Quadrants
    if high_liquidity and not high_rates:
        quadrant = "Quadrant A"
        title = "High Liquidity, Low Rates"
        borrow_difficulty = "Extremely easy to borrow money."
        focus = "Focus on rev growth, profitability doesn't matter."
        allocation = "100%"
    elif high_liquidity and high_rates:
        quadrant = "Quadrant B"
        title = "High Liquidity, High Rates"
        borrow_difficulty = "Easy liquidity environment."
        focus = "Looking for growth & profitability, rare so market look for few stocks to move."
        allocation = "0 - 50%"
    elif not high_liquidity and not high_rates:
        quadrant = "Quadrant C"
        title = "Low Liquidity, Low Rates"
        borrow_difficulty = "Tightening liquidity conditions."
        focus = "Looking for growth & profitability, rare so market look for few stocks to move."
        allocation = "0 - 50%"
    else: # Low Liquidity, High Rates
        quadrant = "Quadrant D"
        title = "Low Liquidity, High Rates"
        borrow_difficulty = "Not easy to borrow money."
        focus = "High profitability margins, traditional sectors (pharm, manufacturing, fb), PE ratio look for high margins but low valuation."
        allocation = "0 - 20%"

    # CRITICAL RULE: Potential Interest Rate Hike Alert
    sell_alert = None
    if rate_hike_risk:
        sell_alert = {
            "triggered": True,
            "level": "CRITICAL",
            "message": "POTENTIAL INTEREST RATE HIKE ALERT: Market signals indicate potential rate hikes ahead. CRITICAL RULE: Alert user to SELL regardless of gain!"
        }
    else:
        sell_alert = {
            "triggered": False,
            "level": "NORMAL",
            "message": "No immediate rate hike shock detected."
        }

    return {
        "current_quadrant": quadrant,
        "title": title,
        "x_axis": x_label,
        "y_axis": y_label,
        "borrow_environment": borrow_difficulty,
        "strategic_focus": focus,
        "recommended_investment_portion": allocation,
        "sell_alert": sell_alert,
        "val_ffr": val_ffr,
        "walcl_latest": walcl_latest,
        "walcl_change_pct": round(walcl_change_pct, 2)
    }

@app.post("/api/roll-period", summary="Roll Over Manual Period")
def roll_period():
    """Moves current PMIs to previous PMIs, and clears current PMIs and Consensus values."""
    for key in PMI_OVERRIDES:
        PREVIOUS_OVERRIDES[key] = PMI_OVERRIDES[key]
        PMI_OVERRIDES[key] = None
        
    for key in EXPECTED_OVERRIDES:
        EXPECTED_OVERRIDES[key] = None
        
    return {
        "message": "Period rolled successfully.",
        "current_pmi_values": PMI_OVERRIDES,
        "previous_pmi_values": PREVIOUS_OVERRIDES,
        "current_expected_values": EXPECTED_OVERRIDES
    }

# Endpoint to update manual overrides
@app.post("/api/overrides", summary="Update Manual Values & Expectations")
def update_overrides(payload: OverridesRequest):
    """Allows manual override of proprietary PMIs and expected consensus values."""
    if payload.ism_manufacturing is not None:
        PMI_OVERRIDES["ism_manufacturing"] = payload.ism_manufacturing
    if payload.ism_non_manufacturing is not None:
        PMI_OVERRIDES["ism_non_manufacturing"] = payload.ism_non_manufacturing
    if payload.chicago_pmi is not None:
        PMI_OVERRIDES["chicago_pmi"] = payload.chicago_pmi
        
    if payload.expected_values:
        for k, v in payload.expected_values.items():
            if k in EXPECTED_OVERRIDES:
                EXPECTED_OVERRIDES[k] = v
        
    return {
        "message": "Values updated successfully.",
        "current_pmi_values": PMI_OVERRIDES,
        "current_expected_values": EXPECTED_OVERRIDES
    }

@app.get("/api/fetch-consensus", summary="Fetch Expected/Consensus Data Automatically")
def fetch_consensus_data():
    """Scrapes ForexFactory weekly calendar and automatically matches expected consensus data."""
    try:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        
        root = ET.fromstring(resp.content)
        
        def parse_val(s: str) -> Optional[float]:
            if not s: return None
            s = s.strip().upper().replace(',', '')
            mult = 1
            if s.endswith('%'): s = s[:-1]
            elif s.endswith('K'): 
                s = s[:-1]
                mult = 1000
            elif s.endswith('M'):
                s = s[:-1]
                mult = 1000000
            try: return float(s) * mult
            except ValueError: return None
            
        found_updates = {}
        
        for event in root.findall('event'):
            country = event.find('country').text if event.find('country') is not None else ""
            if country != "USD":
                continue
                
            title = event.find('title').text if event.find('title') is not None else ""
            forecast_node = event.find('forecast')
            forecast_str = forecast_node.text if forecast_node is not None else ""
            val = parse_val(forecast_str)
            
            if val is None:
                continue
                
            title_lower = title.lower()
            
            # Map events to our metrics
            if "unemployment rate" in title_lower:
                EXPECTED_OVERRIDES["Unemployment Rate"] = val
                found_updates["Unemployment Rate"] = val
            elif "unemployment claims" in title_lower:
                EXPECTED_OVERRIDES["Initial Jobless Claims"] = val
                found_updates["Initial Jobless Claims"] = val
            elif "non-farm employment change" in title_lower:
                EXPECTED_OVERRIDES["Nonfarm Payrolls"] = val
                found_updates["Nonfarm Payrolls"] = val
            elif "cpi y/y" in title_lower:
                EXPECTED_OVERRIDES["CPI (YoY)"] = val
                found_updates["CPI (YoY)"] = val
            elif "core cpi y/y" in title_lower:
                EXPECTED_OVERRIDES["Core CPI (YoY)"] = val
                found_updates["Core CPI (YoY)"] = val
            elif "ppi m/m" in title_lower and "core" not in title_lower:
                EXPECTED_OVERRIDES["PPI (MoM)"] = val
                found_updates["PPI (MoM)"] = val
            elif "ism manufacturing pmi" in title_lower:
                EXPECTED_OVERRIDES["ISM Manufacturing PMI"] = val
                found_updates["ISM Manufacturing PMI"] = val
            elif "ism services pmi" in title_lower or "ism non-manufacturing pmi" in title_lower:
                EXPECTED_OVERRIDES["ISM Non-Manufacturing PMI"] = val
                found_updates["ISM Non-Manufacturing PMI"] = val
            elif "chicago pmi" in title_lower:
                EXPECTED_OVERRIDES["Chicago PMI"] = val
                found_updates["Chicago PMI"] = val
            elif "cb consumer confidence" in title_lower:
                EXPECTED_OVERRIDES["Consumer Confidence"] = val
                found_updates["Consumer Confidence"] = val
                
        return {
            "message": f"Successfully pulled {len(found_updates)} consensus estimates for this week.",
            "updates_found": found_updates,
            "current_expected_values": EXPECTED_OVERRIDES
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch consensus data: {str(e)}")

# Endpoint for raw data display
@app.get("/api/raw-data", summary="Fetch Raw Macroeconomic & Market Data")
def get_raw_data(fred_api_key: Optional[str] = Query(None, description="Optional FRED API Key")):
    """Pulls and returns the raw recent data series directly from FRED API and Yahoo Finance."""
    fred = get_fred_client(fred_api_key)
    
    raw_results = {}
    fred_series_map = {
        "UNRATE": "Unemployment Rate (%)",
        "ICSA": "Initial Jobless Claims (Weekly)",
        "PAYEMS": "Nonfarm Payrolls (Thousands)",
        "CPIAUCSL": "Consumer Price Index for All Urban Consumers",
        "CPILFESL": "Core CPI (Ex Food & Energy)",
        "PCEPILFE": "Core PCE Index",
        "PPIACO": "Producer Price Index (All Commodities)",
        "FEDFUNDS": "Federal Funds Effective Rate (%)",
        "WALCL": "Fed Assets Total (Millions USD)",
        "BAMLH0A0HYM2": "ICE BofA US High Yield Option-Adjusted Spread (%)",
        "UMCSENT": "University of Michigan Consumer Sentiment Index"
    }
    
    for series_id, name in fred_series_map.items():
        series = fetch_fred_series(fred, series_id, limit_months=12)
        latest_date = str(series.index[-1].date())
        latest_val = float(series.iloc[-1])
        prev_val = float(series.iloc[-2]) if len(series) > 1 else latest_val
        
        raw_results[series_id] = {
            "name": name,
            "latest_date": latest_date,
            "latest_value": latest_val,
            "previous_value": prev_val,
            "recent_history_tail": [
                {"date": str(idx.date()), "val": float(val)}
                for idx, val in zip(series.index[-6:], series.values[-6:])
            ]
        }
        
    # Add VIX raw data
    vix_data = fetch_vix_data()
    raw_results["VIX"] = vix_data
    raw_results["PMI_OVERRIDES"] = PMI_OVERRIDES
    
    return raw_results

# Main evaluated dashboard endpoint
@app.get("/api/dashboard", summary="Full Macroeconomic Evaluated Dashboard")
def get_dashboard(fred_api_key: Optional[str] = Query(None, description="Optional FRED API Key")):
    """
    Main API endpoint evaluating all macro indicators against strict thresholds,
    predicting Fed Policy Action, determining Market Quadrant, and running Health Checks.
    """
    fred = get_fred_client(fred_api_key)
    
    # 1. Fetch FRED Series
    s_unrate = fetch_fred_series(fred, "UNRATE")
    s_icsa = fetch_fred_series(fred, "ICSA")
    s_payems = fetch_fred_series(fred, "PAYEMS")
    s_cpi = fetch_fred_series(fred, "CPIAUCSL")
    s_core_cpi = fetch_fred_series(fred, "CPILFESL")
    s_core_pce = fetch_fred_series(fred, "PCEPILFE")
    s_ppi = fetch_fred_series(fred, "PPIACO")
    s_ffr = fetch_fred_series(fred, "FEDFUNDS")
    s_walcl = fetch_fred_series(fred, "WALCL")
    s_spread = fetch_fred_series(fred, "BAMLH0A0HYM2")
    s_sentiment = fetch_fred_series(fred, "UMCSENT")
    
    # 2. Extract values & compute growth rates
    # Unemployment Rate (%)
    val_unrate = float(s_unrate.iloc[-1])
    
    # Initial Jobless Claims (actual headcount)
    val_icsa = float(s_icsa.iloc[-1])
    
    # Nonfarm Payrolls (Monthly Change in level, units = Thousands -> multiply by 1000)
    payems_diff_k = float(s_payems.iloc[-1] - s_payems.iloc[-2])
    val_payems_change = payems_diff_k * 1000 # e.g. 175k
    
    # CPI YoY (% change vs 12 months ago)
    cpi_yoy = ((s_cpi.iloc[-1] - s_cpi.iloc[-13]) / s_cpi.iloc[-13]) * 100 if len(s_cpi) >= 13 else 2.5
    
    # Core CPI YoY (% change vs 12 months ago)
    core_cpi_yoy = ((s_core_cpi.iloc[-1] - s_core_cpi.iloc[-13]) / s_core_cpi.iloc[-13]) * 100 if len(s_core_cpi) >= 13 else 2.6
    
    # Core PCE YoY
    core_pce_yoy = ((s_core_pce.iloc[-1] - s_core_pce.iloc[-13]) / s_core_pce.iloc[-13]) * 100 if len(s_core_pce) >= 13 else 2.4
    
    # PPI MoM (% change vs 1 month ago)
    ppi_mom = ((s_ppi.iloc[-1] - s_ppi.iloc[-2]) / s_ppi.iloc[-2]) * 100 if len(s_ppi) >= 2 else 0.1
    
    # Consumer Confidence (Using UMich Sentiment Index)
    val_sentiment = float(s_sentiment.iloc[-1])
    
    # PMIs (From manual overrides / defaults)
    val_ism_mfg = PMI_OVERRIDES["ism_manufacturing"]
    val_ism_non_mfg = PMI_OVERRIDES["ism_non_manufacturing"]
    val_chicago = PMI_OVERRIDES["chicago_pmi"]
    
    # 3. Evaluate each metric against strict step-2 thresholds
    
    # Calculate previous YoY and MoM values
    prev_cpi_yoy = ((s_cpi.iloc[-2] - s_cpi.iloc[-14]) / s_cpi.iloc[-14]) * 100 if len(s_cpi) >= 14 else None
    prev_core_cpi_yoy = ((s_core_cpi.iloc[-2] - s_core_cpi.iloc[-14]) / s_core_cpi.iloc[-14]) * 100 if len(s_core_cpi) >= 14 else None
    prev_core_pce_yoy = ((s_core_pce.iloc[-2] - s_core_pce.iloc[-14]) / s_core_pce.iloc[-14]) * 100 if len(s_core_pce) >= 14 else None
    prev_ppi_mom = ((s_ppi.iloc[-2] - s_ppi.iloc[-3]) / s_ppi.iloc[-3]) * 100 if len(s_ppi) >= 3 else None
    prev_payems_change = (s_payems.iloc[-2] - s_payems.iloc[-3]) * 1000 if len(s_payems) >= 3 else None

    evaluations = [
        evaluate_metric("Job Market", "Unemployment Rate", round(val_unrate, 2), s_unrate.index[-1].strftime('%b %Y'), round(s_unrate.iloc[-2], 2) if len(s_unrate) >= 2 else None),
        evaluate_metric("Job Market", "Initial Jobless Claims", round(val_icsa, 0), s_icsa.index[-1].strftime('Week of %b %d'), round(s_icsa.iloc[-2], 0) if len(s_icsa) >= 2 else None),
        evaluate_metric("Job Market", "Nonfarm Payrolls", round(val_payems_change, 0), s_payems.index[-1].strftime('%b %Y'), round(prev_payems_change, 0) if prev_payems_change is not None else None),
        evaluate_metric("Inflation", "CPI (YoY)", round(cpi_yoy, 2), s_cpi.index[-1].strftime('%b %Y'), round(prev_cpi_yoy, 2) if prev_cpi_yoy is not None else None),
        evaluate_metric("Inflation", "Core CPI (YoY)", round(core_cpi_yoy, 2), s_core_cpi.index[-1].strftime('%b %Y'), round(prev_core_cpi_yoy, 2) if prev_core_cpi_yoy is not None else None),
        evaluate_metric("Inflation", "PPI (MoM)", round(ppi_mom, 2), s_ppi.index[-1].strftime('%b %Y'), round(prev_ppi_mom, 2) if prev_ppi_mom is not None else None),
        evaluate_metric("Economic Activity", "ISM Manufacturing PMI", round(val_ism_mfg, 1) if val_ism_mfg is not None else None, "Current", PREVIOUS_OVERRIDES["ism_manufacturing"]),
        evaluate_metric("Economic Activity", "ISM Non-Manufacturing PMI", round(val_ism_non_mfg, 1) if val_ism_non_mfg is not None else None, "Current", PREVIOUS_OVERRIDES["ism_non_manufacturing"]),
        evaluate_metric("Economic Activity", "Chicago PMI", round(val_chicago, 1) if val_chicago is not None else None, "Current", PREVIOUS_OVERRIDES["chicago_pmi"]),
        evaluate_metric("Economic Activity", "Consumer Confidence", round(val_sentiment, 1), s_sentiment.index[-1].strftime('%b %Y'), round(s_sentiment.iloc[-2], 1) if len(s_sentiment) >= 2 else None)
    ]
    
    # 4. Fed Policy Action Prediction
    fed_prediction = predict_fed_policy(evaluations)
    
    # 5. Market Quadrant Logic (Step 3)
    val_ffr = float(s_ffr.iloc[-1])
    ffr_3m_ago = float(s_ffr.iloc[-4]) if len(s_ffr) >= 4 else val_ffr
    ffr_trend = "Rising" if val_ffr > ffr_3m_ago else ("Falling" if val_ffr < ffr_3m_ago else "Flat")
    
    # Balance sheet 4-week % change
    walcl_latest = float(s_walcl.iloc[-1])
    walcl_4w_ago = float(s_walcl.iloc[-5]) if len(s_walcl) >= 5 else walcl_latest
    walcl_change_pct = ((walcl_latest - walcl_4w_ago) / walcl_4w_ago) * 100
    
    rate_hike_risk = fed_prediction["overall_action"] == "Contractionary" or (cpi_yoy > 3.0 and ffr_trend == "Rising")
    market_quadrant = calculate_market_quadrant(val_ffr, ffr_trend, walcl_latest, walcl_change_pct, rate_hike_risk)
    
    # 6. Market Timing & Health Checks (Step 4)
    vix_info = fetch_vix_data()
    val_credit_spread = float(s_spread.iloc[-1])
    spread_prev = float(s_spread.iloc[-2]) if len(s_spread) >= 2 else val_credit_spread
    credit_spread_widening = val_credit_spread > spread_prev + 0.1 or val_credit_spread > 4.5
    
    high_inflation_barrier = cpi_yoy > 3.0
    
    health_checks = {
        "vix": vix_info,
        "credit_spread": {
            "current_spread_pct": round(val_credit_spread, 2),
            "widening": credit_spread_widening,
            "status": "Systemic Warning: Spreads Widening" if credit_spread_widening else "Credit Spreads Stable"
        },
        "systemic_imbalance_warnings": [
            *(["ALERT: Credit Spreads are widening rapidly (High Yield risk increasing)."] if credit_spread_widening else []),
            *(["WARNING: CPI Inflation (>3.0%) is too high to allow Fed intervention/rate cuts."] if high_inflation_barrier else []),
            *(["ALERT: VIX is above 30 (High Market Fear)."] if vix_info["alert"] else [])
        ]
    }
    
    return {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "fed_policy_prediction": fed_prediction,
        "market_quadrant": market_quadrant,
        "market_health_checks": health_checks,
        "macro_indicators": evaluations,
        "raw_series_snapshot": {
            "ffr_current": round(val_ffr, 2),
            "walcl_total_millions": round(walcl_latest, 0),
            "core_pce_yoy": round(core_pce_yoy, 2),
            "vix": vix_info["latest_vix"]
        }
    }

# Friendly Root Endpoint displaying raw JSON & HTML browser dashboard view
@app.get("/", response_class=HTMLResponse, summary="Backend Raw Data Display")
def root_view():
    """Generates an HTML browser dashboard displaying the raw fetched data and backend API endpoints."""
    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Macroeconomic Dashboard - Raw Data & API Explorer</title>
        <style>
            body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 24px; }}
            h1 {{ color: #38bdf8; font-size: 24px; border-bottom: 2px solid #334155; padding-bottom: 12px; }}
            .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 20px; margin-bottom: 20px; }}
            .btn {{ background: #0284c7; color: white; border: none; padding: 8px 16px; border-radius: 6px; text-decoration: none; display: inline-block; font-weight: bold; cursor: pointer; }}
            .btn:hover {{ background: #0369a1; }}
            pre {{ background: #090d16; color: #a5f3fc; padding: 16px; border-radius: 6px; overflow-x: auto; font-size: 13px; }}
            code {{ color: #f43f5e; }}
        </style>
    </head>
    <body>
        <h1>📊 Macroeconomic Dashboard & Fed Policy Predictor - Backend Data Display</h1>
        
        <div class="card">
            <h3>⚡ Live Backend API Endpoints</h3>
            <p>Use these endpoints to view raw pulled data or complete evaluated dashboard JSON:</p>
            <ul>
                <li><a href="/api/raw-data" target="_blank" class="btn">View Raw Data Payload (/api/raw-data)</a></li>
                <li style="margin-top: 10px;"><a href="/api/dashboard" target="_blank" class="btn" style="background:#10b981;">View Full Evaluated Dashboard (/api/dashboard)</a></li>
                <li style="margin-top: 10px;"><a href="/docs" target="_blank" class="btn" style="background:#8b5cf6;">Swagger Interactive OpenAPI Specs (/docs)</a></li>
            </ul>
        </div>
        
        <div class="card">
            <h3>🔑 API Key & Setup Instructions</h3>
            <p>Make sure your <code>FRED_API_KEY</code> environment variable is set or pass it via <code>?fred_api_key=YOUR_KEY</code> in the API request.</p>
        </div>
    </body>
    </html>
    """
