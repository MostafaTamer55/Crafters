import { CalendarClock } from 'lucide-react';
import { Card, EmptyState, Spinner } from '../../components/ui/ui';
import { api } from '../../lib/api';
import { num } from '../../lib/format';
import { useLocale } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';

const MAX_UNITS = 6;

export default function Oven() {
  const { t, locale } = useLocale();
  const { data, loading } = usePoll(api.oven, 20000);
  if (loading && !data) return <div className="grid place-items-center py-24"><Spinner className="size-8" /></div>;
  const rows = data ?? [];
  if (rows.length === 0) {
    return <Card><EmptyState icon={<CalendarClock size={22} />} title={t('oven.empty')} hint={t('oven.empty.h')} /></Card>;
  }
  const dayFmt = new Intl.DateTimeFormat(locale === 'ar' ? 'ar-JO-u-nu-latn' : 'en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Asia/Amman' });
  const timeFmt = new Intl.DateTimeFormat(locale === 'ar' ? 'ar-JO-u-nu-latn' : 'en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Amman' });
  const groups = new Map<string, typeof rows>();
  for (const b of rows) {
    const k = dayFmt.format(new Date(b.slot_start));
    groups.set(k, [...(groups.get(k) ?? []), b]);
  }
  return (
    <div className="space-y-6">
      {[...groups.entries()].map(([day, items]) => (
        <Card key={day}>
          <h2 className="px-5 pt-5 text-lg font-semibold text-ink">{day}</h2>
          <ul className="mt-3 divide-y divide-line px-5 pb-2">
            {items.map((b) => (
              <li key={b.event_id} className="grid gap-3 py-4 sm:grid-cols-[150px_1fr_160px] sm:items-center">
                <p className="font-semibold text-ink tabular" dir="ltr">{timeFmt.format(new Date(b.slot_start))} - {timeFmt.format(new Date(b.slot_end))}</p>
                <div>
                  <p className="font-medium text-ink">{b.customer_name}</p>
                  <p className="text-sm text-muted">{b.summary}</p>
                </div>
                <div aria-label={`${num(b.required_units, locale)} / ${MAX_UNITS}`}>
                  <div className="flex gap-1" aria-hidden>
                    {Array.from({ length: MAX_UNITS }).map((_, i) => <span key={i} className={`h-2 flex-1 rounded-full ${i < b.required_units ? 'bg-brand-500' : 'bg-line'}`} />)}
                  </div>
                  <p className="mt-1 text-xs text-muted">{num(b.required_units, locale)} {t('oven.units')}</p>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      ))}
    </div>
  );
}
