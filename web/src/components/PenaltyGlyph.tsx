// Penalty severity in the stewards' own flag language, readable in greyscale:
// open outline = no further action, black-and-white diagonal = warning / reprimand, solid = a penalty that costs time
// or places, with a kerb rule when it is the severe end. The short code inside says which one.

export const SHORT: Record<string, string> = {
  nfa: "NFA", warning: "W", reprimand: "R", fine: "€", lap_deleted: "LAP", time_5s: "5s", time_10s: "10s", grid: "GRID",
  severe: "DT+",
};

export function fillFor(cls: string): { className: string; text: string } {
  switch (cls) {
    case "nfa":
      return { className: "bg-paper border border-asphalt", text: "text-asphalt" };
    case "warning":
    case "reprimand":
      return { className: "flag-bw border border-asphalt", text: "text-asphalt" };
    case "fine":
    case "lap_deleted":
      return { className: "bg-gravel border border-asphalt", text: "text-asphalt" };
    case "time_5s":
      return { className: "bg-muted", text: "text-paper" };
    case "time_10s":
    case "grid":
      return { className: "bg-asphalt", text: "text-paper" };
    default:
      return { className: "bg-asphalt border-b-[3px] border-kerb", text: "text-paper" };
  }
}

export function PenaltyGlyph({ cls, title }: { cls: string; title?: string }) {
  const f = fillFor(cls);
  const bw = cls === "warning" || cls === "reprimand";
  return (
    <span title={title} className={`cond inline-flex h-6 min-w-9 shrink-0 items-center justify-center rounded-[3px] px-1.5 text-[12px] font-bold leading-none ${f.className}`}>
      <span className={bw ? "rounded-[2px] bg-paper px-1 text-asphalt" : f.text}>{SHORT[cls] ?? cls}</span>
    </span>
  );
}
