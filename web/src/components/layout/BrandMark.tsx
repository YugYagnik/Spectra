/** Dark-theme brand mark (new asset for the React app; the original Streamlit SVGs are unchanged). */
export function BrandMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <circle cx="32" cy="32" r="12" fill="#E6B77A" />
      <circle cx="28" cy="28" r="4" fill="#F1CF9F" opacity="0.7" />
      <ellipse cx="32" cy="32" rx="25" ry="9.5" fill="none" stroke="#7DD3E8" strokeWidth="3"
               transform="rotate(-24 32 32)" />
    </svg>
  );
}
