import { useEffect, useState } from 'react';
import { fetchDashboard, refreshAutoData, loadInputs, saveInputs, emptyInputs } from './api';
import type { ManualInputs, PmiValues } from './api';
import { AlertCircle, CheckCircle, Clock, Save, TrendingUp, TrendingDown, Minus, RefreshCw, RotateCcw } from 'lucide-react';
import clsx from 'clsx';
import GrowthYieldMatrix from './GrowthYieldMatrix';
import { twMerge } from 'tailwind-merge';

const PMI_FIELDS: Record<string, keyof PmiValues> = {
  "ISM Manufacturing PMI": "ism_manufacturing",
  "ISM Non-Manufacturing PMI": "ism_non_manufacturing",
  "Chicago PMI": "chicago_pmi",
};

const fmtDate = (iso?: string | null) =>
  iso ? new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : '';

const fmtNum = (v: number | null | undefined) =>
  v === null || v === undefined ? '' : Math.abs(v) >= 1000 ? v.toLocaleString() : String(v);

function cn(...inputs: (string | undefined | null | false)[]) {
  return twMerge(clsx(inputs));
}

const QUADRANTS = [
  { 
    id: 'Quadrant A', 
    label: 'A', 
    color: 'text-fuchsia-500', 
    title: 'Most Liquid', 
    liquidity: 'High', 
    rates: 'Low', 
    focus: "Focus on rev growth, profitability doesn't matter.", 
    allocation: '100%' 
  },
  { 
    id: 'Quadrant B', 
    label: 'B', 
    color: 'text-orange-400', 
    title: 'In Between', 
    liquidity: 'High', 
    rates: 'High', 
    focus: 'Looking for growth & profitability, rare so market look for few stocks to move.', 
    allocation: '0 - 50%' 
  },
  { 
    id: 'Quadrant C', 
    label: 'C', 
    color: 'text-orange-400', 
    title: 'In Between', 
    liquidity: 'Low', 
    rates: 'Low', 
    focus: 'Looking for growth & profitability, rare so market look for few stocks to move.', 
    allocation: '0 - 50%' 
  },
  { 
    id: 'Quadrant D', 
    label: 'D', 
    color: 'text-emerald-600', 
    title: 'Least Liquid', 
    liquidity: 'Low', 
    rates: 'High', 
    focus: 'High profitability margins, traditional sectors (pharm, manufacturing, fb), PE ratio look for high margins but low valuation.', 
    allocation: '0 - 20%' 
  }
];

