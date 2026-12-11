"""Versioned, bounded data model shared by DB, import and all exporters.

Schema v1 documents stay importable: missing v2 sections default to empty.
Photos are normalized by the editor to JPEG data URLs before they reach here.
"""
from copy import deepcopy
import base64
import binascii
import json
import re
from config import MAX_BACKUP_BYTES, MAX_PHOTO_BYTES, TEMPLATES_DIR

PERSONAL_FIELDS = ("full_name", "headline", "email", "phone", "city", "summary")
EDUCATION_FIELDS = ("degree", "institution", "field_of_study", "period", "gpa", "thesis", "description")
EXPERIENCE_FIELDS = ("role", "organization", "period", "description")
PROJECT_FIELDS = ("name", "period", "link", "description")
CERTIFICATION_FIELDS = ("title", "issuer", "period")
LANGUAGE_FIELDS = ("name", "level")
LINK_FIELDS = ("label", "url")
AWARD_FIELDS = ("title", "period")
VOLUNTEER_FIELDS = ("role", "organization", "period", "description")
PUBLICATION_FIELDS = ("title", "publication", "period", "link")
REFERENCE_FIELDS = ("name", "role", "organization", "email", "phone")
RECORD_FIELDS = {
    "education": EDUCATION_FIELDS,
    "experience": EXPERIENCE_FIELDS,
    "projects": PROJECT_FIELDS,
    "certifications": CERTIFICATION_FIELDS,
    "languages": LANGUAGE_FIELDS,
    "links": LINK_FIELDS,
    "awards": AWARD_FIELDS,
    "volunteering": VOLUNTEER_FIELDS,
    "publications": PUBLICATION_FIELDS,
    "references": REFERENCE_FIELDS,
}
LIST_FIELDS = ("skills", "interests")
RECORD_SECTIONS = tuple(RECORD_FIELDS)
ALL_SECTIONS = RECORD_SECTIONS + LIST_FIELDS
PHOTO_PREFIX = "data:image/jpeg;base64,"
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
LINK = re.compile(r"^(https?://[^\s/$.?#].[^\s]*|mailto:[^\s@]+@[^\s]+)$", re.IGNORECASE)
CONTROL_CHARS = dict.fromkeys((c for c in range(32) if c not in (9, 10, 13)), None)


def templates():
    return {p.stem: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(TEMPLATES_DIR.glob("*.json"))}


def blank_resume():
    return {"id": None, "title": "رزومهٔ من", "template": "classic", "photo": None,
            "presentation": {"section_order": [], "hidden_sections": [], "section_titles": {}, "accent": ""},
            "personal": dict.fromkeys(PERSONAL_FIELDS, ""),
            "education": [], "experience": [], "projects": [], "certifications": [],
            "languages": [], "links": [], "awards": [], "volunteering": [], "publications": [],
            "references": [], "skills": [], "interests": []}


def normalize_url(value, label):
    url = _text(value, label, 300)
    if not url:
        return ""
    scheme = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", url)
    if scheme and scheme.group(1).lower() not in ("http", "https", "mailto"):
        # An unknown scheme (e.g. javascript:) is never silently "fixed" or accepted.
        raise ValueError(f"{label}: نشانی باید با http:// یا https:// (یا mailto: برای ایمیل) آغاز شود.")
    if not scheme:
        url = "https://" + url
    if not LINK.fullmatch(url):
        raise ValueError(f"{label}: نشانی معتبر نیست (مثال: https://linkedin.com/in/you).")
    return url


def _text(value, label, limit=1000):
    if not isinstance(value, str):
        raise ValueError(f"{label}: مقدار باید متن باشد.")
    value = value.translate(CONTROL_CHARS).strip()
    if len(value) > limit:
        raise ValueError(f"{label}: حداکثر {limit} نویسه مجاز است.")
    return value


