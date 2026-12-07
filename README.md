# بوت TikTok DM ➜ طلبيات (Vaxaro)

البوت يجاوب الكليان في رسائل TikTok بالدارجة، يجمع: الاسم، الرقم (05/06/07)، الولاية، المنتوج (اللون/المقاس/الكمية)،
ومن بعد يبعث الطلبية لـ Vaxaro (ولا Google Sheet) باش العون يعيطلو.

## كيفاش يخدم
1. الكليان يبعث رسالة ➜ TikTok يبعثها للبوت (webhook).
2. البوت يستنى 4 ثواني (باش إذا بعث بزاف رسائل صغار يجاوب مرة وحدة).
3. Claude يكتب الرد بالدارجة ويستخرج المعلومات. الرقم يتأكد منو الكود (10 أرقام 05/06/07).
4. كي تكمل المعلومات ➜ تتسجل الطلبية وتتبعث لـ `ORDER_WEBHOOK_URL`.
5. إذا أنت جاوبت بيدك من تطبيق TikTok ➜ البوت يسكت في هديك المحادثة 24 ساعة.

## المتغيرات (تتحط في الاستضافة، ماشي في الكود)
| الاسم | واش هو |
|---|---|
| `ANTHROPIC_API_KEY` | مفتاح Claude من console.anthropic.com |
| `TIKTOK_APP_ID` / `TIKTOK_APP_SECRET` | من التطبيق تاعك في business-api.tiktok.com/portal/apps |
| `PUBLIC_URL` | رابط البوت (مثلا https://xxx.onrender.com) |
| `ADMIN_TOKEN` | كلمة سر طويلة (Render يولدها وحدو) |
| `ORDER_WEBHOOK_URL` | رابط Vaxaro (ولا Google Apps Script) اللي تستقبل الطلبيات |
| `ORDER_WEBHOOK_TOKEN` | اختياري، إذا Vaxaro يطلب مفتاح |

## الروابط
- `/privacy` و `/terms` ➜ حطهم في TikTok app (Privacy Policy URL / Terms URL)
- `/tiktok/callback` ➜ Redirect URL في TikTok app
- `/oauth/start?token=ADMIN_TOKEN` ➜ تربط حساب TikTok تاعك (مرة وحدة)
- `/admin/orders.csv?token=ADMIN_TOKEN` ➜ كل الطلبيات (حتى إذا Vaxaro ما وصلوش)

## السلعة
بدّل `catalog.yaml` (الأسماء، الأسعار، الألوان، المقاسات، سعر التوصيل). البوت ما يخترع حتى سعر.
