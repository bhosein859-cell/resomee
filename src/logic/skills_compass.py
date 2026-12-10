"""Deterministic offline banks and writing guidance for the Skills Compass."""
from difflib import SequenceMatcher
import re
import unicodedata

SKILL_BANK = {
    "technical": ("تحلیل داده", "تحلیل آماری", "SQL", "Python", "مدیریت پایگاه داده", "اتوماسیون", "برنامه‌نویسی", "توسعهٔ وب", "آزمون نرم‌افزار", "امنیت اطلاعات", "مدل‌سازی", "هوش مصنوعی"),
    "tools": ("Excel", "Power BI", "Tableau", "Google Sheets", "Microsoft Office", "ERP", "SAP", "Jira", "Trello", "Figma", "Git", "AutoCAD"),
    "domain": ("مدیریت پروژه", "برنامه‌ریزی تولید", "کنترل موجودی", "زنجیرهٔ تأمین", "کنترل کیفیت", "مدیریت عملیات", "تحقیق در عملیات", "حسابداری", "بازاریابی", "فروش", "خدمات مشتری", "مدیریت محصول", "منابع انسانی", "پژوهش", "آموزش"),
    "soft": ("حل مسئله", "تفکر تحلیلی", "ارتباط مؤثر", "کار تیمی", "رهبری", "مذاکره", "مدیریت زمان", "سازگاری", "دقت و توجه به جزئیات", "ارائه و سخنرانی", "تصمیم‌گیری", "نگارش حرفه‌ای"),
}
SKILL_CATEGORIES = {"technical": "فنی", "tools": "ابزارها", "domain": "تخصصی / حوزه‌ای", "soft": "توانایی‌های نرم"}
INTEREST_BANK = (
    "حل مسئلهٔ پیچیده", "مدیریت پروژه", "تحلیل داده", "آموزش و مربی‌گری", "ساخت محصول جدید", "تعامل با مشتری",
    "بهبود فرایند", "پژوهش و کشف", "طراحی تجربهٔ کاربر", "رهبری تیم", "کار مستقل و عمیق", "کار بین‌رشته‌ای",
    "توسعهٔ کسب‌وکار", "کیفیت و استاندارد", "فناوری و نوآوری", "پایداری و اثر اجتماعی", "برنامه‌ریزی و اجرا", "منتورینگ",
)
VALUE_BANK = (
    "یادگیری مستمر", "مالکیت و استقلال", "کار تیمی", "شفافیت", "نوآوری", "تأثیرگذاری", "ثبات و امنیت", "تعادل کار و زندگی",
    "کیفیت و دقت", "خدمت به دیگران", "عدالت و احترام", "مسئولیت‌پذیری", "خلاقیت", "اعتماد", "رشد و پیشرفت", "انعطاف‌پذیری",
)

INTEREST_SKILLS = {
    "تحلیل داده": ("تحلیل داده", "Excel", "SQL", "Power BI", "تفکر تحلیلی"),
    "مدیریت پروژه": ("مدیریت پروژه", "Jira", "مدیریت زمان", "ارتباط مؤثر", "تصمیم‌گیری"),
    "حل مسئلهٔ پیچیده": ("حل مسئله", "تحقیق در عملیات", "تحلیل آماری", "تفکر تحلیلی"),
    "آموزش و مربی‌گری": ("آموزش", "ارائه و سخنرانی", "ارتباط مؤثر", "نگارش حرفه‌ای"),
    "تعامل با مشتری": ("خدمات مشتری", "مذاکره", "ارتباط مؤثر", "فروش"),
    "بهبود فرایند": ("مدیریت عملیات", "کنترل کیفیت", "تحلیل داده", "برنامه‌ریزی تولید"),
    "ساخت محصول جدید": ("مدیریت محصول", "Figma", "تحلیل داده", "کار بین‌رشته‌ای"),
    "رهبری تیم": ("رهبری", "کار تیمی", "مدیریت پروژه", "ارتباط مؤثر"),
}


def normalize(value):
    value = unicodedata.normalize("NFKC", str(value)).translate(str.maketrans("يك", "یک"))
    value = re.sub(r"\s+", " ", value).strip()
    return value.casefold()


def unique_items(items):
    result, seen = [], set()
    for item in items:
        if not isinstance(item, str):
            continue
        cleaned = " ".join(item.split())[:120]
        key = normalize(cleaned)
        if cleaned and key not in seen:
            result.append(cleaned)
            seen.add(key)
    return result


def blank_profile():
    return {"skills": [], "interests": [], "values": [], "custom_skills": [],
            "custom_interests": [], "custom_values": []}