export default function App() {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Editable state
  const [editingExpected, setEditingExpected] = useState<Record<string, string>>({});
  const [editingPmi, setEditingPmi] = useState<Record<string, string>>({});
  
  // PMIs and consensus are automatic; manual overrides live in this browser (localStorage) and are sent with each request
  const [inputs, setInputs] = useState<ManualInputs>(() => loadInputs());

  const loadData = async (current: ManualInputs = inputs) => {
    try {
      setLoading(true);
      const dashboard = await fetchDashboard(current);
      setData(dashboard);
      setError(null);
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || 'Failed to fetch dashboard data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const applyInputs = async (next: ManualInputs) => {
    setInputs(next);
    saveInputs(next);
    setEditingExpected({});
    setEditingPmi({});
    await loadData(next);
  };

  const handleSaveOverrides = async () => {
    const next: ManualInputs = {
      ...inputs,
      pmi: { ...inputs.pmi },
      expected_values: { ...inputs.expected_values },
    };
    Object.entries(editingPmi).forEach(([metric, raw]) => {
      const field = PMI_FIELDS[metric];
      if (field) next.pmi[field] = raw === "" ? null : parseFloat(raw);
    });
    Object.entries(editingExpected).forEach(([metric, raw]) => {
      next.expected_values[metric] = raw === "" ? null : parseFloat(raw);
    });
    await applyInputs(next);
  };

  const handleClearOverrides = async () => {
    if (!confirm("Clear all manual overrides and use the automatic PMI and consensus values?")) return;
    await applyInputs(emptyInputs());
  };

  const handleRefresh = async () => {
    try {
      setLoading(true);
      await refreshAutoData();
    } catch {
      // Source problems are reported in the dashboard itself; still reload it.
    }
    await loadData();
  };

  const hasOverrides =
    Object.values(inputs.pmi).some((v) => v !== null) ||
    Object.values(inputs.previous_pmi).some((v) => v !== null) ||
    Object.values(inputs.expected_values).some((v) => v !== null && v !== undefined);

  if (loading && !data) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-slate-900"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-red-500">
        <div className="bg-red-50 p-6 rounded-lg border border-red-200">
          <AlertCircle className="w-8 h-8 mb-2 mx-auto" />
          <h2 className="text-lg font-bold">Error Loading Dashboard</h2>
          <p>{error}</p>
        </div>
      </div>
    );
  }

  const { fed_policy_prediction, market_quadrant, market_health_checks, macro_indicators } = data;
  const regional = data.regional_fed_composite;
  const sourceErrors: string[] = data.data_source_errors || [];

  return (
    <div className="min-h-screen bg-slate-50 p-6 md:p-12 font-sans text-slate-900">
      <div className="max-w-7xl mx-auto space-y-8">
        
        {/* Header */}
        <header className="flex justify-between items-end border-b border-slate-200 pb-4">
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-slate-900">Macroeconomic Dashboard</h1>
            <p className="text-slate-500 mt-1">Live data & Fed policy prediction</p>
          </div>
          <div className="text-right text-sm text-slate-400">
            Last updated: {new Date(data.timestamp).toLocaleString()}
          </div>
        </header>

        {/* Fed Policy Banner */}
        <section className={cn(
          "p-6 rounded-xl border shadow-sm flex items-start gap-6",
          fed_policy_prediction.overall_action === "Contractionary" ? "bg-red-50 border-red-200" :
          fed_policy_prediction.overall_action === "Expansionary" ? "bg-green-50 border-green-200" :
          "bg-white border-slate-200"
        )}>
          <div className={cn(
            "p-4 rounded-full",
            fed_policy_prediction.overall_action === "Contractionary" ? "bg-red-100 text-red-600" :
            fed_policy_prediction.overall_action === "Expansionary" ? "bg-green-100 text-green-600" :
            "bg-slate-100 text-slate-600"
          )}>
            {fed_policy_prediction.overall_action === "Contractionary" ? <TrendingUp size={32} /> :
             fed_policy_prediction.overall_action === "Expansionary" ? <TrendingDown size={32} /> :
             <Minus size={32} />}
          </div>
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-500">Predicted Fed Action</h2>
            <div className="text-3xl font-black mt-1 mb-2">
              {fed_policy_prediction.overall_action}
            </div>
            <p className="text-slate-700 max-w-3xl">{fed_policy_prediction.description}</p>
          </div>
        </section>

        {/* Market Health Banner */}
        <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
          <h2 className="text-lg font-bold mb-4">Market Health</h2>
          <div className="grid md:grid-cols-3 gap-6">
            <div className="flex items-center justify-between p-4 rounded-lg border border-slate-100 bg-slate-50">
              <div>
                <div className="font-semibold text-sm">VIX (Volatility)</div>
                <div className="text-xs text-slate-500 mt-1">{market_health_checks.vix.status}</div>
              </div>
              <div className={cn("text-2xl font-bold", market_health_checks.vix.alert ? "text-red-500" : "text-green-500")}>
                {market_health_checks.vix.latest_vix ?? "N/A"}
              </div>
            </div>
            
            <div className="flex items-center justify-between p-4 rounded-lg border border-slate-100 bg-slate-50">
              <div>
                <div className="font-semibold text-sm">Credit Spreads</div>
                <div className="text-xs text-slate-500 mt-1">{market_health_checks.credit_spread.status}</div>
              </div>
              <div className={cn("text-2xl font-bold", market_health_checks.credit_spread.widening ? "text-red-500" : "text-green-500")}>
                {market_health_checks.credit_spread.current_spread_pct}%
              </div>
            </div>

            <div className="flex flex-col justify-center">
              {market_health_checks.systemic_imbalance_warnings.length > 0 ? (
                <div className="space-y-2">
                  <div className="text-xs font-bold uppercase text-red-500">Systemic Warnings</div>
                  {market_health_checks.systemic_imbalance_warnings.map((warn: string, i: number) => (
                    <div key={i} className="text-xs p-2 bg-red-50 text-red-700 border border-red-100 rounded flex items-start gap-2">
                      <AlertCircle className="w-4 h-4 flex-shrink-0" />
                      {warn}
                    </div>
                  ))}
                </div>
              ) : (
                <div className="flex items-center gap-2 text-green-600 font-bold p-4 bg-green-50 rounded-lg border border-green-200">
                  <CheckCircle className="w-6 h-6" />
                  No Systemic Warnings
                </div>
              )}
            </div>
          </div>
        </section>

        {/* 2x2 Market Regime Grid */}
        <section className="relative overflow-hidden bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
          {market_quadrant.sell_alert?.triggered && (
            <div className="absolute top-0 left-0 w-full h-1 bg-red-500 z-10"></div>
          )}
          
          <div className="flex flex-col md:flex-row md:items-center justify-between mb-8 gap-4">
            <h2 className="text-lg font-bold">Market Regime Matrix</h2>
            <div className="flex flex-wrap gap-3 text-sm">
              <div className="bg-slate-50 px-3 py-2 rounded border border-slate-200">
                <span className="font-semibold text-slate-500">Fed Balance Sheet: </span>
                <span className={cn("font-bold", market_quadrant.walcl_change_pct > 0 ? "text-green-600" : "text-red-600")}>
                  ${(market_quadrant.walcl_latest / 1000000).toFixed(2)} Trillion
                </span>
                <span className="text-slate-500 font-medium ml-2 border-l border-slate-300 pl-2">
                  4wk Change: <span className={cn("font-bold", market_quadrant.walcl_change_pct > 0 ? "text-green-600" : "text-red-600")}>{market_quadrant.walcl_change_pct}%</span>
                </span>
              </div>
              <div className="bg-slate-50 px-3 py-2 rounded border border-slate-200">
                <span className="font-semibold text-slate-500">Fed Funds Rate: </span>
                <span className="font-bold text-slate-900">
                  {market_quadrant.val_ffr}%
                  <span className="text-slate-400 font-normal ml-1">({market_quadrant.x_axis})</span>
                </span>
              </div>
            </div>
          </div>

          <div className="flex flex-col md:flex-row">
            {/* Y-Axis Label */}
            <div className="hidden md:flex flex-col justify-between items-center mr-6 py-12">
              <div className="flex flex-col items-center text-red-500 font-bold tracking-widest uppercase text-xs" style={{ writingMode: 'vertical-rl', transform: 'rotate(180deg)' }}>
                <span>Balance Sheet High</span>
                <span className="mt-2 text-lg">↑</span>
              </div>
              <div className="flex flex-col items-center text-blue-600 font-bold tracking-widest uppercase text-xs mt-8" style={{ writingMode: 'vertical-rl', transform: 'rotate(180deg)' }}>
                <span>Balance Sheet Low</span>
                <span className="mt-2 text-lg">↓</span>
              </div>
            </div>

            <div className="flex-1">
              <div className="grid grid-cols-2 border-2 border-slate-400">
                {QUADRANTS.map((q, i) => {
                  const isActive = q.id === market_quadrant.current_quadrant;
                  return (
                    <div 
                      key={q.id}
                      className={cn(
                        "p-8 flex flex-col justify-center items-center text-center transition-colors min-h-[300px] relative",
                        isActive ? "bg-blue-50/50" : "bg-white",
                        i === 0 ? "border-b-2 border-r-2 border-slate-300" :
                        i === 1 ? "border-b-2 border-slate-300" :
                        i === 2 ? "border-r-2 border-slate-300" : ""
                      )}
                    >
                      {isActive && (
                        <div className="absolute top-4 right-4 flex items-center gap-1 bg-blue-100 text-blue-700 text-[10px] font-bold px-2 py-1 rounded-md uppercase tracking-wider">
                          <CheckCircle size={12} /> Active
                        </div>
                      )}
                      <div className={cn("text-6xl font-black mb-2 drop-shadow-sm", q.color)}>{q.label}</div>
                      <div className={cn("text-xl font-bold mb-6", q.color)}>{q.title}</div>
                      <div className="text-sm font-bold text-slate-700 mb-2">Investment Portion: {q.allocation}</div>
                      <div className="text-sm text-slate-600 leading-snug px-4 font-medium">{q.focus}</div>
                    </div>
                  );
                })}
              </div>

              {/* X-Axis Label */}
              <div className="flex justify-between items-center mt-2 text-xs font-bold uppercase tracking-widest">
                <div className="text-blue-600 flex items-center gap-2"><span>Interest Rate Low</span></div>
                <div className="text-red-500 flex items-center gap-2"><span>Interest Rate High</span></div>
              </div>
              <div className="relative mt-1 h-px bg-slate-300 w-full mb-8">
                <div className="absolute right-0 -top-1 border-t-4 border-l-4 border-b-4 border-transparent border-l-slate-400 w-0 h-0"></div>
                <div className="absolute left-0 -top-1 border-t-4 border-r-4 border-b-4 border-transparent border-r-slate-400 w-0 h-0"></div>
              </div>

              {/* Descriptive Text */}
              <div className="grid md:grid-cols-2 gap-8 text-sm text-cyan-700 font-medium px-4">
                 <div>
                   <p className="mb-4">Market valuation goes up<br/><span className="font-normal opacity-80">(WACC goes lower, shift from bond to stocks)</span></p>
                   <p>Debt burden reduced <br/><span className="font-normal opacity-80">(High growth, low profit companies will benefit)</span></p>
                 </div>
                 <div>
                   <p className="mb-4">Market valuation goes down<br/><span className="font-normal opacity-80">(WACC goes higher, shift from stocks to bonds)</span></p>
                   <p>Debt burden increases <br/><span className="font-normal opacity-80">(companies with high profit/cash flow will benefit)</span></p>
                 </div>
              </div>
            </div>
          </div>

          {market_quadrant.sell_alert?.triggered && (
            <div className="mt-8 bg-red-100 text-red-700 p-4 rounded-xl text-sm font-bold flex items-start gap-3 border border-red-200">
              <AlertCircle className="w-6 h-6 flex-shrink-0" />
              {market_quadrant.sell_alert.message}
            </div>
          )}
        </section>

        {/* Growth x Bond Yield reference matrix (static) */}
        <GrowthYieldMatrix />

        {/* Indicators Table */}
        <section className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex justify-between items-center bg-slate-50">
            <h2 className="text-lg font-bold">Macroeconomic Indicators</h2>
            <div className="flex gap-3">
              <button 
                onClick={handleRefresh}
                className="flex items-center gap-2 bg-white text-blue-600 border border-blue-200 px-4 py-2 rounded-lg text-sm font-semibold hover:bg-blue-50 transition-colors"
                disabled={loading}
                title="Re-download consensus forecasts and PMI releases"
              >
                <RefreshCw size={16} className={loading ? "animate-spin" : undefined} /> Refresh data
              </button>
              {hasOverrides && (
                <button 
                  onClick={handleClearOverrides}
                  className="flex items-center gap-2 bg-white text-slate-700 border border-slate-300 px-4 py-2 rounded-lg text-sm font-semibold hover:bg-slate-50 transition-colors"
                  disabled={loading}
                >
                  <RotateCcw size={16} /> Clear overrides
                </button>
              )}
              {(Object.keys(editingExpected).length > 0 || Object.keys(editingPmi).length > 0) && (
                <button 
                  onClick={handleSaveOverrides}
                  className="flex items-center gap-2 bg-slate-900 text-white px-4 py-2 rounded-lg text-sm font-semibold hover:bg-slate-800 transition-colors"
                  disabled={loading}
                >
                  <Save size={16} /> Save Overrides
                </button>
              )}
            </div>
          </div>
          {sourceErrors.length > 0 && (
            <div className="px-4 py-2 bg-amber-50 border-b border-amber-200 text-xs text-amber-800 space-y-0.5">
              {sourceErrors.map((e, i) => (
                <div key={i} className="flex items-start gap-1.5">
                  <AlertCircle size={12} className="mt-0.5 flex-shrink-0" /> {e}
                </div>
              ))}
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm whitespace-nowrap">
              <thead className="bg-slate-100 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="p-4 font-semibold">Indicator Name</th>
                  <th className="p-4 font-semibold">Observation Period</th>
                  <th className="p-4 font-semibold">Previous Value</th>
                  <th className="p-4 font-semibold">Latest Official Value</th>
                  <th className="p-4 font-semibold">Expected / Consensus</th>
                  <th className="p-4 font-semibold">Status Badge</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {macro_indicators.map((ind: any, i: number) => {
                  const isPMI = ["ISM Manufacturing PMI", "ISM Non-Manufacturing PMI", "Chicago PMI"].includes(ind.metric);
                  // Inputs hold only the override; the automatic value shows as the placeholder.
                  const pmiField = PMI_FIELDS[ind.metric];
                  const pmiOverride = pmiField ? inputs.pmi[pmiField] : null;
                  const pmiValue = editingPmi[ind.metric] !== undefined ? editingPmi[ind.metric] : (pmiOverride ?? "");
                  const expOverride = inputs.expected_values[ind.metric];
                  const expValue = editingExpected[ind.metric] !== undefined ? editingExpected[ind.metric] : (expOverride ?? "");
                  const expNote = expOverride != null
                    ? `Manual override${ind.auto_expected_value != null ? ` (auto: ${fmtNum(ind.auto_expected_value)})` : ""}`
                    : ind.expected_source
                      ? `${ind.expected_source} · ${ind.expected_released ? "released" : "due"} ${fmtDate(ind.expected_release_date)}`
                      : "No forecast this week";

                  return (
                    <tr key={i} className="hover:bg-slate-50 transition-colors">
                      <td className="p-4">
                        <div className="font-semibold text-slate-900">{ind.metric}</div>
                        <div className="text-xs text-slate-400">{ind.category}</div>
                      </td>
                      
                      <td className="p-4 text-slate-500 font-medium">
                        {ind.observation_period}
                      </td>

                      <td className="p-4 font-mono text-slate-600">
                        {ind.previous_value !== null ? ind.previous_value : "N/A"}
                      </td>
                      
                      <td className="p-4 font-mono">
                        {isPMI ? (
                          <>
                          <div className="flex items-center gap-2">
                            <input 
                              type="number" 
                              value={pmiValue}
                              onChange={(e) => setEditingPmi({...editingPmi, [ind.metric]: e.target.value})}
                              placeholder={ind.auto_value != null ? String(ind.auto_value) : "Enter value"}
                              className={cn(
                                "border rounded px-2 py-1 text-sm w-24 bg-white focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500",
                                pmiOverride != null ? "border-amber-400" : "border-slate-300 placeholder:text-slate-900"
                              )}
                            />
                          </div>
                          <div className="text-[10px] text-slate-400 font-sans mt-1">
                            {pmiOverride != null
                              ? `Manual override${ind.auto_value != null ? ` (auto: ${ind.auto_value})` : ""}`
                              : ind.value_source || "No automatic value yet"}
                          </div>
                          </>
                        ) : (
                          <span>{ind.value !== null ? ind.value : "N/A"}</span>
                        )}
                      </td>
                      
                      <td className="p-4">
                        <div className="flex items-center gap-2 font-mono">
                          <input 
                            type="number" 
                            value={expValue}
                            onChange={(e) => setEditingExpected({...editingExpected, [ind.metric]: e.target.value})}
                            placeholder={ind.auto_expected_value != null ? fmtNum(ind.auto_expected_value) : "—"}
                            className={cn(
                              "border rounded px-2 py-1 text-sm w-28 bg-white focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500",
                              expOverride != null ? "border-amber-400" : "border-slate-300 placeholder:text-slate-900"
                            )}
                          />
                        </div>
                        <div className="text-[10px] text-slate-400 mt-1">{expNote}</div>
                      </td>
                      
                      <td className="p-4">
                        <div className="flex flex-col gap-1">
                          <span className={cn(
                            "inline-flex items-center px-2.5 py-1 rounded-full text-xs font-bold border max-w-fit",
                            ind.status === "Contractionary" ? "bg-red-50 text-red-700 border-red-200" :
                            ind.status === "Expansionary" ? "bg-green-50 text-green-700 border-green-200" :
                            ind.status === "Neutral" ? "bg-slate-100 text-slate-700 border-slate-200" :
                            "bg-yellow-50 text-yellow-700 border-yellow-200"
                          )}>
                            {ind.status === "Pending Input" ? <Clock size={12} className="mr-1" /> :
                             ind.status === "Neutral" ? <Minus size={12} className="mr-1" /> :
                             ind.status === "Contractionary" ? <TrendingUp size={12} className="mr-1" /> :
                             <TrendingDown size={12} className="mr-1" />}
                            {ind.status}
                          </span>
                          <span className="text-[10px] text-slate-400">{ind.threshold_info}</span>
                        </div>
                      </td>
                      
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="px-4 py-2 border-t border-slate-100 text-[11px] text-slate-400">
            Type a number to override an automatic value; clear the box to go back to automatic. Overrides are outlined in amber and saved in this browser.
          </div>
        </section>

        {regional && (
          <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-6">
            <div className="flex flex-wrap items-baseline justify-between gap-2 mb-4">
              <h2 className="text-lg font-bold">Regional Fed Manufacturing Composite</h2>
              <span className="text-xs text-slate-400">{regional.period} · {regional.source} · context only, not scored</span>
            </div>
            <div className="grid md:grid-cols-4 gap-4">
              <div className="p-4 rounded-lg border border-slate-100 bg-slate-50">
                <div className="font-semibold text-sm">Composite (avg)</div>
                <div className={cn("text-2xl font-bold", regional.value > 0 ? "text-green-600" : "text-red-600")}>{regional.value}</div>
                <div className="text-xs text-slate-500">{regional.reading}{regional.previous_value != null ? ` · prev ${regional.previous_value}` : ""}</div>
              </div>
              {regional.components.map((c: any) => (
                <div key={c.series_id} className="p-4 rounded-lg border border-slate-100">
                  <div className="font-semibold text-sm">{c.name}</div>
                  <div className={cn("text-xl font-bold", c.value > 0 ? "text-green-600" : "text-red-600")}>{c.value}</div>
                  <div className="text-xs text-slate-500">{c.period}{c.previous_value != null ? ` · prev ${c.previous_value}` : ""}</div>
                </div>
              ))}
            </div>
            <p className="text-[11px] text-slate-400 mt-3">General business activity diffusion indexes: above 0 means more firms report growth than decline.</p>
          </section>
        )}

      </div>
    </div>
  );
}
