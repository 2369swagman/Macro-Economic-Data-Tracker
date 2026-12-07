// Static reference guide: Growth x 10-year bond yield.
// Nothing here is computed from live data; it is a reminder of how each regime tends to behave.

type Cell = {
  label: string;
  title: string;
  color: string;
  growth: 'High' | 'Low';
  yieldLevel: 'Low' | 'High';
  points: string[];
  example?: string;
  caveat?: string;
};

const CELLS: Cell[] = [
  {
    label: 'A',
    title: 'Most Liquid',
    color: 'text-fuchsia-500',
    growth: 'High',
    yieldLevel: 'Low',
    points: [
      'Best time to invest.',
      'Yields are low (Fed-guided, bond market calm on inflation and labor) while growth is high, whether organic or liquidity-driven.',
    ],
    example: '2020-21 COVID era',
  },
  {
    label: 'B',
    title: 'In Between',
    color: 'text-orange-400',
    growth: 'High',
    yieldLevel: 'High',
    points: [
      'Stock performance depends on company and sector growth versus the yield.',
      'Growth above the yield: stocks rise. Growth below the yield: stocks get punished.',
      'Money concentrates in specific sectors, such as AI.',
    ],
  },
  {
    label: 'C',
    title: 'In Between',
    color: 'text-orange-400',
    growth: 'Low',
    yieldLevel: 'Low',
    points: [
      'Secular stagnation.',
      'TINA ("there is no alternative"): investors are pushed into equities for yield.',
      'Dividend payers above the bond yield and high cash-flow companies may outperform, such as utilities, REITs and consumer staples. Defensive tilt.',
    ],
    example: '2010s, after the GFC',
    caveat: 'High chance of Fed QE or government action, so monitor them closely.',
  },
  {
    label: 'D',
    title: 'Least Liquid',
    color: 'text-emerald-600',
    growth: 'Low',
    yieldLevel: 'High',
    points: [
      'Not a time to invest.',
      'High yield signals high inflation or a too-hot labor market without growth.',
      'Investors gravitate to bonds.',
      "A rare high-growth company may outperform, but it needs strong conviction that it isn't sacrificing cash flow.",
    ],
  },
];

export default function GrowthYieldMatrix() {
  return (
    <section className="bg-white p-6 rounded-xl border border-slate-200 shadow-sm">
      <div className="flex flex-col md:flex-row md:items-baseline justify-between mb-8 gap-2">
        <h2 className="text-lg font-bold">Growth x Bond Yield Matrix</h2>
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          Reference guide, not a live reading
        </span>
      </div>

      <p className="text-sm text-slate-500 -mt-6 mb-6">
        Growth is holistic, with no single indicator: changes in the tech and AI landscape, earnings, and future outlook.
      </p>

      <div className="flex flex-col md:flex-row">
        {/* Y-Axis Label */}
        <div className="hidden md:flex flex-col justify-between items-center mr-6 py-12">
          <div className="flex flex-col items-center text-red-500 font-bold tracking-widest uppercase text-xs" style={{ writingMode: 'vertical-rl', transform: 'rotate(180deg)' }}>
            <span>Growth High</span>
            <span className="mt-2 text-lg">↑</span>
          </div>
          <div className="flex flex-col items-center text-blue-600 font-bold tracking-widest uppercase text-xs mt-8" style={{ writingMode: 'vertical-rl', transform: 'rotate(180deg)' }}>
            <span>Growth Low</span>
            <span className="mt-2 text-lg">↓</span>
          </div>
        </div>

        <div className="flex-1">
          <div className="grid grid-cols-2 border-2 border-slate-400">
            {CELLS.map((c, i) => (
              <div
                key={c.label}
                className={
                  'p-6 flex flex-col items-center text-center min-h-[300px] bg-white ' +
                  (i === 0 ? 'border-b-2 border-r-2 border-slate-300' :
                   i === 1 ? 'border-b-2 border-slate-300' :
                   i === 2 ? 'border-r-2 border-slate-300' : '')
                }
              >
                <div className={'text-6xl font-black mb-2 drop-shadow-sm ' + c.color}>{c.label}</div>
                <div className={'text-xl font-bold mb-1 ' + c.color}>{c.title}</div>
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-4">
                  {c.growth} growth · {c.yieldLevel} yield
                </div>
                <ul className="text-sm text-slate-600 leading-snug font-medium space-y-2 text-left list-disc pl-5 max-w-md">
                  {c.points.map((p) => <li key={p}>{p}</li>)}
                </ul>
                {c.example && (
                  <div className="mt-4 text-xs text-slate-500"><span className="font-bold">Example:</span> {c.example}</div>
                )}
                {c.caveat && (
                  <div className="mt-3 text-xs font-semibold text-amber-700 bg-amber-50 border border-amber-200 rounded px-3 py-2 max-w-md">
                    Watch: {c.caveat}
                  </div>
                )}
              </div>
            ))}
          </div>

          {/* X-Axis Label */}
          <div className="flex justify-between items-center mt-2 text-xs font-bold uppercase tracking-widest">
            <div className="text-blue-600"><span>10-Year Bond Yield Low</span></div>
            <div className="text-red-500"><span>10-Year Bond Yield High</span></div>
          </div>
          <div className="relative mt-1 h-px bg-slate-300 w-full">
            <div className="absolute right-0 -top-1 border-t-4 border-l-4 border-b-4 border-transparent border-l-slate-400 w-0 h-0"></div>
            <div className="absolute left-0 -top-1 border-t-4 border-r-4 border-b-4 border-transparent border-r-slate-400 w-0 h-0"></div>
          </div>
        </div>
      </div>
    </section>
  );
}