def clean_profile(value):
    profile = blank_profile()
    if not isinstance(value, dict):
        return profile
    for key in profile:
        items = value.get(key, [])
        if isinstance(items, list):
            profile[key] = unique_items(items)[:100]
    return profile


def bank_for(category, skill_category=None, profile=None):
    profile = clean_profile(profile or {})
    if category == "skills":
        standard = list(SKILL_BANK.get(skill_category, ())) if skill_category else [x for group in SKILL_BANK.values() for x in group]
        return unique_items(standard + profile["custom_skills"])
    if category == "interests":
        return unique_items(list(INTEREST_BANK) + profile["custom_interests"])
    if category == "values":
        return unique_items(list(VALUE_BANK) + profile["custom_values"])
    raise ValueError("دسته‌بندی ناشناخته است.")


def find_suggestions(category, query, skill_category=None, profile=None, limit=8):
    needle = normalize(query)[:120]
    profile = clean_profile(profile or {})
    selected_key = {"skills": "skills", "interests": "interests", "values": "values"}[category]
    selected = {normalize(x) for x in profile[selected_key]}
    ranked = []
    for position, item in enumerate(bank_for(category, skill_category, profile)):
        if normalize(item) in selected:
            continue
        candidate = normalize(item)
        if not needle:
            score = 0
        elif needle in candidate:
            score = 3 + len(needle) / max(len(candidate), 1) if candidate.startswith(needle) else 2 + len(needle) / max(len(candidate), 1)
        elif len(needle) >= 3:
            # Offline fuzzy completion; compact forms handle queries such as "powerbi".
            compact_query, compact_candidate = needle.replace(" ", ""), candidate.replace(" ", "")
            ratio = max(SequenceMatcher(None, needle, candidate).ratio(),
                        SequenceMatcher(None, compact_query, compact_candidate).ratio())
            ratio = max(ratio, *(SequenceMatcher(None, token, candidate).ratio()
                                 for token in needle.split()))
            if ratio < 0.62:
                continue
            score = 1 + ratio
        else:
            continue
        ranked.append((score, position, item))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    return [item for _, _, item in ranked[:max(0, limit)]]


def toggle_choice(profile, category, item):
    profile = clean_profile(profile)
    key = {"skills": "skills", "interests": "interests", "values": "values"}[category]
    existing = next((x for x in profile[key] if normalize(x) == normalize(item)), None)
    if existing is not None:
        profile[key].remove(existing)
    else:
        profile[key].append(item.strip())
    return profile


def add_custom(profile, category, item):
    profile = clean_profile(profile)
    item = str(item or "").strip()
    if not item:
        return profile, False
    selected_key = {"skills": "skills", "interests": "interests", "values": "values"}[category]
    custom_key = {"skills": "custom_skills", "interests": "custom_interests", "values": "custom_values"}[category]
    if normalize(item) in {normalize(x) for x in profile[selected_key] + bank_for(category, profile=profile)}:
        return profile, False
    profile[custom_key].append(item)
    profile[selected_key].append(item)
    return profile, True


def replace_custom(profile, category, old_item, new_item):
    """Rename one user-defined bank item without disturbing its selection rank."""
    profile = clean_profile(profile)
    selected_key = {"skills": "skills", "interests": "interests", "values": "values"}[category]
    custom_key = {"skills": "custom_skills", "interests": "custom_interests", "values": "custom_values"}[category]
    old_key = normalize(old_item)
    new_item = " ".join(str(new_item or "").split())
    if not new_item or len(new_item) > 120:
        return profile, False
    index = next((i for i, item in enumerate(profile[custom_key]) if normalize(item) == old_key), -1)
    if index < 0:
        return profile, False
    new_key = normalize(new_item)
    if new_key == old_key:
        return profile, False
    other_bank = [item for item in bank_for(category, profile=profile) if normalize(item) != old_key]
    if new_key in {normalize(item) for item in other_bank}:
        return profile, False
    profile[custom_key][index] = new_item
    selected_index = next((i for i, item in enumerate(profile[selected_key]) if normalize(item) == old_key), -1)
    if selected_index >= 0:
        profile[selected_key][selected_index] = new_item
    return clean_profile(profile), True


def remove_custom(profile, category, item):
    """Delete a custom item from its local bank and its selected profile, if present."""
    profile = clean_profile(profile)
    selected_key = {"skills": "skills", "interests": "interests", "values": "values"}[category]
    custom_key = {"skills": "custom_skills", "interests": "custom_interests", "values": "custom_values"}[category]
    key = normalize(item)
    before = len(profile[custom_key])
    profile[custom_key] = [value for value in profile[custom_key] if normalize(value) != key]
    if len(profile[custom_key]) == before:
        return profile, False
    profile[selected_key] = [value for value in profile[selected_key] if normalize(value) != key]
    return profile, True


