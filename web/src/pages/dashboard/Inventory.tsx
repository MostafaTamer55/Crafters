import { Package } from 'lucide-react';
import { useState } from 'react';
import { Badge, Card, EmptyState, Spinner } from '../../components/ui/ui';
import { api } from '../../lib/api';
import { money, num } from '../../lib/format';
import { useLocale } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';

export default function Inventory() {
  const { t, locale } = useLocale();
  const { data, loading } = usePoll(api.inventory, 20000);
  const [onlyLow, setOnlyLow] = useState(false);
  if (loading && !data) return <div className="grid place-items-center py-24"><Spinner className="size-8" /></div>;
  const all = data ?? [];
  const rows = onlyLow ? all.filter((r) => r.status !== 'ok') : all;
  const low = all.filter((r) => r.status !== 'ok').length;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-body">{low > 0 ? `${num(low, locale)} ${t('inv.lowCount')}` : t('inv.allGood')}</p>
        <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-ink">
          <input type="checkbox" checked={onlyLow} onChange={(e) => setOnlyLow(e.target.checked)} className="size-4 accent-[var(--color-brand-600)]" />
          {t('inv.onlyLow')}
        </label>
      </div>
      <Card>
        {rows.length === 0 ? (
          <EmptyState icon={<Package size={22} />} title={t('inv.empty')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs font-semibold text-muted">
                  <th className="px-5 py-3.5 text-start">{t('inv.item')}</th>
                  <th className="px-3 py-3.5 text-start">{t('inv.qty')}</th>
                  <th className="hidden px-3 py-3.5 text-start sm:table-cell">{t('inv.level')}</th>
                  <th className="hidden px-3 py-3.5 text-start md:table-cell">{t('inv.cost')}</th>
                  <th className="px-3 py-3.5 text-start">{t('orders.status')}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const cap = Math.max(r.reorder_threshold * 4, r.available_qty, 1);
                  const pct = Math.min(100, Math.round((r.available_qty / cap) * 100));
                  const bar = r.status === 'ok' ? 'bg-ok' : r.status === 'low' ? 'bg-warn' : 'bg-bad';
                  return (
                    <tr key={r.ingredient_id} className="border-t border-line">
                      <td className="px-5 py-3.5 font-medium text-ink">{locale === 'ar' ? r.name_ar : r.name_en}</td>
                      <td className="px-3 py-3.5 tabular">{num(r.available_qty, locale, 2)} <span className="text-muted">{r.unit}</span></td>
                      <td className="hidden w-48 px-3 py-3.5 sm:table-cell">
                        <div className="h-2 overflow-hidden rounded-full bg-line" role="presentation"><div className={`h-full rounded-full ${bar}`} style={{ width: `${pct}%` }} /></div>
                      </td>
                      <td className="hidden px-3 py-3.5 text-muted tabular md:table-cell">{money(r.unit_cost_jod, locale)} / {r.unit}</td>
                      <td className="px-3 py-3.5">
                        <Badge tone={r.status === 'ok' ? 'ok' : r.status === 'low' ? 'warn' : 'bad'}>{t(r.status === 'ok' ? 'inv.ok' : r.status === 'low' ? 'inv.low' : 'inv.out')}</Badge>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
