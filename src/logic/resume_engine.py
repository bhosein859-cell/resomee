"""Versioned, bounded data model shared by DB, import and all exporters."""
from copy import deepcopy
import json
import re
from config import MAX_BACKUP_BYTES, TEMPLATES_DIR

PERSONAL_FIELDS = ("full_name", "headline", "email", "phone", "city", "summary")
EDUCATION_FIELDS = ("degree", "institution", "period", "description")
EXPERIENCE_FIELDS = ("role", "organization", "period", "description")
EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def templates():
    return {p.stem: json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(TEMPLATES_DIR.glob("*.json"))}


def blank_resume():
    return {"id": None, "title": "رزومهٔ من", "template": "classic",
            "personal": dict.fromkeys(PERSONAL_FIELDS, ""),
            "education": [], "experience": [], "skills": []}


def _text(value, label, limit=1000):
    if not isinstance(value, str):
        raise ValueError(f"{label}: مقدار باید متن باشد.")
    value = value.strip()
    if len(value) > limit:
        raise ValueError(f"{label}: حداکثر {limit} نویسه مجاز است.")
    if any(ord(c) < 32 and c not in "\n\t\r" for c in value):
        raise ValueError(f"{label}: نویسهٔ کنترلی نامعتبر است.")
    return value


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
    for kind, fields in (("education", EDUCATION_FIELDS), ("experience", EXPERIENCE_FIELDS)):
        items = data.get(kind, [])
        if not isinstance(items, list) or len(items) > 50:
            raise ValueError("برای هر بخش حداکثر ۵۰ مورد مجاز است.")
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("ساختار سوابق نامعتبر است.")
            clean = {f: _text(item.get(f, ""), f, 8000 if f == "description" else 250) for f in fields}
            if any(clean.values()):
                if not clean[fields[0]]:
                    raise ValueError("عنوان مقطع یا سمت شغلی را وارد کنید.")
                doc[kind].append(clean)
    skills = data.get("skills", [])
    if not isinstance(skills, list) or len(skills) > 100:
        raise ValueError("حداکثر ۱۰۰ مهارت مجاز است.")
    doc["skills"] = list(dict.fromkeys(_text(s, "مهارت", 100) for s in skills if s != ""))
    doc["skills"] = [s for s in doc["skills"] if s]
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
        raise ValueError("فایل پشتیبان باید حداکثر ۲ مگابایت باشد.")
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
        experience=[{"role": "پروژهٔ درسی کنترل موجودی", "organization": "پروژهٔ دانشگاهی", "period": "۱۴۰۴", "description": "تحلیل داده‌های نمونهٔ موجودی در Excel و تدوین پیشنهاد برای تعیین نقطهٔ سفارش مجدد. این رزومه صرفاً نمونه است و سوابق آن باید با اطلاعات واقعی جایگزین شود."}],
        skills=["Excel", "تحقیق در عملیات", "کنترل موجودی", "کار تیمی"])
    return deepcopy(doc)
