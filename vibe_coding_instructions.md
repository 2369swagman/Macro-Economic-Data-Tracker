# Vibe Coding Protocol & Execution Guidelines

This document outlines the operational principles, architectural guidelines, and step-by-step instructions for building the **Live Macroeconomic Dashboard & Fed Policy Predictor**.

---

## 💡 Core Vibe-Coding Principles & Avoided Pitfalls
*(Inspired by modern AI engineering & production vibe coding best practices)*

1. **Schema-First Specification**:
   - Define exact API request/response Pydantic models before writing fetching logic.
   - Prevent runtime type mismatches between backend JSON responses and React component props.

2. **Decoupled Architecture & Layer Isolation**:
   - Keep Data Fetching (`services/fred_service.py`, `services/yfinance_service.py`), Business Logic Engine (`engine/fed_predictor.py`), and API Controllers (`main.py`) completely separate.
   - Allows clean unit testing, isolation of broken endpoints, and smooth fallback handling.

3. **Graceful External Dependency & Rate-Limit Management**:
   - Catch FRED/Yahoo Finance API failures, timeout errors, or missing dates cleanly.
   - Ensure indicator status calculations handle `None`/NaN values safely without crashing the server.

4. **Interactive Manual Override & State Persistence**:
   - Since ISM PMIs & Chicago PMI are proprietary on FRED, provide an interactive UI in the frontend allowing users to input/override official PMI values.
   - Store manual overrides in local storage / memory state so the dashboard recalculates scores & quadrants dynamically in real-time.

5. **Strict Threshold Boundary Handling**:
   - Explicitly handle edge cases and neutral range thresholds (e.g., Initial Jobless Claims: `< 250k` = Contractionary, `250k - 350k` = Neutral, `> 350k` = Expansionary).

---

## 🛠 Project Tech Stack

- **Backend Framework**: Python FastAPI (`uvicorn`, `pydantic`)
- **Data Integration**: `fredapi` (FRED API), `yfinance` (Yahoo Finance for ^VIX)
- **Frontend Framework**: React 18 with Vite
- **Styling**: Tailwind CSS v3/v4 + Lucide React Icons
- **State Management**: React State & LocalStorage persistence for user PMI overrides

---

## 🗺 Step-by-Step Implementation Roadmap

### Phase 1: Environment Setup & Data Contracts
- [ ] Create `requirements.txt` with locked dependencies (`fastapi`, `uvicorn`, `fredapi`, `yfinance`, `pandas`, `pydantic`).
- [ ] Define Pydantic models: `MacroIndicator`, `FedPolicyPrediction`, `MarketQuadrant`, `MarketHealthAlert`, `MacroDashboardResponse`.

### Phase 2: Backend Data Services & Scoring Engine
- [ ] Implement FRED Data Fetcher:
  - Unemployment Rate (`UNRATE`)
  - Initial Jobless Claims (`ICSA`)
  - Nonfarm Payrolls (`PAYEMS`)
  - CPI YoY (`CPIAUCSL`)
  - Core CPI YoY (`CPILFESL`)
  - Core PCE (`PCEPILFE`)
  - PPI MoM (`PPIACO`)
  - Federal Funds Rate (`FEDFUNDS`)
  - Fed Balance Sheet Total Assets (`WALCL`)
  - FRED Proxies & Override Defaults for PMIs (`UMCSENT` for Consumer Confidence, `BAMLH0A0HYM2` for High Yield Spreads).
- [ ] Implement Yahoo Finance Fetcher for VIX (`^VIX`).
- [ ] Implement `FedPolicyPredictor` Engine:
  - Apply exact scoring rules for Expansionary (-1), Neutral (0), Contractionary (+1).
  - Compute overall aggregate policy prediction (Expansionary, Neutral, or Contractionary).
- [ ] Implement `MarketQuadrantEngine`:
  - Calculate Interest Rate trend (High vs. Low based on FFR).
  - Calculate Balance Sheet Liquidity trend (Increasing vs. Decreasing).
  - Map to Quadrants A, B, C, D with corresponding rules, investment portion %, and SELL alert rules.
- [ ] Implement `MarketHealthCheckEngine`:
  - Flag VIX > 30 (High Fear) vs. Optimism.
  - Flag systemic imbalance (widening credit spreads `BAMLH0A0HYM2` or high CPI restricting Fed cuts).

### Phase 3: Fast API Endpoints & Overrides API
- [ ] Endpoint `/api/dashboard`: Fetch aggregate live dashboard payload.
- [ ] Endpoint `/api/override-pmi`: Save custom manual PMI values.

### Phase 4: Frontend Development (React + Tailwind)
- [ ] Initialize Vite + React frontend project.
- [ ] Configure Tailwind CSS & modern color system (Dark/Light high-contrast financial terminal design).
- [ ] Components:
  - **Fed Policy Banner**: Displays overall Fed prediction (Expansionary/Neutral/Contractionary) with dynamic status badge & summary score.
  - **Market Quadrant Card & Strategy**: Quadrant A/B/C/D 2x2 visual grid highlighting current active quadrant, investment allocation target, and prominent **SELL Alert Banner** when rate hike risk is detected.
  - **Market Health & Systemic Risk Alerts**: High VIX fear gauge and credit spread warning cards.
  - **Macro Indicators Live Table**: Clean, scannable table listing indicators, live values, period, status badge (Green/Gray/Red), and **Manual PMI Input Modal / Inline Editor**.

### Phase 5: Verification & End-to-End Testing
- [ ] Test API data fetching with FRED API key.
- [ ] Test scoring thresholds against edge cases.
- [ ] Test manual PMI input and real-time reactive re-calculation.
- [ ] Verify UI visual appeal and dynamic responsive layout.
