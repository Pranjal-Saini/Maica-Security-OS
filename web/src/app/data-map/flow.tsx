"use client";
// Data flow picture: systems → data categories → purposes → processors. Red marks a risk: data held or sent
// abroad, a processor without a contract, or data found that no purpose covers (dashed line).
export type FlowSystem = {
  id: string; name: string; country: string | null;
  discovered: { id: string; name: string }[];
  declared: { category_id: string; category: string; purpose: string; processor: string | null;
              processor_country?: string | null; contract_signed?: boolean | null }[];
};

const HOME = "IN";
const COLS = ["Systems", "Data", "Purposes", "Processors"];
const W = 190, H = 30, GAP = 12, COLW = 250, TOP = 34;
const cut = (s: string) => (s.length > 26 ? s.slice(0, 25) + "…" : s);

type Node = { key: string; label: string; risk: boolean };

export function DataFlow({ systems }: { systems: FlowSystem[] }) {
  const cols: Map<string, Node>[] = [new Map(), new Map(), new Map(), new Map()];
  const edges = new Map<string, { from: [number, string]; to: [number, string]; dashed: boolean }>();
  const add = (col: number, key: string, label: string, risk = false) => {
    const n = cols[col].get(key);
    cols[col].set(key, { key, label, risk: risk || !!n?.risk });
  };
  const edge = (a: [number, string], b: [number, string], dashed = false) =>
    edges.set(`${a.join()}>${b.join()}`, { from: a, to: b, dashed });
  for (const s of systems) {
    add(0, s.id, s.country ? `${s.name} · ${s.country}` : s.name, !!s.country && s.country !== HOME);
    const declared = new Set(s.declared.map((d) => d.category_id));
    for (const f of s.discovered) { add(1, f.id, f.name); edge([0, s.id], [1, f.id], !declared.has(f.id)); }
    for (const d of s.declared) {
      add(1, d.category_id, d.category); add(2, d.purpose, d.purpose);
      edge([0, s.id], [1, d.category_id]); edge([1, d.category_id], [2, d.purpose]);
      if (d.processor) {
        const abroad = !!d.processor_country && d.processor_country !== HOME;
        add(3, d.processor, d.processor_country ? `${d.processor} · ${d.processor_country}` : d.processor,
            abroad || d.contract_signed === false);
        edge([2, d.purpose], [3, d.processor]);
      }
    }
  }
  const pos = cols.map((c) => new Map([...c.keys()].map((k, i) => [k, TOP + i * (H + GAP)])));
  const rows = Math.max(1, ...cols.map((c) => c.size));
  const height = TOP + rows * (H + GAP);
  if (!systems.length) return null;
  return (
    <div className="overflow-x-auto rounded-lg border bg-white p-2" data-testid="data-flow">
      <svg width={COLW * 3 + W + 10} height={height} role="img" aria-label="Data flow map" className="text-xs">
        {COLS.map((c, i) => <text key={c} x={i * COLW + 5} y={16} className="fill-muted-foreground font-medium">{c}</text>)}
        {[...edges.values()].map(({ from, to, dashed }, i) => {
          const x1 = from[0] * COLW + 5 + W, y1 = pos[from[0]].get(from[1])! + H / 2;
          const x2 = to[0] * COLW + 5, y2 = pos[to[0]].get(to[1])! + H / 2;
          const mx = (x1 + x2) / 2;
          return <path key={i} d={`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`} fill="none"
                       stroke={dashed ? "#b91c1c" : "#94a3b8"} strokeDasharray={dashed ? "4 3" : undefined} />;
        })}
        {cols.map((c, i) => [...c.values()].map((n) => (
          <g key={`${i}-${n.key}`} transform={`translate(${i * COLW + 5},${pos[i].get(n.key)})`}>
            <rect width={W} height={H} rx={6} fill={n.risk ? "#fef2f2" : "#f8fafc"} stroke={n.risk ? "#b91c1c" : "#cbd5e1"} />
            <text x={8} y={H / 2 + 4} fill={n.risk ? "#991b1b" : "#0f172a"}><title>{n.label}</title>{cut(n.label)}</text>
          </g>)))}
      </svg>
      <p className="px-1 pt-1 text-xs text-muted-foreground">Red: stored or sent outside India, or a processor with no contract. Dashed: data found that no purpose covers.</p>
    </div>
  );
}
