/**
 * Schematic teaching diagrams for the Learn page.
 *
 * These are ILLUSTRATIONS, not measured data: band positions and curve shapes
 * are chosen to show an idea and do not represent a particular instrument,
 * mineral or observation. Each figure says so in its caption.
 */

const AXIS = "#26354A";
const TEXT = "#AAB6C5";
const LABEL = 14;

/** Map 350–2550 nm onto the drawing width. */
const X0 = 150;
const X1 = 700;
const xOf = (nm: number) => X0 + ((nm - 350) / (2550 - 350)) * (X1 - X0);

export function SamplingDiagram() {
  const rgb = [
    { from: 400, to: 500, color: "#5B8DEF" },
    { from: 500, to: 600, color: "#6CC08B" },
    { from: 600, to: 700, color: "#E07A5F" },
  ];
  const multi = [440, 530, 600, 680, 750, 870, 950, 1010, 1300, 1650];
  const hyper = Array.from({ length: 211 }, (_, i) => 400 + i * 10);
  const rows = [
    { y: 34, label: "Colour (RGB)", sub: "3 broad bands" },
    { y: 94, label: "Multispectral", sub: "a few to tens" },
    { y: 154, label: "Hyperspectral", sub: "hundreds, contiguous" },
  ];
  return (
    <figure className="learn-figure">
      <div className="diagram-scroll">
        <svg className="diagram" viewBox="0 0 720 240" role="img"
             aria-label="Schematic diagram: a colour camera samples three broad visible bands, a multispectral camera samples a few to tens of separate bands, and a hyperspectral instrument samples hundreds of narrow contiguous channels from the visible into the near-infrared.">
          <rect x={xOf(400)} y={18} width={xOf(700) - xOf(400)} height={182} fill="#7DD3E8" opacity={0.06} />
          {rows.map((r) => (
            <g key={r.label}>
              <text x={10} y={r.y + 14} fill="#F5F3EE" fontSize={LABEL} fontWeight={600}>{r.label}</text>
              <text x={10} y={r.y + 32} fill={TEXT} fontSize={12}>{r.sub}</text>
            </g>
          ))}
          {rgb.map((b) => (
            <rect key={b.from} x={xOf(b.from)} y={30} width={xOf(b.to) - xOf(b.from) - 1} height={30} rx={3}
                  fill={b.color} opacity={0.85} />
          ))}
          {multi.map((c) => (
            <rect key={c} x={xOf(c - 15)} y={90} width={xOf(c + 15) - xOf(c - 15)} height={30} rx={2}
                  fill="#E6B77A" opacity={0.85} />
          ))}
          {hyper.map((c) => (
            <rect key={c} x={xOf(c) - 0.6} y={150} width={1.6} height={30} fill="#7DD3E8" opacity={0.8} />
          ))}
          <line x1={X0} x2={X1} y1={205} y2={205} stroke={AXIS} />
          {[500, 1000, 1500, 2000, 2500].map((nm) => (
            <g key={nm}>
              <line x1={xOf(nm)} x2={xOf(nm)} y1={205} y2={211} stroke={AXIS} />
              <text x={xOf(nm)} y={226} fill={TEXT} fontSize={12} textAnchor="middle">{nm}</text>
            </g>
          ))}
          <text x={xOf(550)} y={14} fill={TEXT} fontSize={12} textAnchor="middle">visible</text>
          <text x={X1} y={238} fill={TEXT} fontSize={12} textAnchor="end">wavelength (nm)</text>
        </svg>
      </div>
      <figcaption className="hint">
        Schematic. Band positions are illustrative, not those of a particular instrument. The shaded strip is
        the visible range (about 400–700 nm); most diagnostic mineral absorptions lie at longer wavelengths.
      </figcaption>
    </figure>
  );
}

export function ContinuumDiagram() {
  return (
    <figure className="learn-figure">
      <div className="diagram-scroll">
        <svg className="diagram" viewBox="0 0 720 310" role="img"
             aria-label="Schematic diagram of continuum removal. Top: a reflectance curve with one absorption dip and a dashed continuum line touching the curve on both sides of the dip; an arrow marks the band depth. Bottom: after dividing by the continuum, the curve is flat at 1 except for the dip below 1.">
          {/* top panel: reflectance with continuum */}
          <text x={10} y={22} fill="#F5F3EE" fontSize={LABEL} fontWeight={600}>Reflectance</text>
          <line x1={80} x2={690} y1={150} y2={150} stroke={AXIS} />
          <path d="M80,112 C200,84 300,70 380,62 C420,60 432,120 470,122 C508,124 520,58 560,55 C610,52 650,60 690,72"
                fill="none" stroke="#7DD3E8" strokeWidth={2.5} />
          <polyline points="80,112 380,62 560,55 690,72" fill="none" stroke="#E6B77A" strokeWidth={2}
                    strokeDasharray="7 5" />
          <line x1={470} x2={470} y1={62} y2={116} stroke="#F5F3EE" strokeWidth={1.5} />
          <polygon points="466,110 474,110 470,119" fill="#F5F3EE" />
          <polygon points="466,68 474,68 470,59" fill="#F5F3EE" />
          <text x={480} y={95} fill="#F5F3EE" fontSize={13}>band depth</text>
          <text x={590} y={44} fill="#E6B77A" fontSize={13}>continuum</text>

          {/* bottom panel: continuum removed */}
          <text x={10} y={190} fill="#F5F3EE" fontSize={LABEL} fontWeight={600}>Continuum removed</text>
          <line x1={80} x2={690} y1={290} y2={290} stroke={AXIS} />
          <line x1={80} x2={690} y1={210} y2={210} stroke={AXIS} strokeDasharray="3 4" />
          <text x={70} y={214} fill={TEXT} fontSize={12} textAnchor="end">1.0</text>
          <path d="M80,210 L380,210 C420,210 432,272 470,274 C508,276 520,210 560,210 L690,210"
                fill="none" stroke="#7DD3E8" strokeWidth={2.5} />
          <text x={690} y={306} fill={TEXT} fontSize={12} textAnchor="end">wavelength</text>
        </svg>
      </div>
      <figcaption className="hint">
        Schematic, not measured data. The dashed line is the continuum (the upper convex hull of the spectrum).
        Dividing by it puts the shoulders of the absorption at 1 and leaves the absorption as a dip below 1.
      </figcaption>
    </figure>
  );
}
