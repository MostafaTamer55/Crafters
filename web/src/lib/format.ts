import type { Locale } from './i18n';

export function money(value: number, locale: Locale): string {
  const n = new Intl.NumberFormat(locale === 'ar' ? 'ar-JO-u-nu-latn' : 'en-JO', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value || 0);
  return locale === 'ar' ? `${n}\u00a0د.أ` : `JOD\u00a0${n}`;
}

export function num(value: number, locale: Locale, digits = 0): string {
  return new Intl.NumberFormat(locale === 'ar' ? 'ar-JO-u-nu-latn' : 'en-JO', {
    maximumFractionDigits: digits,
  }).format(value || 0);
}

export function dateTime(iso: string | null | undefined, locale: Locale): string {
  if (!iso) return '-';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '-';
  return new Intl.DateTimeFormat(locale === 'ar' ? 'ar-JO-u-nu-latn' : 'en-GB', {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Amman',
  }).format(d);
}

export function shortDay(iso: string, locale: Locale): string {
  const d = new Date(`${iso}T12:00:00`);
  return new Intl.DateTimeFormat(locale === 'ar' ? 'ar-JO-u-nu-latn' : 'en-GB', { weekday: 'short' }).format(d);
}
