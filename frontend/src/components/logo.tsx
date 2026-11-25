export function Logo({ className }: { className?: string }) {
  return (
    <span className={className}>
      <span className="inline-flex items-center gap-2.5 text-[15px] font-semibold tracking-tight text-slate-900">
        <span
          aria-hidden="true"
          className="flex size-8 items-center justify-center rounded-[10px] bg-gradient-to-br from-brand-600 to-accent-500 shadow-sm"
        >
          <svg viewBox="0 0 24 24" className="size-[18px]" fill="none">
            <path
              d="M6 8.5A2.5 2.5 0 0 1 8.5 6h7A2.5 2.5 0 0 1 18 8.5v5a2.5 2.5 0 0 1-2.5 2.5H12l-3.2 2.6c-.4.3-.8 0-.8-.4V16a2.5 2.5 0 0 1-2-2.5z"
              fill="white"
            />
            <path
              d="M12 8.6l.7 1.6 1.6.7-1.6.7-.7 1.6-.7-1.6-1.6-.7 1.6-.7z"
              className="fill-brand-600"
            />
          </svg>
        </span>
        SupportPilot
      </span>
    </span>
  );
}
