import { useEffect, useRef, type MutableRefObject } from 'react';
import { resolveOrbState, type Effort, type HudPhase } from '../lib/orbStates';

const LENS = 'M14 22H142L164 46 150 108 122 128H42L14 104 4 46Z';
type Activity = { effort: Effort; tools: number; wakeAt: number; doneAt: number; errorAt: number };
type Props = { phase: HudPhase; level: MutableRefObject<number>; activity: MutableRefObject<Activity>; time: string };

const LABEL = { idle: 'Standby', wake: 'Awake', listen: 'Listening', easy: 'Thinking', normal: 'Thinking',
  hard: 'Deep thinking', tool: 'Using a tool', speak: 'Speaking', success: 'Done', error: 'Error' };

/** EDITH glasses: the lenses are the display, driven by the live voice level. */
export function Specs({ phase, level, activity, time }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const label = useRef<SVGTextElement>(null);
  const waves = useRef<(SVGPathElement | null)[]>([]);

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
    };
    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [phase, level, activity]);

  return (
    <svg ref={svg} className="jv-specs" viewBox="-6 0 412 180" aria-hidden>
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
