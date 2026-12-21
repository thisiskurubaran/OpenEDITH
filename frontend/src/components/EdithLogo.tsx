/** The EDITH mark: the smart-glasses outline from assets/edith-logo.svg, drawn in
 * the current text color so it follows the theme's accent. */
const LENS = 'M14 22H162L184 46 170 108 140 128H46L14 104 4 46Z';

export function EdithLogo({ size = 24, title = 'EDITH' }: { size?: number; title?: string }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="-12 -110 436 436"
      fill="none"
      stroke="currentColor"
      strokeWidth={18}
      strokeLinejoin="round"
      strokeLinecap="round"
      role="img"
      aria-label={title}
    >
      <title>{title}</title>
      <path d="M178 52Q206 32 234 52" />
      <path d={LENS} fill="currentColor" fillOpacity={0.14} />
      <path d={LENS} transform="matrix(-1 0 0 1 412 0)" fill="currentColor" fillOpacity={0.14} />
      <path d="M36 78H150M262 78H376" strokeWidth={12} opacity={0.8} />
    </svg>
  );
}
