import { forwardRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode } from 'react';
import { Link, type LinkProps } from 'react-router-dom';

const cx = (...c: (string | false | undefined | null)[]) => c.filter(Boolean).join(' ');

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'dark';
const base =
  'inline-flex items-center justify-center gap-2 rounded-xl font-semibold transition-all duration-150 ' +
  'active:scale-[0.98] disabled:opacity-50 disabled:pointer-events-none select-none whitespace-nowrap';
const variants: Record<Variant, string> = {
  primary: 'bg-brand-600 text-white hover:bg-brand-700 shadow-[0_6px_16px_-6px_rgb(194_87_26/0.7)]',
  secondary: 'bg-white text-ink border border-line-strong hover:bg-cream-2',
  ghost: 'text-body hover:bg-cream-2',
  danger: 'bg-white text-bad border border-bad/30 hover:bg-bad-bg',
  dark: 'bg-espresso text-cream hover:bg-espresso-2',
};
const sizes = { sm: 'h-9 px-3.5 text-sm', md: 'h-11 px-5 text-[0.95rem]', lg: 'h-13 px-7 text-base' } as const;

type BtnProps = { variant?: Variant; size?: keyof typeof sizes };

export const Button = forwardRef<HTMLButtonElement, ButtonHTMLAttributes<HTMLButtonElement> & BtnProps>(
  ({ variant = 'primary', size = 'md', className, ...rest }, ref) => (
    <button ref={ref} className={cx(base, variants[variant], sizes[size], className)} {...rest} />
  ),
);
Button.displayName = 'Button';

export function ButtonLink({ variant = 'primary', size = 'md', className, ...rest }: LinkProps & BtnProps) {
  return <Link className={cx(base, variants[variant], sizes[size], className)} {...rest} />;
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <section className={cx('rounded-[var(--radius-card)] border border-line bg-white shadow-card', className)}>{children}</section>;
}

export function CardHeader({ title, action, hint }: { title: ReactNode; action?: ReactNode; hint?: ReactNode }) {
  return (
    <header className="flex items-start justify-between gap-3 px-5 pt-5">
      <div>
        <h2 className="text-[1.05rem] font-semibold text-ink">{title}</h2>
        {hint && <p className="mt-0.5 text-sm text-muted">{hint}</p>}
      </div>
      {action}
    </header>
  );
}

type FieldProps = InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string | null; hint?: ReactNode };
export const Field = forwardRef<HTMLInputElement, FieldProps>(({ label, error, hint, id, className, ...rest }, ref) => {
  const inputId = id ?? `f-${label}`;
  return (
    <div className={className}>
      <label htmlFor={inputId} className="mb-1.5 block text-sm font-medium text-ink">{label}</label>
      <input
        ref={ref}
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${inputId}-err` : undefined}
        className={cx(
          'h-12 w-full rounded-xl border bg-white px-4 text-ink placeholder:text-muted/70 transition-colors',
          error ? 'border-bad' : 'border-line-strong hover:border-muted focus:border-brand-600',
        )}
        {...rest}
      />
      {hint && !error && <p className="mt-1.5 text-xs text-muted">{hint}</p>}
      {error && <p id={`${inputId}-err`} role="alert" className="mt-1.5 text-sm text-bad">{error}</p>}
    </div>
  );
});
Field.displayName = 'Field';

type Tone = 'ok' | 'warn' | 'bad' | 'info' | 'neutral' | 'brand';
const tones: Record<Tone, string> = {
  ok: 'bg-ok-bg text-ok', warn: 'bg-warn-bg text-warn', bad: 'bg-bad-bg text-bad',
  info: 'bg-info-bg text-info', neutral: 'bg-cream-2 text-body', brand: 'bg-brand-50 text-brand-700',
};
export function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold', tones[tone])}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden />
      {children}
    </span>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span role="status" aria-label="loading" className={cx('inline-block size-5 animate-spin rounded-full border-2 border-line-strong border-t-brand-600', className)} />
  );
}

export function EmptyState({ icon, title, hint }: { icon: ReactNode; title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      <div className="grid size-12 place-items-center rounded-2xl bg-cream-2 text-muted">{icon}</div>
      <p className="font-semibold text-ink">{title}</p>
      {hint && <p className="max-w-sm text-sm text-muted">{hint}</p>}
    </div>
  );
}

export { cx };
