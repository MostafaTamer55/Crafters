# النشر: Vercel (التطبيق) + Supabase (قاعدة البيانات)

الشكل النهائي: مشروع Vercel واحد يخدم الواجهة (React) والـ API (FastAPI) والـ webhook بتاع تليجرام،
وكل البيانات (الطلبات، الموافقات، الحسابات، الفواتير PDF) في Postgres على Supabase.

## 1) Supabase

1. أنشئ مشروعًا جديدًا. احفظ كلمة سر قاعدة البيانات.
2. من زر **Connect** انسخ رابط **Transaction pooler** (المنفذ 6543) واستبدل `[YOUR-PASSWORD]` بكلمة السر.
   هذا هو `DATABASE_URL`.
3. لا تنشئ جداول يدويًا: التطبيق ينشئها تلقائيًا عند أول طلب، ويفعّل عليها Row Level Security
   حتى لا يصل لها أحد عبر مفتاح الـ anon العام.

## 2) Vercel

1. ارفع المشروع على GitHub ثم **Add New → Project** واختر الـ repo (Root Directory = جذر المشروع)،
   أو من مجلد المشروع شغّل `npx vercel`.
2. الإعدادات جاهزة في `vercel.json` (بناء الواجهة، تشغيل `api/index.py`، المهلة 60 ثانية).
3. أضف Environment Variables (Production):

| المتغير | القيمة |
|---|---|
| `DATABASE_URL` | رابط Transaction pooler من Supabase |
| `DASHBOARD_JWT_SECRET` | أي نص عشوائي طويل |
| `LLM_PRIMARY_PROVIDER` / `SANDBASE_API_KEY` | نفس قيم `.env` |
| `ELEVENLABS_API_KEY` | نفس قيمة `.env` |
| `TELEGRAM_BOT_TOKEN` | توكن البوت |
| `OWNER_TELEGRAM_CHAT_ID` | رقم محادثة المالك |
| `TELEGRAM_MODE` | `webhook` |
| `TELEGRAM_WEBHOOK_SECRET` | أي نص عشوائي طويل (نفسه في `.env` المحلي) |

4. اضغط Deploy.

## 3) ربط بوت تليجرام

بعد أول نشر ناجح (من جهازك، و`.env` فيه التوكن والسر):

```
python scripts/set_webhook.py https://YOUR-APP.vercel.app/webhook/telegram
```

للرجوع للتشغيل المحلي بالـ polling: `python scripts/set_webhook.py --delete`.
لا تشغّل polling محليًا والـ webhook مفعّل في نفس الوقت.

## 4) تجربة

- افتح `https://YOUR-APP.vercel.app` ثم أنشئ حسابًا.
- بيانات تجريبية على قاعدة Supabase: ضع `DATABASE_URL` في `.env` المحلي ثم `python scripts/seed_demo.py`.
- الفحص: `https://YOUR-APP.vercel.app/health`.

## ملاحظات

- Vercel لا يحتفظ بملفات بين الطلبات؛ لذلك الفاتورة تُحفظ داخل قاعدة البيانات وتُقدَّم من `/api/invoices/...`.
- الحد الأقصى لتنفيذ الدالة 60 ثانية (طلب نموذج الذكاء الاصطناعي المعتاد أقل بكثير).
- نقاط الـ API القديمة (`/api/approvals`, `/api/orders`, `/api/chat`...) ما زالت بدون تسجيل دخول.
  قبل أي استخدام حقيقي يجب تأمينها.
- لا تضع المفاتيح في الكود أو في المحادثات؛ مكانها Environment Variables فقط.
