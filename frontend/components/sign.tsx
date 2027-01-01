import { CATEGORY, STATUS } from "@/lib/model";

/** Pictograms on a 48 by 48 field, drawn heavy so that they still read at map size. */
const GLYPH: Record<string, string> = {
  manhole:
    '<ellipse cx="24" cy="28" rx="10" ry="5.5" fill="currentColor"/><path d="M14.5 17.5 L31 12.5" stroke="currentColor" stroke-width="4.5" stroke-linecap="round"/>',
  water_leak: '<path d="M24 11c5 7 8 10.500 8 15a8 8 0 0 1-16 0c0-4.500 3-8 8-15z" fill="currentColor"/>',
  pothole:
    '<path d="M10 24h7l3 6 4-3 4 4 3-7h7" fill="none" stroke="currentColor" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/><path d="M19 16.500h10" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>',
  streetlight:
    '<path d="M18 37V17q0-5 5-5h6" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round"/><path d="M25 15h11l-3 5h-5z" fill="currentColor"/>',
  garbage:
    '<path d="M16 20h16l-2 15H18z" fill="currentColor"/><path d="M14 16.500h20M21 13h6" stroke="currentColor" stroke-width="3.500" stroke-linecap="round"/>',
};

const GREEN = new Set(["resolved", "closed"]);

/** Warning diamond: yellow while it waits, orange while crews work, a green plate once it is fixed. */
export function signSvg(category: string, status: string, size: number): string {
  const fixed = GREEN.has(status);
  const fill = fixed ? "#00573a" : status === "in_progress" ? "#f58220" : "#ffc72c";
  const ink = fixed ? "#ffffff" : "#24282b";
  const shape = fixed
    ? `<rect x="5" y="5" width="38" height="38" rx="6" fill="${fill}" stroke="#ffffff" stroke-width="2"/>`
    : `<rect x="8" y="8" width="32" height="32" rx="4" transform="rotate(45 24 24)" fill="${fill}" stroke="${ink}" stroke-width="2"/>`;
  return `<svg width="${size}" height="${size}" viewBox="0 0 48 48" aria-hidden="true" style="color:${ink}">${shape}${GLYPH[category] ?? ""}</svg>`;
}

export function Sign({ category, status, size = 44 }: { category: string; status: string; size?: number }) {
  return (
    <span
      className="shrink-0"
      role="img"
      aria-label={`${CATEGORY[category] ?? category}, ${STATUS[status] ?? status}`}
      // The markup comes from the constants above, never from people.
      dangerouslySetInnerHTML={{ __html: signSvg(category, status, size) }}
    />
  );
}
