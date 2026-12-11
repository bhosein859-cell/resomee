"""Deterministic ATS / completeness report for an offline, honest resume."""
import re

_DIGIT = re.compile(r"[0-9۰-۹٠-٩٪%]")


def _as_list(value):
    return value if isinstance(value, list) else []


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def ats_report(document):
    """Tolerant report: incomplete or invalid input scores low instead of raising."""
    doc = document if isinstance(document, dict) else {}
    person = _as_dict(doc.get("personal"))
    experience_like = _as_list(doc.get("experience")) + _as_list(doc.get("projects"))
    descriptions = [str((_as_dict(i)).get("description", "")) for i in experience_like]
    quantified = any(_DIGIT.search(d) for d in descriptions)
    non_empty = [d for d in descriptions if d.strip()]
    long_enough = bool(non_empty) and len(non_empty) == len(descriptions) and all(len(d.strip()) >= 40 for d in non_empty)
    links = [_as_dict(i) for i in _as_list(doc.get("links"))]
    link_hosts = " ".join(str(i.get("url", "")).lower() for i in links)
    professional_profile = any(h in link_hosts for h in ("linkedin.com", "github.com", "gitlab.com", "behance.net", "dribbble.com", "http"))
    education = _as_list(doc.get("education"))
    skills = _as_list(doc.get("skills"))
    languages = _as_list(doc.get("languages"))
    summary = str(person.get("summary", ""))
    full_name = str(person.get("full_name", "")).strip()
    email = str(person.get("email", "")).strip()
    phone = str(person.get("phone", "")).strip()
    headline = str(person.get("headline", "")).strip()
    experience_like = doc["experience"] + doc["projects"]
    descriptions = [i.get("description", "") for i in experience_like]
    quantified = any(_DIGIT.search(d) for d in descriptions)
    long_enough = bool(descriptions) and all(len(d.strip()) >= 40 for d in descriptions if d.strip()) and any(d.strip() for d in descriptions)

    link_hosts = " ".join(link["url"].lower() for link in doc["links"])
    professional_profile = any(host in link_hosts for host in ("linkedin.com", "github.com", "gitlab.com", "behance.net", "dribbble.com", "http"))

    checks = [
        ("full_name", "نام و نام خانوادگی", 10, bool(full_name), "نام را در سربرگ بنویسید."),
        ("email", "ایمیل معتبر", 8, bool(email), "ایمیل حرفه‌ای (ترجیحاً شامل نام شما) اضافه کنید."),
        ("phone", "شماره تماس", 6, bool(phone), "یک شماره تماس در دسترس ثبت کنید."),
        ("headline", "عنوان حرفه‌ای / هدف شغلی", 6, bool(headline), "یک خط تیتر حرفه‌ای زیر نام اضافه کنید."),
        ("summary", "خلاصهٔ حرفه‌ای (حداقل ۴۰ نویسه)", 10, len(summary.strip()) >= 40, "خلاصه‌ای کوتاه از تجربه و هدف شغلی بنویسید."),
        ("experience", "حداقل یک تجربه یا پروژه", 10, bool(experience_like), "تجربه کاری، کارآموزی یا پروژهٔ دانشگاهی ثبت کنید."),
        ("education", "حداقل یک سابقهٔ تحصیلی", 6, bool(education), "مقطع، دانشگاه و بازهٔ زمانی تحصیل را وارد کنید."),
        ("skills", "حداقل پنج مهارت مرتبط", 10, len(skills) >= 5, "مهارت‌های واقعی و مرتبط با موقعیت را اضافه کنید."),
        ("quantified", "دستاورد کمّی (عدد/درصد) در شرح تجربه", 12, quantified, "فقط با شواهد واقعی، یک عدد مانند زمان، تعداد یا درصد اضافه کنید."),
        ("profile_link", "لینک حرفه‌ای (لینکدین/گیت‌هاب/سایت)", 8, professional_profile, "آدرس پروفایل حرفه‌ای خود را در بخش لینک‌ها ثبت کنید."),
        ("languages", "حداقل یک زبان با سطح تسلط", 4, bool(languages), "زبان و سطح تسلط (مثلاً B1/مادری) را مشخص کنید."),
        ("detail", "شرح‌های به‌اندازهٔ کافی دقیق", 10, long_enough, "برای هر تجربه/پروژه دست‌کم چند جملهٔ مشخص بنویسید."),
    ]
    earned = sum(weight for _, _, weight, ok, _ in checks if ok)
    total = sum(c[2] for c in checks)
    score = round(earned / total * 100)
    if score >= 85:
        grade = "عالی"
    elif score >= 70:
        grade = "خوب"
    elif score >= 50:
        grade = "متوسط"
    else:
        grade = "نیاز به تکمیل"
    failed = [{"label": label, "detail": hint} for _, label, _, ok, hint in checks if not ok]
    return {"score": score, "grade": grade,
            "checks": [{"label": label, "ok": ok} for _, label, _, ok, _ in checks],
            "advice": failed}
