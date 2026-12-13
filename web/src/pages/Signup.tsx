import { Eye, EyeOff } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { Button, Field, Spinner } from '../components/ui/ui';
import { useAuth } from '../lib/auth';
import { useLocale } from '../lib/i18n';
import { AuthLayout } from './AuthLayout';
import { authErrorKey } from './Login';

function strength(pw: string): 0 | 1 | 2 | 3 {
  if (pw.length < 8) return pw.length ? 1 : 0;
  const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^a-zA-Z0-9]/].filter((r) => r.test(pw)).length;
  return pw.length >= 12 && kinds >= 3 ? 3 : kinds >= 2 ? 2 : 1;
}

export default function Signup() {
  const { t } = useLocale();
  const { user, signup } = useAuth();
  const nav = useNavigate();
  const [form, setForm] = useState({ bakery_name: '', owner_name: '', email: '', password: '' });
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const level = strength(form.password);

  if (user) return <Navigate to="/dashboard" replace />;

  const valid = form.bakery_name.trim().length >= 2 && form.owner_name.trim().length >= 2 && form.email.includes('@') && form.password.length >= 8;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signup(form);
      nav('/dashboard', { replace: true });
    } catch (err) {
      setError(t(authErrorKey(err)));
    } finally {
      setBusy(false);
    }
  }

  const labels = ['', t('pw.weak'), t('pw.fair'), t('pw.strong')];
  const colors = ['', 'bg-bad', 'bg-warn', 'bg-ok'];

  return (
    <AuthLayout
      title={t('signup.title')}
      sub={t('signup.sub')}
      footer={<>{t('signup.haveAccount')} <Link to="/login" className="font-semibold text-brand-600 hover:underline">{t('nav.login')}</Link></>}
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label={t('f.bakery')} value={form.bakery_name} onChange={set('bakery_name')} autoComplete="organization" required placeholder={t('f.bakeryPh')} />
        <Field label={t('f.owner')} value={form.owner_name} onChange={set('owner_name')} autoComplete="name" required />
        <Field label={t('f.email')} type="email" dir="ltr" inputMode="email" autoComplete="email" value={form.email} onChange={set('email')} required placeholder="owner@bakery.jo" />
        <div>
          <div className="relative">
            <Field label={t('f.password')} type={show ? 'text' : 'password'} dir="ltr" autoComplete="new-password" value={form.password} onChange={set('password')} required hint={t('pw.hint')} />
            <button type="button" onClick={() => setShow((s) => !s)} className="absolute right-3 top-[2.45rem] grid size-8 place-items-center rounded-md text-muted hover:bg-cream-2" aria-label={show ? t('f.hide') : t('f.show')}>
              {show ? <EyeOff size={18} /> : <Eye size={18} />}
            </button>
          </div>
          {level > 0 && (
            <div className="mt-2 flex items-center gap-2" aria-live="polite">
              <div className="flex flex-1 gap-1" aria-hidden>
                {[1, 2, 3].map((i) => <span key={i} className={`h-1.5 flex-1 rounded-full ${i <= level ? colors[level] : 'bg-line'}`} />)}
              </div>
              <span className="text-xs text-muted">{labels[level]}</span>
            </div>
          )}
        </div>
        {error && <p role="alert" className="rounded-xl bg-bad-bg px-4 py-3 text-sm text-bad">{error}</p>}
        <Button type="submit" size="lg" className="w-full" disabled={busy || !valid}>
          {busy ? <Spinner className="border-white/40 border-t-white" /> : t('signup.submit')}
        </Button>
      </form>
    </AuthLayout>
  );
}
