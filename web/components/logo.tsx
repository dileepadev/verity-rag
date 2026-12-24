/** The V of Verity, drawn as a tick. The same drawing is in app/icon.svg. */
export function Logo({ className }: { className?: string }) {
  return (
    <svg aria-hidden viewBox="0 0 32 32" className={className}>
      <rect width="32" height="32" rx="7" fill="#f5dc4a" />
      <path
        d="M7.5 9.5 14.5 23 24.5 9"
        fill="none"
        stroke="#1b2550"
        strokeWidth="4.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
