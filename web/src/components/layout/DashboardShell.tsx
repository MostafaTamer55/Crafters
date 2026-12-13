import { CalendarClock, ClipboardCheck, FlaskConical, LayoutDashboard, LogOut, Menu, Package, ReceiptText, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { NavLink, Navigate, Outlet, useLocation } from 'react-router-dom';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useLocale } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';
import { Logo } from '../ui/Logo';
import { LocaleSwitch } from '../ui/LocaleSwitch';
import { Spinner } from '../ui/ui';
import type { Dict } from '../../lib/dictionary';

const nav: { to: string; end?: boolean; icon: typeof LayoutDashboard; label: keyof Dict; badge?: boolean }[] = [
  { to: '/dashboard', end: true, icon: LayoutDashboard, label: 'dash.nav.overview' },
  { to: '/dashboard/approvals', icon: ClipboardCheck, label: 'dash.nav.approvals', badge: true },
  { to: '/dashboard/orders', icon: ReceiptText, label: 'dash.nav.orders' },
  { to: '/dashboard/oven', icon: CalendarClock, label: 'dash.nav.oven' },
  { to: '/dashboard/inventory', icon: Package, label: 'dash.nav.inventory' },
  { to: '/dashboard/try', icon: FlaskConical, label: 'dash.nav.try' },
];

export default function DashboardShell() {
  const { t } = useLocale();
  const { user, loading, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  const pending = usePoll(api.approvals, 8000);

  useEffect(() => setOpen(false), [loc.pathname]);

  if (loading) return <div className="grid min-h-screen place-items-center"><Spinner className="size-8" /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;

  const count = pending.data?.length ?? 0;
  const current = nav.find((n) => (n.end ? loc.pathname === n.to : loc.pathname.startsWith(n.to)));

  const sidebar = (
    <div className="flex h-full flex-col bg-espresso text-cream">
      <div className="flex h-[72px] items-center justify-between px-5">
        <Logo light />
        <button className="grid size-9 place-items-center rounded-lg hover:bg-white/10 lg:hidden" onClick={() => setOpen(false)} aria-label={t('nav.close')}><X size={20} /></button>
      </div>
      <nav className="flex-1 space-y-1 px-3 py-2" aria-label="dashboard">
        {nav.map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            className={({ isActive }) =>
              `flex h-11 items-center gap-3 rounded-xl px-3.5 text-[0.95rem] font-medium transition-colors ${
                isActive ? 'bg-brand-600 text-white shadow-[0_6px_16px_-8px_rgb(224_107_34/0.9)]' : 'text-cream/75 hover:bg-white/8 hover:text-cream'
              }`
            }
          >
            <n.icon size={19} aria-hidden />
            <span className="flex-1">{t(n.label)}</span>
            {n.badge && count > 0 && <span className="grid min-w-6 place-items-center rounded-full bg-cream px-1.5 text-xs font-bold text-brand-700 tabular">{count}</span>}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-3 border-t border-white/10 p-4">
        <div className="flex items-center gap-3 rounded-xl bg-white/5 p-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-500 font-bold text-white">{user.bakery_name.trim().charAt(0)}</span>
          <div className="min-w-0 flex-1 leading-tight">
            <p className="truncate text-sm font-semibold">{user.bakery_name}</p>
            <p className="truncate text-xs text-cream/60">{user.owner_name}</p>
          </div>
          <button onClick={logout} className="grid size-9 place-items-center rounded-lg text-cream/70 hover:bg-white/10 hover:text-cream" aria-label={t('nav.logout')} title={t('nav.logout')}><LogOut size={18} /></button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[264px_1fr]">
      <aside className="sticky top-0 hidden h-screen lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-black/50" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 start-0 w-[280px] shadow-pop">{sidebar}</div>
        </div>
      )}
      <div className="min-w-0">
        <header className="sticky top-0 z-30 flex h-[72px] items-center gap-3 border-b border-line bg-cream/90 px-4 backdrop-blur sm:px-8">
          <button className="grid size-10 place-items-center rounded-lg hover:bg-cream-2 lg:hidden" onClick={() => setOpen(true)} aria-label={t('nav.menu')}><Menu size={22} /></button>
          <h1 className="flex-1 truncate text-xl font-bold text-ink">{current ? t(current.label) : ''}</h1>
          <LocaleSwitch />
        </header>
        <main className="mx-auto max-w-[1280px] px-4 py-6 sm:px-8 sm:py-8"><Outlet /></main>
      </div>
    </div>
  );
}
