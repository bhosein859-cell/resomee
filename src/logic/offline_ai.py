"""Deterministic suggestions, not a language model. No network or invented metrics."""
import re
import unicodedata


def normalize(text):
    text = unicodedata.normalize("NFKC", text).translate(str.maketrans("يك", "یک"))
    return re.sub(r"\s+", " ", text.replace("\u200c", " ")).strip().casefold()


class OfflineAssistant:
    POWER_VERBS = ("تحلیل", "طراحی", "تدوین", "بهینه‌سازی", "پایش", "هماهنگی", "مستندسازی", "ارزیابی", "برنامه‌ریزی", "استانداردسازی")
    RULES = (
        (("مدیریت انبار", "انبارداری", "انبار"), "بهینه‌سازی فرایند انبارداری با تمرکز بر چیدمان، دقت ثبت موجودی و زمان دسترسی به اقلام."),
        (("کنترل موجودی", "موجودی"), "تحلیل الگوی مصرف و بررسی نقطهٔ سفارش مجدد برای پشتیبانی از کنترل موجودی."),
        (("برنامه ریزی تولید", "تولید"), "تدوین و پایش برنامهٔ تولید با درنظرگرفتن ظرفیت، منابع و اولویت سفارش‌ها."),
        (("کیفیت", "six sigma"), "پایش شاخص‌های کیفیت و تحلیل علل ریشه‌ای خطاها برای پیشنهاد اقدام اصلاحی."),
        (("زنجیره تامین", "تدارکات", "خرید"), "تحلیل فرایند تأمین و ارزیابی تأمین‌کنندگان بر اساس زمان تحویل، کیفیت و هزینه."),
        (("excel", "اکسل", "تحلیل داده"), "تحلیل داده‌های عملیاتی و تهیهٔ گزارش مدیریتی با استفاده از ابزارهای صفحه‌گسترده."),
        (("پروژه", "کنترل پروژه"), "مستندسازی فعالیت‌ها و پایش زمان‌بندی پروژه برای شناسایی انحراف از برنامه."),
        (("فرایند", "فرآیند", "lean"), "ترسیم جریان فرایند و شناسایی اتلاف‌ها برای پیشنهاد بهبود عملیات."),
        (("گزارش", "داشبورد"), "تدوین گزارش‌های تحلیلی و پایش شاخص‌های کلیدی عملکرد برای پشتیبانی از تصمیم‌گیری."),
        (("کار تیمی", "تیم"), "هماهنگی فعالیت‌های تیم و مستندسازی تصمیم‌ها برای پیگیری منظم اقدامات."),
    )
    SKILLS = ("Excel", "Power BI", "تحقیق در عملیات", "کنترل موجودی", "برنامه‌ریزی تولید", "Lean", "Six Sigma", "ERP", "SPC", "5S", "MRP", "تحلیل فرایند", "کنترل پروژه", "زنجیره تأمین", "SQL", "مدیریت کیفیت", "حل مسئله", "کار تیمی", "مستندسازی", "تحلیل داده")

    def suggest_improvement(self, text, category):
        if category not in ("experience", "skills"):
            raise ValueError("دسته‌بندی باید experience یا skills باشد.")
        if not isinstance(text, str):
            raise ValueError("ورودی باید متن باشد.")
        normalized = normalize(text)
        if category == "skills":
            # Whole skill comparison; 'SQL' is not hidden just because 'MySQL' exists.
            known = {normalize(s) for s in re.split(r"[,،;؛\n]+", text) if s.strip()}
            return [s for s in self.SKILLS if normalize(s) not in known][:12]
        if not normalized:
            return []
        matches = [suggestion for keywords, suggestion in self.RULES
                   if any(normalize(k) in normalized for k in keywords)]
        if matches:
            return list(dict.fromkeys(matches))[:4]
        for old, new in (("مسئول بودم", "مسئولیت"), ("کمک کردم", "مشارکت در"), ("کار کردم", "فعالیت در")):
            if old in text:
                return [text.replace(old, new)]
        return ["شرح خود را با یکی از افعال تحلیل، تدوین یا پایش آغاز کنید و روش انجام کار را بنویسید؛ نتیجهٔ کمی را فقط با شواهد واقعی اضافه کنید."]
