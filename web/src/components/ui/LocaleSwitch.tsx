import { Languages } from 'lucide-react';
import { useLocale } from '../../lib/i18n';

export function LocaleSwitch({ dark = false }: { dark?: boolean }) {
  const { locale, setLocale } = useLocale();
  return (
    <button
      type="button"
      onClick={() => setLocale(locale === 'ar' ? 'en' : 'ar')}
      className={`inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm font-medium transition-colors ${
        dark ? 'text-cream/80 hover:bg-white/10' : 'text-body hover:bg-cream-2'
      }`}
      aria-label={locale === 'ar' ? 'Switch to English' : 'التبديل إلى العربية'}
    >
      <Languages size={16} aria-hidden />
      {locale === 'ar' ? 'EN' : 'عربي'}
    </button>
  );
}
