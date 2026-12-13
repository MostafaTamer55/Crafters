import { ClipboardCheck, PackageX, Receipt, Wallet } from 'lucide-react';
import { Link } from 'react-router-dom';
import { ApprovalItem, BarChart, StatCard } from '../../components/dashboard/shared';
import { Badge, Card, CardHeader, EmptyState, Spinner } from '../../components/ui/ui';
import { api } from '../../lib/api';
import { dateTime, money, num, shortDay } from '../../lib/format';
import { useLocale } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';
import { useAuth } from '../../lib/auth';

export default function Overview() {
  const { t, locale } = useLocale();
  const { user } = useAuth();
  const summary = usePoll(api.summary, 15000);
  const approvals = usePoll(api.approvals, 6000);
  const orders = usePoll(api.orders, 15000);
  const oven = usePoll(api.oven, 30000);

  const s = summary.data;
  if (summary.loading && !s) return <div className="grid place-items-center py-24"><Spinner className="size-8" /></div>;

  const pending = approvals.data ?? [];
  const nextOven = (oven.data ?? []).filter((b) => new Date(b.slot_end) >= new Date()).slice(0, 4);
  const recent = (orders.data ?? []).slice(0, 5);
  const refresh = () => { void summary.reload(); void approvals.reload(); void orders.reload(); void oven.reload(); };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-ink">{t('ov.hello')} {user?.owner_name}</h2>
        <p className="mt-1 text-body">{pending.length > 0 ? `${t('ov.pending1')} ${num(pending.length, locale)} ${t('ov.pending2')}` : t('ov.clear')}</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard tone={pending.length ? 'brand' : 'neutral'} icon={<ClipboardCheck size={18} />} label={t('kpi.pending')} value={num(pending.length, locale)} hint={t('kpi.pending.h')} />
        <StatCard icon={<Receipt size={18} />} label={t('kpi.orders')} value={num(s?.orders_today ?? 0, locale)} hint={`${t('kpi.total')}: ${num(s?.orders_total ?? 0, locale)}`} />
        <StatCard icon={<Wallet size={18} />} label={t('kpi.revenue')} value={money(s?.revenue_today_jod ?? 0, locale)} hint={`${t('kpi.7d')}: ${money(s?.revenue_7d_jod ?? 0, locale)}`} />
        <StatCard tone={(s?.low_stock_count ?? 0) > 0 ? 'bad' : 'neutral'} icon={<PackageX size={18} />} label={t('kpi.low')} value={num(s?.low_stock_count ?? 0, locale)} hint={t('kpi.low.h')} />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_1.35fr]">
        <div className="space-y-6">
          <Card>
            <CardHeader title={t('ov.queue')} action={pending.length > 0 ? <Badge tone="brand">{num(pending.length, locale)}</Badge> : undefined} />
            <div className="space-y-4 p-5">
              {pending.length === 0 ? (
                <EmptyState icon={<ClipboardCheck size={22} />} title={t('appr.empty')} hint={t('appr.empty.h')} />
              ) : (
                pending.slice(0, 2).map((c) => <ApprovalItem key={c.approval_id} card={c} compact onDone={refresh} />)
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title={t('ov.oven')} action={<Link to="/dashboard/oven" className="text-sm font-medium text-brand-600 hover:underline">{t('ov.all')}</Link>} />
            {nextOven.length === 0 ? (
              <p className="px-5 pb-6 pt-4 text-sm text-muted">{t('oven.empty')}</p>
            ) : (
              <ul className="mt-3 divide-y divide-line px-5 pb-2">
                {nextOven.map((b) => (
                  <li key={b.event_id} className="py-3 text-sm">
                    <p className="font-medium text-ink">{b.customer_name}</p>
                    <p className="text-muted">{dateTime(b.slot_start, locale)} · {num(b.required_units, locale)} {t('oven.units')}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          {(s?.top_items.length ?? 0) > 0 && (
            <Card>
              <CardHeader title={t('ov.top')} />
              <ul className="mt-3 divide-y divide-line px-5 pb-2">
                {s!.top_items.map((i) => (
                  <li key={i.item_id} className="flex items-center justify-between py-3 text-sm">
                    <span className="text-ink">{i.name_ar}</span>
                    <span className="text-muted tabular">{num(i.qty, locale, 1)} · {money(i.revenue, locale)}</span>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
        <div className="space-y-6">
          <Card>
            <CardHeader title={t('ov.sales')} hint={t('ov.sales.h')} />
            <div className="px-5 pb-5 pt-4">
              <BarChart label={t('ov.sales')} locale={locale} data={(s?.series_7d ?? []).map((d) => ({ key: d.date, label: shortDay(d.date, locale), value: d.revenue_jod }))} />
            </div>
          </Card>

          <Card>
            <CardHeader title={t('ov.recent')} action={<Link to="/dashboard/orders" className="text-sm font-medium text-brand-600 hover:underline">{t('ov.all')}</Link>} />
            {recent.length === 0 ? (
              <EmptyState icon={<Receipt size={22} />} title={t('orders.empty')} hint={t('orders.empty.h')} />
            ) : (
              <ul className="mt-3 divide-y divide-line px-5 pb-2">
                {recent.map((o) => (
                  <li key={o.order_id} className="flex items-center justify-between gap-3 py-3">
                    <div className="min-w-0">
                      <p className="truncate font-medium text-ink">{o.customer_name || '-'} <span className="text-xs text-muted" dir="ltr">{o.order_id}</span></p>
                      <p className="text-sm text-muted">{dateTime(o.created_at, locale)}</p>
                    </div>
                    <span className="font-semibold text-ink tabular">{money(o.pricing.total_jod, locale)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

      </div>
    </div>
  );
}
