import { useEffect, useRef, type MutableRefObject } from 'react';
import { resolveOrbState, type Effort, type HudPhase } from '../lib/orbStates';

const LENS = 'M14 22H142L164 46 150 108 122 128H42L14 104 4 46Z';
type Activity = { effort: Effort; tools: number; wakeAt: number; doneAt: number; errorAt: number };
type Props = {
  phase: HudPhase;
  level: MutableRefObject<number>;
  activity: MutableRefObject<Activity>;
  time: string;
  /** Avatar look: draw EDITH's head and shoulders around the same glasses. */
  avatar?: boolean;
};

const LABEL = { idle: 'Standby', wake: 'Awake', listen: 'Listening', easy: 'Thinking', normal: 'Thinking',
  hard: 'Deep thinking', tool: 'Using a tool', speak: 'Speaking', success: 'Done', error: 'Error' };

// Avatar outline, faceted like the lenses. The glasses span x 0..400, y 18..146.
const HEAD = 'M200 -152L292 -136 362 -78 398 10 404 110 392 180 330 252 236 300H164L70 252 8 180-4 110 2 10 38-78 108-136Z';
// Swept, spiky hair with a fringe that dips over the forehead.
const HAIR = 'M-8 52-16-36 18-112 44-150 86-162 124-214 176-190 232-234 274-198 342-212 362-150 380-118 412-34 408 52 384-4 344-46 302-12 254-62 206-18 156-66 104-20 62-56 24-6Z';
const STRANDS = 'M124-214 150-120M232-234 236-130M342-212 300-110M44-150 80-70';
const EARS = 'M404 72 420 86 416 148 398 160M-4 72-20 86-16 148 2 160';
const FACE = 'M200 158 192 196 206 200';
const BODY = 'M168 300 158 352M232 300 242 352M158 352 200 394 242 352M158 352 60 374-84 412-150 472M242 352 340 374 484 412 550 472';

/** EDITH glasses: the lenses are the display, driven by the live voice level.
 * With `avatar`, the same glasses sit on a line-drawn head and a mouth line moves with the voice. */
export function Specs({ phase, level, activity, time, avatar = false }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const label = useRef<SVGTextElement>(null);
  const waves = useRef<(SVGPathElement | null)[]>([]);
  const mouth = useRef<SVGPathElement>(null);

  useEffect(() => {
    let raf = 0;
    const draw = (t: number) => {
      raf = requestAnimationFrame(draw);
      const a = activity.current;
      const state = resolveOrbState({ phase, ...a, now: t });
      svg.current?.setAttribute('data-state', state);
      if (label.current) label.current.textContent = LABEL[state];
      const amp = state === 'listen' || state === 'speak' ? level.current * 30 : 1.5;
      let d = 'M32 78';
      for (let i = 1; i <= 26; i++) {
        const fade = Math.sin((Math.PI * i) / 26);
        d += `L${32 + i * 4} ${(78 + Math.sin(i * 1.3 - t / 90) * amp * fade).toFixed(1)}`;
      }
      waves.current.forEach((w) => w?.setAttribute('d', d));
      if (mouth.current) {
        // Opens with EDITH's own voice only; a flat line otherwise.
        const open = state === 'speak' ? level.current * 22 : 0;
        let m = 'M164 228';
        for (let i = 1; i <= 18; i++) {
          const fade = Math.sin((Math.PI * i) / 18);
          m += `L${164 + i * 4} ${(228 + Math.sin(i * 1.7 - t / 70) * open * fade).toFixed(1)}`;
        }
        mouth.current.setAttribute('d', m);
      }
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [phase, level, activity]);

  return (
    <svg
      ref={svg}
      className={avatar ? 'jv-specs jv-avatar' : 'jv-specs'}
      viewBox={avatar ? '-190 -250 780 750' : '-6 0 412 180'}
      aria-hidden
    >
      {avatar && (
        <g className="figure">
          <path className="head" d={HEAD} />
          <path className="hair" d={HAIR} />
          <path className="faint" d={STRANDS} />
          <path d={EARS} />
          <path className="faint" d={FACE} />
          <path className="mouth" ref={mouth} />
          <path d={BODY} />
          <circle className="core" cx="200" cy="440" r="7" />
        </g>
      )}
      <path d="M178 52Q200 36 222 52M24 48 0 32M376 48l24-16" />
      {[18, 218].map((x, i) => (
        <g key={x} transform={`translate(${x} 18)`}>
          <path className="rim" d={LENS} transform="translate(-4.2 -3.75) scale(1.05)" />
          <path className="lens" d={LENS} />
          <path className="glint" d="M24 44 50 30M24 58 36 51" />
          <path className="wave" ref={(el) => { waves.current[i] = el; }} />
          <path className="scan" d="M32 42h104" />
          <text ref={i ? label : undefined} x="84" y="114">{i ? '' : time}</text>
        </g>
      ))}
    </svg>
  );
}
