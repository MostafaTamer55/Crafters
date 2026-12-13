import { AlertTriangle, Check, MapPin, Store, X } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, ApiError, type ApprovalCard } from '../../lib/api';
import { dateTime, money, num } from '../../lib/format';
import { useLocale } from '../../lib/i18n';
import { Badge, Button } from '../ui/ui';

export function StatCard({ label, value, hint, tone = 'neutral', icon }: { label: string; value: string; hint?: string; tone?: 'neutral' | 'brand' | 'bad'; icon: React.ReactNode }) {
  const ring = tone === 'brand' ? 'bg-brand-50 text-brand-600' : tone === 'bad' ? 'bg-bad-bg text-bad' : 'bg-cream-2 text-body';
  return (
    <div className="rounded-[var(--radius-card)] border border-line bg-white p-5 shadow-card">
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-muted">{label}</p>
        <span className={`grid size-9 place-items-center rounded-xl ${ring}`}>{icon}</span>
      </div>
      <p className="mt-3 text-[1.9rem] font-bold leading-none text-ink tabular">{value}</p>
      {hint && <p className="mt-2 text-sm text-muted">{hint}</p>}
    </div>
  );
}

export function ApprovalItem({ card, onDone, compact = false }: { card: ApprovalCard; onDone: () => void; compact?: boolean }) {
  const { t, locale } = useLocale();
  const [busy, setBusy] = useState<'approve' | 'reject' | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function decide(action: 'approve' | 'reject') {
    setBusy(action);
    setError(null);
    try {
      await api.decide(card.approval_id, action);
      onDone();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 409 ? t('appr.already') : t('err.generic'));
      if (e instanceof ApiError && e.status === 409) onDone();
    } finally {
      setBusy(null);
    }
  }

  const name = (l: { name_ar: string; name_en: string }) => (locale === 'ar' ? l.name_ar : l.name_en);
  const short = card.inventory && card.inventory.shortages.length > 0;

  return (
    <article className="rounded-2xl border border-line bg-white p-5 shadow-card">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span className="grid size-10 place-items-center rounded-full bg-brand-50 font-bold text-brand-700">{(card.customer_name || '?').trim().charAt(0)}</span>
          <div className="leading-tight">
            <p className="font-semibold text-ink">{card.customer_name || t('appr.customer')}</p>
            <p className="text-xs text-muted">{dateTime(card.created_at, locale)} · {card.channel}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {card.card_type === 'escalation' && <Badge tone="warn">{t('appr.escalation')}</Badge>}
          {card.allergy_warning && <Badge tone="bad">{t('appr.allergy')}</Badge>}
          {short ? <Badge tone="warn">{t('appr.shortage')}</Badge> : card.inventory && <Badge tone="ok">{t('appr.stockOk')}</Badge>}
        </div>
      </div>

      {card.lines.length > 0 && (
        <ul className="mt-4 divide-y divide-line rounded-xl border border-line">
          {card.lines.map((l, i) => (
            <li key={`${l.item_id}-${i}`} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
              <span className="text-ink">{name(l)} <span className="text-muted">× {num(l.quantity, locale, 2)}</span></span>
              <span className="whitespace-nowrap tabular">{money(l.line_total_jod, locale)}</span>
            </li>
          ))}
        </ul>
      )}

      {!compact && (
        <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
          <div className="flex items-start gap-2">
            {card.delivery_mode === 'pickup' ? <Store size={16} className="mt-0.5 text-muted" aria-hidden /> : <MapPin size={16} className="mt-0.5 text-muted" aria-hidden />}
            <div>
              <dt className="text-muted">{card.delivery_mode === 'pickup' ? t('appr.pickup') : t('appr.delivery')}</dt>
              <dd className="text-ink">{[card.delivery_zone, card.delivery_address].filter(Boolean).join(' - ') || '-'}</dd>
            </div>
          </div>
          {card.oven_slot && (
            <div>
              <dt className="text-muted">{t('appr.slot')}</dt>
              <dd className="text-ink">{dateTime(card.oven_slot.slot_start, locale)} {card.oven_slot.available ? '' : `(${t('appr.slotBusy')})`}</dd>
            </div>
          )}
        </dl>
      )}

      {card.allergy_warning && (
        <p className="mt-3 flex items-start gap-2 rounded-xl bg-bad-bg px-3.5 py-2.5 text-sm text-bad"><AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden />{card.allergy_warning}</p>
      )}
      {short && !compact && (
        <p className="mt-3 rounded-xl bg-warn-bg px-3.5 py-2.5 text-sm text-warn">
          {t('appr.missing')}: {card.inventory!.shortages.map((s) => `${name(s)} (${num(s.shortage_qty, locale, 2)} ${s.unit})`).join('، ')}
        </p>
      )}

      {card.pricing && (
        <div className="mt-4 flex flex-wrap items-end justify-between gap-3 border-t border-line pt-4">
          <div className="text-sm text-muted">
            <p>{t('appr.deposit')}: <span className="font-semibold text-ink tabular">{money(card.pricing.deposit_required_jod, locale)}</span></p>
            <p>{t('appr.delivery.fee')}: <span className="tabular">{money(card.pricing.delivery_fee_jod, locale)}</span></p>
          </div>
          <div className="text-end">
            <p className="text-xs text-muted">{t('appr.total')}</p>
            <p className="text-2xl font-bold text-ink tabular">{money(card.pricing.total_jod, locale)}</p>
          </div>
        </div>
      )}

      {error && <p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
      <div className="mt-4 flex gap-2.5">
        <Button className="flex-1 bg-ok hover:bg-[#3f7a4e] shadow-none" onClick={() => decide('approve')} disabled={busy !== null}>
          <Check size={18} aria-hidden />{busy === 'approve' ? '...' : t('appr.approve')}
        </Button>
        <Button variant="danger" className="flex-1" onClick={() => decide('reject')} disabled={busy !== null}>
          <X size={18} aria-hidden />{busy === 'reject' ? '...' : t('appr.reject')}
        </Button>
      </div>
      {compact && <Link to="/dashboard/approvals" className="mt-3 block text-center text-sm font-medium text-brand-600 hover:underline">{t('appr.details')}</Link>}
    </article>
  );
}

export function BarChart({ data, locale, label }: { data: { key: string; label: string; value: number }[]; locale: 'ar' | 'en'; label: string }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  const H = 150;
  return (
    <figure aria-label={label}>
      <div className="flex items-end gap-2.5 sm:gap-4" style={{ height: H + 28 }} dir="ltr">
        {data.map((d) => {
          const h = Math.max(d.value > 0 ? 6 : 2, Math.round((d.value / max) * H));
          return (
            <div key={d.key} className="group flex flex-1 flex-col items-center justify-end gap-1.5">
              <span className="text-[11px] font-semibold text-ink opacity-0 transition-opacity group-hover:opacity-100 tabular">{num(d.value, locale, 1)}</span>
              <div className={`w-full max-w-11 rounded-t-lg transition-all ${d.value > 0 ? 'bg-brand-500' : 'bg-line'}`} style={{ height: h }} title={`${d.label}: ${num(d.value, locale, 2)}`} />
              <span className="text-xs text-muted">{d.label}</span>
            </div>
          );
        })}
      </div>
    </figure>
  );
}
