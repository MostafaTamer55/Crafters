import { Check, Mic, X } from 'lucide-react';
import { useLocale } from '../../lib/i18n';

const bars = [6, 14, 9, 20, 12, 26, 16, 10, 22, 14, 8, 18, 24, 12, 7, 15, 20, 9, 13, 6];

/** A static, faithful mock of the Telegram flow: voice note, quote, owner approval card. */
export function PhoneDemo() {
  const { t } = useLocale();
  return (
    <div className="relative mx-auto w-[310px] max-w-full" aria-label={t('demo.aria')} role="img">
      <div className="absolute -inset-6 -z-10 rounded-[3rem] bg-brand-100/60 blur-2xl" aria-hidden />
      <div className="overflow-hidden rounded-[2.2rem] border-[7px] border-espresso bg-[#f2e8d8] shadow-pop">
        <div className="flex items-center gap-2.5 bg-espresso px-4 py-3 text-cream">
          <span className="grid size-8 place-items-center rounded-full bg-brand-500 text-sm font-bold">M</span>
          <div className="leading-tight">
            <p className="text-sm font-semibold">{t('demo.bot')}</p>
            <p className="text-[11px] text-cream/60">{t('demo.online')}</p>
          </div>
        </div>

        <div className="flex flex-col gap-2.5 px-3 py-4 text-[13px] leading-6">
          <div className="ms-auto flex max-w-[85%] items-center gap-2.5 rounded-2xl rounded-ee-sm bg-[#dcf3c6] px-3 py-2.5">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-ok text-white"><Mic size={15} aria-hidden /></span>
            <div className="flex h-7 items-center gap-[2px]" dir="ltr" aria-hidden>
              {bars.map((h, i) => (
                <span
                  key={i}
                  className="w-[3px] rounded-full bg-ok/80"
                  style={{ height: h, animation: `wave 1.${(i % 5) + 2}s ease-in-out ${i * 0.06}s infinite`, transformOrigin: 'center' }}
                />
              ))}
            </div>
            <span className="text-[11px] text-ok/80 tabular" dir="ltr">0:08</span>
          </div>

          <p className="ms-auto max-w-[85%] rounded-xl bg-white/70 px-3 py-1.5 text-[12px] text-muted">{t('demo.transcript')}</p>

          <div className="max-w-[88%] rounded-2xl rounded-es-sm bg-white px-3 py-2.5 shadow-sm">
            <p className="text-ink">{t('demo.reply')}</p>
            <div className="mt-2 space-y-1 border-t border-line pt-2 text-[12px]">
              <div className="flex justify-between"><span>{t('demo.line1')}</span><span className="tabular">15.00</span></div>
              <div className="flex justify-between"><span>{t('demo.line2')}</span><span className="tabular">11.00</span></div>
              <div className="flex justify-between text-muted"><span>{t('demo.delivery')}</span><span className="tabular">3.50</span></div>
              <div className="flex justify-between border-t border-line pt-1 font-semibold text-ink"><span>{t('demo.total')}</span><span className="tabular">29.50</span></div>
            </div>
          </div>

          <div className="mt-1 rounded-2xl border border-brand-100 bg-brand-50 p-3">
            <p className="text-[12px] font-semibold text-brand-700">{t('demo.ownerCard')}</p>
            <p className="mt-0.5 text-[12px] text-body">{t('demo.ownerLine')}</p>
            <div className="mt-2.5 flex gap-2">
              <span className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-ok py-1.5 text-[12px] font-semibold text-white"><Check size={13} aria-hidden />{t('demo.approve')}</span>
              <span className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-bad/30 bg-white py-1.5 text-[12px] font-semibold text-bad"><X size={13} aria-hidden />{t('demo.reject')}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