def _photo(value):
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not value.startswith(PHOTO_PREFIX):
        raise ValueError("عکس رزومه باید تصویر JPEG باشد؛ دوباره انتخاب کنید.")
    payload = value[len(PHOTO_PREFIX):]
    try:
        raw = base64.b64decode(payload, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("دادهٔ عکس معتبر نیست.") from None
    if len(raw) > MAX_PHOTO_BYTES:
        raise ValueError("حجم عکس بیش از حد مجاز است.")
    # JPEG SOI/EOI markers: cheap integrity check before it reaches exporters.
    if len(raw) < 4 or not raw.startswith(b"\xff\xd8\xff") or not raw.rstrip(b"\x00").endswith(b"\xff\xd9"):
        raise ValueError("محتوای عکس JPEG معتبر نیست.")
    return PHOTO_PREFIX + base64.b64encode(raw).decode("ascii")


def validate_resume(data):
    if not isinstance(data, dict):
        raise ValueError("ساختار رزومه باید یک شیء JSON باشد.")
    doc = blank_resume()
    rid = data.get("id")
    if rid is not None:
        doc["id"] = _text(rid, "شناسه", 100)
    doc["title"] = _text(data.get("title", ""), "عنوان", 150)
    if not doc["title"]:
        raise ValueError("عنوان رزومه الزامی است.")
    template = data.get("template", "classic")
    if not isinstance(template, str) or template not in templates():
        raise ValueError("قالب رزومه شناخته‌شده نیست.")
    doc["template"] = template
    doc["photo"] = _photo(data.get("photo"))
    raw_presentation = data.get("presentation", {})
    if not isinstance(raw_presentation, dict):
        raise ValueError("تنظیمات چیدمان رزومه نامعتبر است.")
    section_ids = {"summary", *ALL_SECTIONS}
    order = raw_presentation.get("section_order", [])
    hidden = raw_presentation.get("hidden_sections", [])
    titles = raw_presentation.get("section_titles", {})
    if not isinstance(order, list) or len(order) > len(section_ids) or any(not isinstance(k, str) or k not in section_ids for k in order):
        raise ValueError("ترتیب بخش‌های رزومه نامعتبر است.")
    if len(set(order)) != len(order):
        raise ValueError("یک بخش در ترتیب رزومه تکرار شده است.")
    if not isinstance(hidden, list) or len(hidden) > len(section_ids) or any(not isinstance(k, str) or k not in section_ids for k in hidden):
        raise ValueError("وضعیت نمایش بخش‌های رزومه نامعتبر است.")
    if not isinstance(titles, dict) or len(titles) > len(section_ids):
        raise ValueError("عنوان سفارشی بخش‌ها نامعتبر است.")
    clean_titles = {}
    for key, value in titles.items():
        if key not in section_ids:
            raise ValueError("کلید عنوان سفارشی ناشناخته است.")
        clean = _text(value, "عنوان بخش", 80)
        if clean:
            clean_titles[key] = clean
    accent = _text(raw_presentation.get("accent", ""), "رنگ سفارشی", 7)
    if accent and not re.fullmatch(r"#[0-9A-Fa-f]{6}", accent):
        raise ValueError("رنگ باید به قالب HEX مانند ‎#2563EB‎ باشد.")
    doc["presentation"] = {"section_order": list(order), "hidden_sections": list(dict.fromkeys(hidden)),
                            "section_titles": clean_titles, "accent": accent.upper()}
    personal = data.get("personal")
    if not isinstance(personal, dict):
        raise ValueError("اطلاعات شخصی نامعتبر است.")
    for field in PERSONAL_FIELDS:
        doc["personal"][field] = _text(personal.get(field, ""), field, 8000 if field == "summary" else 250)
    if not doc["personal"]["full_name"]:
        raise ValueError("نام و نام خانوادگی الزامی است.")
    email = doc["personal"]["email"]
    if email and not EMAIL.fullmatch(email):
        raise ValueError("فرمت ایمیل معتبر نیست.")
    for kind, fields in RECORD_FIELDS.items():
        items = data.get(kind, [])
        if not isinstance(items, list) or len(items) > 50:
            raise ValueError("برای هر بخش حداکثر ۵۰ مورد مجاز است.")
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("ساختار سوابق نامعتبر است.")
            clean = {}
            for f in fields:
                if f == "description":
                    limit = 8000
                elif kind == "education" and f in ("degree", "institution", "field_of_study", "period"):
                    limit = 500
                elif kind == "education" and f == "thesis":
                    limit = 2000
                elif kind == "education" and f == "gpa":
                    limit = 120
                else:
                    limit = 250
                clean[f] = normalize_url(item.get(f, ""), f) if f in ("url", "link") else _text(item.get(f, ""), f, limit)
            if kind == "education":
                courses = item.get("featured_courses", [])
                if not isinstance(courses, list) or len(courses) > 50:
                    raise ValueError("برای هر دورهٔ دانشگاهی حداکثر ۵۰ درس شاخص مجاز است.")
                clean_courses = []
                for course in courses:
                    if not isinstance(course, dict):
                        raise ValueError("ساختار درس شاخص نامعتبر است.")
                    clean_course = {
                        "name": _text(course.get("name", ""), "نام درس", 250),
                        "grade": _text(course.get("grade", ""), "نمره / سطح ارزیابی", 120),
                        "note": _text(course.get("note", ""), "توضیح درس", 2000),
                    }
                    if any(clean_course.values()):
                        if not clean_course["name"]:
                            raise ValueError("برای درس شاخص، نام درس را وارد کنید.")
                        clean_courses.append(clean_course)
                show_courses = item.get("show_courses", False)
                if not isinstance(show_courses, bool):
                    raise ValueError("وضعیت نمایش دروس شاخص نامعتبر است.")
                clean["featured_courses"] = clean_courses
                clean["show_courses"] = show_courses
            has_values = any(clean.get(field) for field in fields)
            if kind == "education":
                has_values = has_values or bool(clean_courses) or show_courses
            if has_values:
                if kind == "education":
                    if not any(clean.get(key) for key in ("institution", "degree", "field_of_study")):
                        raise ValueError("برای ثبت تحصیلات، دانشگاه، مقطع یا رشته را وارد کنید.")
                elif not clean.get(fields[0]):
                    raise ValueError("عنوان مورد را وارد کنید.")
                doc[kind].append(clean)
    for kind in LIST_FIELDS:
        limit = 100 if kind == "skills" else 30
        max_len = 100 if kind == "skills" else 80
        items = data.get(kind, [])
        if not isinstance(items, list) or len(items) > limit:
            raise ValueError(f"حداکثر {limit} مورد مجاز است.")
        doc[kind] = list(dict.fromkeys(_text(s, kind, max_len) for s in items))
        doc[kind] = [s for s in doc[kind] if s]
    for key in ("created_at", "updated_at"):
        if key in data:
            doc[key] = _text(data[key], key, 100)
    return doc


def export_json(document):
    doc = validate_resume(document)
    # Device-local IDs and timestamps are intentionally excluded for portable backups.
    for key in ("id", "created_at", "updated_at"):
        doc.pop(key, None)
    return json.dumps({"schema_version": 1, "resume": doc}, ensure_ascii=False, indent=2).encode("utf-8")


def import_json(payload):
    if not isinstance(payload, bytes) or len(payload) > MAX_BACKUP_BYTES:
        raise ValueError("فایل پشتیبان بیش از حد مجاز بزرگ است (حداکثر ۸ مگابایت).")
    try:
        data = json.loads(payload.decode("utf-8-sig"))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("فایل JSON معتبر نیست.") from exc
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise ValueError("نسخهٔ پشتیبان پشتیبانی نمی‌شود.")
    doc = validate_resume(data.get("resume"))
    doc["id"] = None  # Import is always a new document; never overwrite an existing record.
    for key in ("created_at", "updated_at"):
        doc.pop(key, None)
    return doc


def sample_resume():
    doc = blank_resume()
    doc.update(title="نمونهٔ مدیریت صنعتی", personal={
        "full_name": "سارا احمدی", "headline": "دانشجوی مدیریت صنعتی | برنامه‌ریزی و تحلیل عملیات",
        "email": "sara@example.com", "phone": "۰۹۱۲۱۲۳۴۵۶۷", "city": "تهران",
        "summary": "دانشجوی مدیریت صنعتی علاقه‌مند به بهبود فرایند، تحلیل داده و زنجیرهٔ تأمین. در جست‌وجوی فرصت کارآموزی برای به‌کارگیری دانش دانشگاهی در محیط تولیدی."},
        education=[{"degree": "کارشناسی مدیریت صنعتی", "institution": "دانشگاه نمونه", "period": "۱۴۰۲ — اکنون", "description": "دروس مرتبط: تحقیق در عملیات، کنترل موجودی، مدیریت تولید و کنترل کیفیت."}],
        experience=[{"role": "پروژهٔ درسی کنترل موجودی", "organization": "پروژهٔ دانشگاهی", "period": "۱۴۰۴", "description": "تحلیل داده‌های نمونهٔ موجودی در Excel و تدوین پیشنهاد برای تعیین نقطهٔ سفارش مجدد؛ کاهش زمان تحلیل گزارش‌ها از ۳ ساعت به ۲۰ دقیقه برای ۴۰ شناسنامهٔ کالا. این رزومه صرفاً نمونه است و سوابق آن باید با اطلاعات واقعی جایگزین شود."}],
        projects=[{"name": "سامانهٔ ردیابی موجودی انبار", "period": "۱۴۰۴", "link": "https://github.com/sara-ahmadi/inventory-tracker", "description": "طراحی پایگاه داده و داشبورد Excel برای پایش موجودی ۲۲۰ کالا با هشدار خودکار زمان سفارش مجدد."}],
        certifications=[{"title": "مسیر شش سیگما سطح سبز (نمونه)", "issuer": "آکادمی مدیریت", "period": "۱۴۰۴"}],
        languages=[{"name": "فارسی", "level": "مادری"}, {"name": "انگلیسی", "level": "B1 — متوسط"}],
        links=[{"label": "لینکدین", "url": "https://www.linkedin.com/in/sara-ahmadi"},
               {"label": "گیت‌هاب", "url": "https://github.com/sara-ahmadi"}],
        awards=[{"title": "رتبهٔ اول مسابقهٔ بهبود فرایند دانشگاه", "period": "۱۴۰۴"}],
        volunteering=[{"role": "همیار انجمن علمی", "organization": "انجمن مدیریت صنعتی دانشگاه نمونه", "period": "۱۴۰۳ — ۱۴۰۴", "description": "هماهنگی نشست‌های آموزشی و مستندسازی منابع مطالعاتی برای دانشجویان ورودی جدید."}],
        publications=[{"title": "مروری بر پیش‌بینی تقاضا در زنجیرهٔ تأمین", "publication": "نشریهٔ دانشجویی مدیریت", "period": "۱۴۰۴", "link": "https://example.com/article"}],
        references=[{"name": "در صورت درخواست ارائه می‌شود", "role": "", "organization": "", "email": "", "phone": ""}],
        skills=["Excel", "تحقیق در عملیات", "کنترل موجودی", "کار تیمی", "Power BI", "برنامه‌ریزی تولید"],
        interests=["مطالعهٔ سیستم‌های تولید", "تحلیل داده"])
    return deepcopy(doc)


def sample_resume_variants():
    """Return clearly labelled, cross-sector examples with placeholder evidence."""
    variants = [{
        "id": "industrial",
        "label": "مدیریت صنعتی و عملیات",
        "description": "نمونهٔ آموزشی موجود؛ قابل جایگزینی با اطلاعات واقعی.",
        "document": sample_resume(),
    }]

    profiles = [
        {
            "id": "technology", "label": "فناوری و نرم‌افزار", "template": "ats",
            "headline": "دانشجوی مهندسی کامپیوتر | توسعهٔ نرم‌افزار",
            "summary": "نمونهٔ آموزشی برای نقش نرم‌افزاری؛ مهارت‌ها و خروجی‌های واقعی خود را جایگزین کنید.",
            "degree": "کارشناسی مهندسی کامپیوتر", "field": "توسعهٔ نرم‌افزار",
            "role": "پروژهٔ دانشگاهی: برنامهٔ وب", "project": "نمونهٔ API مدیریت کارها",
            "skills": ["Python", "Git", "SQL", "آزمون نرم‌افزار", "کار تیمی"],
            "interests": ["توسعهٔ نرم‌افزار", "امنیت سایبری"],
            "description": "در [پروژهٔ واقعی]، [بخش مشخص] را با [زبان و ابزار واقعی] پیاده‌سازی کردم؛ [نتیجهٔ قابل تأیید] را وارد کنید.",
        },
        {
            "id": "creative", "label": "طراحی و صنایع خلاق", "template": "creative",
            "headline": "دانشجوی طراحی گرافیک | طراحی بصری و نمونه‌کار",
            "summary": "نمونهٔ آموزشی برای مسیر طراحی؛ پروژه‌ها، نقش فردی و پیوند نمونه‌کار را با واقعیت جایگزین کنید.",
            "degree": "کارشناسی طراحی گرافیک", "field": "طراحی ارتباطات بصری",
            "role": "پروژهٔ نمونه‌کار دانشگاهی", "project": "سامانهٔ هویت بصری (نمونه)",
            "skills": ["Figma", "Adobe Illustrator", "طراحی گرافیک", "ارائه و سخنرانی", "ارتباط مؤثر"],
            "interests": ["طراحی گرافیک و هنر", "تولید محتوا و نویسندگی"],
            "description": "برای [مخاطب/هدف واقعی]، [اثر مشخص] را با [ابزار واقعی] طراحی کردم؛ پیوند نمونه‌کار را در صورت وجود اضافه کنید.",
        },
        {
            "id": "academic", "label": "پژوهش و دانشگاه", "template": "classic",
            "headline": "دانشجوی پژوهش | روش تحقیق و تحلیل داده",
            "summary": "نمونهٔ آموزشی دانشگاهی؛ عنوان پژوهش، روش و یافته‌ها باید با اطلاعات تأییدشده جایگزین شوند.",
            "degree": "کارشناسی ارشد [رشتهٔ واقعی]", "field": "پژوهش دانشگاهی",
            "role": "دستیار پژوهشی (نمونه)", "project": "پروژهٔ پژوهشی [عنوان واقعی]",
            "skills": ["روش تحقیق", "تحلیل آماری", "نگارش دانشگاهی", "مدیریت داده"],
            "interests": ["علوم پایه و پژوهش دانشگاهی", "آموزش و طراحی یادگیری"],
            "description": "در [پژوهش واقعی]، [روش/ابزار] را به‌کار بردم؛ یافتهٔ قابل استناد و سهم خود را دقیق بنویسید.",
        },
        {
            "id": "business", "label": "بازاریابی و کسب‌وکار", "template": "modern",
            "headline": "دانشجوی بازاریابی | محتوا و ارتباط با مشتری",
            "summary": "نمونهٔ آموزشی کسب‌وکار؛ هیچ نتیجه یا شاخصی را بدون دادهٔ واقعی نگه ندارید.",
            "degree": "کارشناسی مدیریت بازرگانی", "field": "بازاریابی",
            "role": "پروژهٔ بازاریابی آموزشی", "project": "برنامهٔ محتوای یک برند (نمونه)",
            "skills": ["بازاریابی دیجیتال", "تولید محتوا", "تحلیل بازار", "خدمات مشتری", "Excel"],
            "interests": ["بازاریابی و ارتباطات", "فروش و مذاکره"],
            "description": "برای [مخاطب/محصول واقعی]، [فعالیت انجام‌شده] را اجرا کردم؛ نتیجه را فقط با آمار مستند گزارش کنید.",
        },
        {
            "id": "health", "label": "سلامت و خدمات درمانی", "template": "classic",
            "headline": "دانشجوی علوم سلامت | مراقبت و مستندسازی",
            "summary": "نمونهٔ آموزشی حوزهٔ سلامت؛ اطلاعات بیمار یا جزئیات محرمانه را هرگز وارد رزومه نکنید.",
            "degree": "کارشناسی [رشتهٔ سلامت]", "field": "مراقبت سلامت",
            "role": "کارآموزی آموزشی (نمونه)", "project": "پروژهٔ آموزشی ارتقای سلامت",
            "skills": ["مستندسازی سلامت", "ارتباط حرفه‌ای", "کار تیمی", "دقت و توجه به جزئیات"],
            "interests": ["سلامت و مراقبت از بیمار", "بهداشت عمومی"],
            "description": "در چارچوب آموزشی [فعالیت واقعی]، [مسئولیت مجاز و تأییدشده] را انجام دادم؛ هیچ دادهٔ شناسایی‌کننده‌ای درج نکنید.",
        },
    ]

    for profile in profiles:
        doc = blank_resume()
        doc.update({
            "title": f"نمونهٔ آموزشی — {profile['label']}",
            "template": profile["template"],
            "personal": {
                "full_name": "نام نمونه (جایگزین شود)",
                "headline": profile["headline"],
                "email": "name@example.com", "phone": "", "city": "",
                "summary": profile["summary"],
            },
            "education": [{"degree": profile["degree"], "institution": "دانشگاه نمونه (جایگزین شود)",
                           "field_of_study": profile["field"], "period": "[بازهٔ واقعی]",
                           "description": "این بخش فقط نمونه است؛ اطلاعات واقعی و قابل تأیید خود را وارد کنید."}],
            "experience": [{"role": profile["role"], "organization": "[سازمان/پروژهٔ واقعی]",
                             "period": "[بازهٔ واقعی]", "description": profile["description"]}],
            "projects": [{"name": profile["project"], "period": "[سال]", "link": "https://example.com/portfolio",
                          "description": profile["description"]}],
            "skills": list(profile["skills"]),
            "interests": list(profile["interests"]),
        })
        variants.append({"id": profile["id"], "label": profile["label"],
                         "description": "نمونهٔ کاملاً آموزشی؛ پیش از استفاده همهٔ جای‌خالی‌ها را با واقعیت جایگزین کنید.",
                         "document": validate_resume(doc)})
    return deepcopy(variants)
