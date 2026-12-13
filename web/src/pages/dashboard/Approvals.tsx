import { ClipboardCheck } from 'lucide-react';
import { ApprovalItem } from '../../components/dashboard/shared';
import { EmptyState, Spinner } from '../../components/ui/ui';
import { api } from '../../lib/api';
import { useLocale } from '../../lib/i18n';
import { usePoll } from '../../lib/usePoll';

export default function Approvals() {
  const { t } = useLocale();
  const { data, loading, reload } = usePoll(api.approvals, 5000);
  if (loading && !data) return <div className="grid place-items-center py-24"><Spinner className="size-8" /></div>;
  const cards = data ?? [];
  return (
    <div className="space-y-5">
      <p className="max-w-2xl leading-7 text-body">{t('appr.intro')}</p>
      {cards.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-line-strong bg-white/60"><EmptyState icon={<ClipboardCheck size={22} />} title={t('appr.empty')} hint={t('appr.empty.h')} /></div>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          {cards.map((c) => <ApprovalItem key={c.approval_id} card={c} onDone={() => void reload()} />)}
        </div>
      )}
    </div>
  );
}