def move_priority(profile, category, item, delta):
    profile = clean_profile(profile)
    values = profile[category]
    old = next((i for i, value in enumerate(values) if normalize(value) == normalize(item)), -1)
    new = max(0, min(len(values) - 1, old + delta))
    if old >= 0 and new != old:
        values.insert(new, values.pop(old))
    return profile


def related_skills(profile, limit=10):
    """Suggest bank skills that map to selected interests, preserving their priority."""
    profile = clean_profile(profile)
    selected = {normalize(item) for item in profile["skills"]}
    relevant = []
    for interest in profile["interests"]:
        for skill in INTEREST_SKILLS.get(interest, ()):
            if normalize(skill) not in selected:
                relevant.append(skill)
    return unique_items(relevant)[:max(0, limit)]


def summary_drafts(profile):
    p = clean_profile(profile)
    skills = p["skills"][:4]
    interests = p["interests"][:2]
    values = p["values"][:2]
    if not skills and not interests and not values:
        return ["ابتدا چند مهارت، علاقه و ارزش کاری را در قطب‌نما انتخاب کنید."]
    skills_text = "، ".join(skills) or "[مهارت‌های مرتبط]"
    interests_text = " و ".join(interests) or "[حوزهٔ مورد علاقه]"
    values_text = " و ".join(values) or "[ارزش کاری]"
    return [
        f"[عنوان شغلی هدف] با توانمندی در {skills_text}. علاقه‌مند به {interests_text} و متعهد به {values_text}. نمونهٔ واقعی: [پروژه/دستاورد قابل اثبات].",
        f"متخصص [حوزه] با تمرکز بر {interests_text}؛ از {skills_text} برای حل [مسئلهٔ واقعی] استفاده می‌کنم و در کار به {values_text} پایبندم.",
        f"[عنوان/رشته] علاقه‌مند به {interests_text}، با مهارت‌های {skills_text}. به دنبال فرصت برای ایجاد [اثر واقعی] در محیطی با ارزش {values_text}.",
    ]


def recommendations(profile):
    p = clean_profile(profile)
    text = normalize(" ".join(p["skills"] + p["interests"] + p["values"]))
    if any(term in text for term in ("پژوهش", "آموزش", "پژوهشی", "research", "academic")):
        template = "classic"
        reason = "تمرکز علمی/آموزشی: تحصیلات و انتشارات را زودتر نشان دهید."
        order = ["summary", "education", "publications", "experience", "projects", "skills", "certifications", "languages"]
    elif any(term in text for term in ("محصول", "طراحی", "خلاق", "ساخت", "نوآوری", "product", "design")):
        template = "creative"
        reason = "گرایش محصول/طراحی: نمونه‌کار و پروژه را برجسته کنید."
        order = ["summary", "projects", "skills", "experience", "education", "certifications", "links"]
    elif any(term in text for term in ("رهبری", "مدیریت", "پروژه", "مالکیت", "تأثیر", "lead", "management")):
        template = "executive"
        reason = "گرایش مدیریت/مالکیت: دستاورد و مسئولیت را در ابتدای رزومه بیاورید."
        order = ["summary", "experience", "projects", "skills", "education", "awards", "certifications"]
    elif any(term in text for term in ("داده", "فنی", "sql", "python", "برنامه", "تحلیل", "data", "technical")):
        template = "ats"
        reason = "گرایش داده/فنی: قالب تک‌ستونی و مهارت‌های دقیق برای خوانایی ATS پیشنهاد می‌شود."
        order = ["summary", "skills", "experience", "projects", "education", "certifications", "languages"]
    else:
        template = "modern"
        reason = "پروفایل متوازن: قالب مدرن را با بخش‌های مرتبط و شواهد واقعی تکمیل کنید."
        order = ["summary", "experience", "skills", "projects", "education", "certifications", "languages"]
    return {"template": template, "reason": reason, "section_order": order}


def achievement_prompts(profile):
    p = clean_profile(profile)
    skills = p["skills"][:2] or ["[مهارت واقعی]"]
    interests = p["interests"][:1] or ["[حوزهٔ علاقه]"]
    values = p["values"][:1] or ["[ارزش کاری]"]
    return [
        f"برای [چالش واقعی در {interests[0]}]، با استفاده از {skills[0]}، [اقدام مشخص] انجام دادم تا [نتیجهٔ قابل اثبات]؛ با رویکرد {values[0]}.",
        f"در [پروژه/نقش واقعی]، {skills[-1]} را برای [مسئلهٔ مرتبط با {interests[0]}] به‌کار گرفتم؛ [دامنه یا سنجهٔ واقعی] را با تأکید بر {values[0]} بهبود دادم.",
    ]
