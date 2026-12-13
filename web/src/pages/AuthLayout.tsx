import { CheckCircle2 } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Logo } from '../components/ui/Logo';
import { LocaleSwitch } from '../components/ui/LocaleSwitch';
import { useLocale } from '../lib/i18n';

export function AuthLayout({ title, sub, children, footer }: { title: string; sub: string; children: ReactNode; footer: ReactNode }) {
  const { t } = useLocale();
  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_0.9fr]">
      <main className="flex flex-col px-5 py-6 sm:px-10">
        <div className="flex items-center justify-between">
          <Link to="/" aria-label="MicroCraft"><Logo /></Link>
          <LocaleSwitch />
        </div>
        <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-10">
          <h1 className="text-3xl font-bold text-ink">{title}</h1>
          <p className="mt-2 leading-7 text-body">{sub}</p>
          <div className="mt-8">{children}</div>
          <p className="mt-6 text-center text-sm text-body">{footer}</p>
        </div>
      </main>
      <aside className="relative hidden overflow-hidden bg-espresso p-12 text-cream lg:flex lg:flex-col lg:justify-center" aria-hidden>
        <div className="absolute -end-24 -top-24 size-[420px] rounded-full bg-brand-600/25 blur-3xl" />
        <div className="absolute -bottom-32 -start-20 size-[360px] rounded-full bg-brand-500/15 blur-3xl" />
        <div className="relative max-w-md">
          <p className="text-sm font-semibold text-brand-500">{t('auth.side.eyebrow')}</p>
          <h2 className="mt-2 text-3xl font-bold leading-snug text-cream">{t('auth.side.title')}</h2>
          <ul className="mt-8 space-y-4">
            {(['auth.side.1', 'auth.side.2', 'auth.side.3'] as const).map((k) => (
              <li key={k} className="flex items-start gap-3 text-cream/85">
                <CheckCircle2 className="mt-1 shrink-0 text-brand-500" size={20} />
                <span className="leading-7">{t(k)}</span>
              </li>
            ))}
          </ul>
        </div>
      </aside>
    </div>
  );
}
