export default function Logo({ size = 30 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <circle cx="13" cy="13" r="9.5" fill="#FFD93B" />
      <path
        d="M8.5 15.5l3.2-4.6 2.6 2.6L18 8.6"
        stroke="#12142B"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <line x1="20.5" y1="20.5" x2="28" y2="28" stroke="currentColor" strokeWidth="4" strokeLinecap="round" />
    </svg>
  );
}
