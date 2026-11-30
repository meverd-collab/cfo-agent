# CFO Agent — مدیر مالی

هسته محاسبات مالی قطعی و قابل‌آزمون است؛ گزارش‌نویسی با LLM اختیاری و به‌صورت پیش‌فرض خاموش است.

## قابلیت‌ها
- سود و زیان ماهانه و مقایسه با ماه قبل
- سرمایه در گردش: AR/AP، NWC، DSO/DIO/DPO، CCC، نسبت جاری و آنی
- مطالبات معوق و برآورد احتمالی وصول بر اساس سن بدهی
- پیش‌بینی جریان نقد ۱۳ هفته‌ای در سه سناریوی base/downside/upside
- هشدار نقدینگی GREEN/AMBER/RED و اقدامات پیشنهادی

## اجرا
داده‌های واقعی را در پوشه `data/` با چهار فایل قرار دهید: `balance.csv`, `ledger.csv`, `receivables.csv`, `payables.csv`.
```bash
python -m pip install -r requirements.txt
python main.py
```

متغیرهای اختیاری: `DATA_DIR` (پیش‌فرض data)، `OUTPUT_DIR` (پیش‌فرض output)، `AS_OF` (YYYY-MM-DD)، `REPORT_MONTH` (YYYY-MM)، `FAIL_ON_RED=1`.

خلاصه‌نویسی LLM پیش‌فرض خاموش است. فقط با `ENABLE_LLM_SUMMARY=1` و کلید API معتبر فعال می‌شود و ممکن است هزینه API داشته باشد.

## قرارداد CSV
- balance.csv: `as_of,cash,inventory,short_term_debt,min_cash_buffer,monthly_fixed_cash_costs,monthly_debt_service` (دقیقاً یک ردیف)
- ledger.csv: `date,type,category,amount`؛ type یکی از revenue,cogs,opex,interest,tax
- receivables.csv: `invoice_id,customer,amount,issue_date,due_date,status,paid_date`
- payables.csv: `bill_id,vendor,amount,issue_date,due_date,status,paid_date,flexible`

تاریخ‌ها YYYY-MM-DD و مبالغ نامنفی و عددی باشند. همه مبالغ باید از یک ارز و مقیاس باشند؛ تبدیل ارز پشتیبانی نمی‌شود.

## محدودیت‌ها
احتمال وصول و سناریوها فرض تحلیلی‌اند، نه تضمین وصول یا پیش‌بینی قطعی. فروش آینده بر مبنای متوسط ۹۰ روز اخیر است و فصلی‌بودن یا قراردادهای آتی را لحاظ نمی‌کند. داده‌های نمونه ریشه مخزن، داده واقعی کسب‌وکار نیستند. این ابزار جایگزین حسابدار رسمی یا مشاور مالی نیست.

## تست
`python -m pytest -q`؛ تست‌ها آفلاین‌اند و API مصرف نمی‌کنند.
