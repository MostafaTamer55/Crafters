import { Eye, EyeOff } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { Button, Field, Spinner } from '../components/ui/ui';
import { ApiError } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useLocale } from '../lib/i18n';
import type { Dict } from '../lib/dictionary';
import { AuthLayout } from './AuthLayout';

export function authErrorKey(e: unknown): keyof Dict {
  if (e instanceof ApiError) {
    if (e.status === 0) return 'err.network';
    if (e.code === 'invalid_credentials') return 'err.credentials';
    if (e.code === 'email_taken') return 'err.emailTaken';
    if (e.code === 'rate_limited') return 'err.rate';
    if (e.code === 'invalid_email' || e.status === 422) return 'err.invalid';
  }
  return 'err.generic';
}

export default function Login() {
  const { t } = useLocale();
  const { user, login } = useAuth();
  const nav = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/dashboard';
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (user) return <Navigate to={from} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      nav(from, { replace: true });
    } catch (err) {
      setError(t(authErrorKey(err)));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      title={t('login.title')}
      sub={t('login.sub')}
      footer={<>{t('login.noAccount')} <Link to="/signup" className="font-semibold text-brand-600 hover:underline">{t('nav.signup')}</Link></>}
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        <Field label={t('f.email')} type="email" autoComplete="email" inputMode="email" dir="ltr" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="owner@bakery.jo" />
        <div className="relative">
          <Field label={t('f.password')} type={show ? 'text' : 'password'} autoComplete="current-password" dir="ltr" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <button type="button" onClick={() => setShow((s) => !s)} className="absolute right-3 top-[2.45rem] grid size-8 place-items-center rounded-md text-muted hover:bg-cream-2" aria-label={show ? t('f.hide') : t('f.show')}>
            {show ? <EyeOff size={18} /> : <Eye size={18} />}
          </button>
        </div>
        {error && <p role="alert" className="rounded-xl bg-bad-bg px-4 py-3 text-sm text-bad">{error}</p>}
        <Button type="submit" size="lg" className="w-full" disabled={busy || !email || !password}>
          {busy ? <Spinner className="border-white/40 border-t-white" /> : t('login.submit')}
        </Button>
      </form>
    </AuthLayout>
  );
}
