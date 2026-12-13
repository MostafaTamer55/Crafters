export function LogoMark({ size = 36 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <rect width="64" height="64" rx="16" fill="#2B1B12" />
      <path d="M14 40c0-10 8-18 18-18s18 8 18 18v4H14z" fill="#E06B22" />
      <path d="M22 36v8M28 32v12M34 34v10M40 30v14" stroke="#FBF6EE" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark />
      <span className={`text-xl font-bold tracking-tight ${light ? 'text-cream' : 'text-ink'}`} dir="ltr">
        Micro<span className="text-brand-500">Craft</span>
      </span>
    </span>
  );
}
