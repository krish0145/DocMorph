interface DocMorphLogoProps {
  compact?: boolean;
  className?: string;
}

/**
 * Original DocMorph emblem combining a folded document outline with a
 * morphing transformation ribbon. Adapts cleanly to dark and light themes.
 */
export function DocMorphLogo({ compact = false, className = '' }: DocMorphLogoProps) {
  return (
    <span className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg
        width="36"
        height="36"
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        <defs>
          <linearGradient id="dmLogoGrad" x1="4" y1="4" x2="36" y2="36" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#6366F1" />
            <stop offset="100%" stopColor="#8B5CF6" />
          </linearGradient>
        </defs>
        <rect
          width="40"
          height="40"
          rx="11"
          className="fill-dm-secondary stroke-dm-border"
          strokeWidth="1.25"
        />
        <path
          d="M12 10.5C12 9.67 12.67 9 13.5 9H22.2L28 14.8V28.5C28 29.33 27.33 30 26.5 30H13.5C12.67 30 12 29.33 12 28.5V10.5Z"
          fill="url(#dmLogoGrad)"
          fillOpacity="0.16"
          stroke="url(#dmLogoGrad)"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path
          d="M22 9V15H28"
          stroke="#6366F1"
          strokeWidth="1.8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <path
          d="M15.5 21.5C17.2 19 20.1 19 21.8 21.5C23.1 23.4 24.4 23.4 25.5 21.8"
          className="stroke-dm-primary"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <path d="M15.5 25.2H22.5" stroke="#8B5CF6" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      {!compact && (
        <span className="flex flex-col leading-none">
          <span className="text-lg font-bold tracking-tight text-dm-primary">
            Doc<span className="dm-gradient-text">Morph</span>
          </span>
          <span className="text-[10px] font-medium tracking-wider text-dm-muted uppercase">
            Document Toolkit
          </span>
        </span>
      )}
    </span>
  );
}
