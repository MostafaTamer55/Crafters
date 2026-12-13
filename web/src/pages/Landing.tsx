import { ArrowLeft, ArrowRight, CalendarClock, CheckCircle2, FileText, Languages, Mic, PackageCheck, ShieldCheck, Calculator, Send, Menu as MenuIcon, X } from 'lucide-react';
import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { PhoneDemo } from '../components/landing/PhoneDemo';
import { Logo } from '../components/ui/Logo';
import { LocaleSwitch } from '../components/ui/LocaleSwitch';
import { ButtonLink } from '../components/ui/ui';
import { useAuth } from '../lib/auth';
import { useLocale } from '../lib/i18n';
import type { Dict } from '../lib/dictionary';

function SectionTitle({ eyebrow, title, sub }: { eyebrow: string; title: string; sub?: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className="text-sm font-semibold text-brand-600">{eyebrow}</p>
      <h2 className="mt-2 text-3xl font-bold leading-tight text-ink md:text-4xl">{title}</h2>
      {sub && <p className="mt-3 text-lg leading-8 text-body">{sub}</p>}
    </div>
  );
}

export default function Landing() {
  const { t, dir } = useLocale();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const Arrow = dir === 'rtl' ? ArrowLeft : ArrowRight;

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  const links: { href: string; label: keyof Dict }[] = [
    { href: '#how', label: 'nav.how' },
    { href: '#features', label: 'nav.features' },
    { href: '#trust', label: 'nav.trust' },
  ];

  const steps: { icon: ReactNode; title: keyof Dict; body: keyof Dict }[] = [
    { icon: <Mic size={22} aria-hidden />, title: 'how.s1.t', body: 'how.s1.b' },
    { icon: <Calculator size={22} aria-hidden />, title: 'how.s2.t', body: 'how.s2.b' },
    { icon: <ShieldCheck size={22} aria-hidden />, title: 'how.s3.t', body: 'how.s3.b' },
    { icon: <PackageCheck size={22} aria-hidden />, title: 'how.s4.t', body: 'how.s4.b' },
  ];

  const features: { icon: ReactNode; title: keyof Dict; body: keyof Dict }[] = [
    { icon: <Languages size={22} aria-hidden />, title: 'feat.dialect.t', body: 'feat.dialect.b' },
    { icon: <Calculator size={22} aria-hidden />, title: 'feat.math.t', body: 'feat.math.b' },
    { icon: <CalendarClock size={22} aria-hidden />, title: 'feat.oven.t', body: 'feat.oven.b' },
    { icon: <PackageCheck size={22} aria-hidden />, title: 'feat.stock.t', body: 'feat.stock.b' },
    { icon: <FileText size={22} aria-hidden />, title: 'feat.invoice.t', body: 'feat.invoice.b' },
    { icon: <Send size={22} aria-hidden />, title: 'feat.telegram.t', body: 'feat.telegram.b' },
  ];

  const trust: (keyof Dict)[] = ['trust.1', 'trust.2', 'trust.3', 'trust.4'];

  return (
    <div className="min-h-screen bg-cream">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-3 focus:rounded-lg focus:bg-white focus:p-3">{t('skip')}</a>

      <header className={`sticky top-0 z-40 transition-shadow ${scrolled ? 'bg-cream/90 shadow-[0_1px_0_var(--color-line)] backdrop-blur' : 'bg-transparent'}`}>
        <div className="mx-auto flex h-[72px] max-w-6xl items-center justify-between px-5">
          <Link to="/" aria-label="MicroCraft"><Logo /></Link>
          <nav className="hidden items-center gap-1 md:flex" aria-label="main">
            {links.map((l) => (
              <a key={l.href} href={l.href} className="rounded-lg px-3.5 py-2 text-[0.95rem] font-medium text-body transition-colors hover:bg-cream-2 hover:text-ink">{t(l.label)}</a>
            ))}
          </nav>
          <div className="hidden items-center gap-2 md:flex">
            <LocaleSwitch />
            {user ? (
              <ButtonLink to="/dashboard" size="sm">{t('nav.dashboard')}</ButtonLink>
            ) : (
              <>
                <ButtonLink to="/login" variant="ghost" size="sm">{t('nav.login')}</ButtonLink>
                <ButtonLink to="/signup" size="sm">{t('nav.signup')}</ButtonLink>
              </>
            )}
          </div>
          <button className="grid size-10 place-items-center rounded-lg hover:bg-cream-2 md:hidden" onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-label={t('nav.menu')}>
            {open ? <X size={22} /> : <MenuIcon size={22} />}
          </button>
        </div>
        {open && (
          <div className="border-t border-line bg-cream px-5 pb-5 md:hidden">
            <nav className="flex flex-col py-2" aria-label="mobile">
              {links.map((l) => (
                <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="rounded-lg px-2 py-3 font-medium text-ink">{t(l.label)}</a>
              ))}
            </nav>
            <div className="flex items-center gap-2">
              <LocaleSwitch />
              <ButtonLink to={user ? '/dashboard' : '/login'} variant="secondary" size="sm" className="flex-1">{user ? t('nav.dashboard') : t('nav.login')}</ButtonLink>
              {!user && <ButtonLink to="/signup" size="sm" className="flex-1">{t('nav.signup')}</ButtonLink>}
            </div>
          </div>
        )}
      </header>

      <main id="main">
        {/* Hero */}
        <section className="relative overflow-hidden">
          <div className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[620px] bg-[radial-gradient(60%_60%_at_80%_0%,rgb(249_211_182/0.7),transparent_70%)]" aria-hidden />
          <div className="mx-auto grid max-w-6xl items-center gap-14 px-5 pb-20 pt-10 md:grid-cols-[1.1fr_0.9fr] md:pt-16">
            <div className="reveal">
              <span className="inline-flex items-center gap-2 rounded-full border border-brand-100 bg-white px-3.5 py-1.5 text-sm font-medium text-brand-700">
                <span className="size-2 rounded-full bg-brand-500" style={{ animation: 'pulse-ring 1.8s infinite' }} aria-hidden />
                {t('hero.badge')}
              </span>
              <h1 className="mt-5 text-[2.5rem] font-bold leading-[1.25] text-ink md:text-[3.5rem]">
                {t('hero.title.a')} <span className="text-brand-600">{t('hero.title.b')}</span>
              </h1>
              <p className="mt-5 max-w-xl text-lg leading-9 text-body md:text-xl">{t('hero.sub')}</p>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <ButtonLink to={user ? '/dashboard' : '/signup'} size="lg">
                  {user ? t('nav.dashboard') : t('hero.cta')} <Arrow size={18} aria-hidden />
                </ButtonLink>
                <a href="#how" className="inline-flex h-13 items-center rounded-xl px-5 font-semibold text-ink hover:bg-cream-2">{t('hero.secondary')}</a>
              </div>
              <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-body">
                {(['hero.p1', 'hero.p2', 'hero.p3'] as const).map((k) => (
                  <li key={k} className="inline-flex items-center gap-1.5"><CheckCircle2 size={16} className="text-ok" aria-hidden />{t(k)}</li>
                ))}
              </ul>
            </div>
            <div className="reveal" style={{ animationDelay: '0.15s' }}><PhoneDemo /></div>
          </div>
        </section>

        {/* Problem */}
        <section className="border-y border-line bg-white">
          <div className="mx-auto grid max-w-6xl gap-6 px-5 py-14 md:grid-cols-3">
            {(['problem.1', 'problem.2', 'problem.3'] as const).map((k, i) => (
              <div key={k} className="rounded-2xl bg-cream p-6">
                <p className="text-3xl font-bold text-brand-600 tabular">0{i + 1}</p>
                <p className="mt-3 text-lg leading-8 text-ink">{t(k)}</p>
              </div>
            ))}
          </div>
        </section>

        {/* How it works */}
        <section id="how" className="mx-auto max-w-6xl scroll-mt-20 px-5 py-20">
          <SectionTitle eyebrow={t('how.eyebrow')} title={t('how.title')} sub={t('how.sub')} />
          <ol className="mt-12 grid gap-5 md:grid-cols-4">
            {steps.map((s, i) => (
              <li key={s.title} className="relative rounded-2xl border border-line bg-white p-6 shadow-card">
                <span className="absolute end-5 top-5 text-5xl font-bold text-cream-2 tabular" aria-hidden>{i + 1}</span>
                <span className="grid size-11 place-items-center rounded-xl bg-brand-50 text-brand-600">{s.icon}</span>
                <h3 className="mt-4 text-lg font-semibold">{t(s.title)}</h3>
                <p className="mt-2 leading-7 text-body">{t(s.body)}</p>
              </li>
            ))}
          </ol>
        </section>

        {/* Features */}
        <section id="features" className="scroll-mt-20 bg-white py-20">
          <div className="mx-auto max-w-6xl px-5">
            <SectionTitle eyebrow={t('feat.eyebrow')} title={t('feat.title')} />
            <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {features.map((f) => (
                <article key={f.title} className="rounded-2xl border border-line bg-cream/60 p-6 transition-transform hover:-translate-y-0.5">
                  <span className="grid size-11 place-items-center rounded-xl bg-espresso text-cream">{f.icon}</span>
                  <h3 className="mt-4 text-lg font-semibold">{t(f.title)}</h3>
                  <p className="mt-2 leading-7 text-body">{t(f.body)}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Trust */}
        <section id="trust" className="scroll-mt-20 bg-espresso py-20 text-cream">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 md:grid-cols-2">
            <div>
              <p className="text-sm font-semibold text-brand-500">{t('trust.eyebrow')}</p>
              <h2 className="mt-2 text-3xl font-bold leading-tight text-cream md:text-4xl">{t('trust.title')}</h2>
              <p className="mt-4 text-lg leading-8 text-cream/75">{t('trust.sub')}</p>
            </div>
            <ul className="space-y-3">
              {trust.map((k) => (
                <li key={k} className="flex gap-3 rounded-2xl border border-white/10 bg-white/5 p-5">
                  <ShieldCheck className="mt-0.5 shrink-0 text-brand-500" size={22} aria-hidden />
                  <span className="leading-7 text-cream/90">{t(k)}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* CTA */}
        <section className="mx-auto max-w-4xl px-5 py-20 text-center">
          <h2 className="text-3xl font-bold leading-tight text-ink md:text-4xl">{t('cta.title')}</h2>
          <p className="mx-auto mt-4 max-w-xl text-lg leading-8 text-body">{t('cta.sub')}</p>
          <div className="mt-8 flex justify-center gap-3">
            <ButtonLink to={user ? '/dashboard' : '/signup'} size="lg">{user ? t('nav.dashboard') : t('hero.cta')} <Arrow size={18} aria-hidden /></ButtonLink>
          </div>
        </section>
      </main>

      <footer className="border-t border-line bg-white">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-5 py-8 text-sm text-muted sm:flex-row">
          <Logo />
          <p>{t('footer.note')}</p>
        </div>
      </footer>
    </div>
  );
}
