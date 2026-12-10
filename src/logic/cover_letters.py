"""Offline cover-letter templates, closing bank, and bounded document model."""
import re

CLOSING_BANK = {
    "formal": {
        "fa": "از فرصتی برای گفت‌وگو دربارهٔ نقش {job_title} در {company} و توضیح اینکه چگونه می‌توانم به اولویت‌های تیم کمک کنم، استقبال می‌کنم.",
        "en": "I would welcome the opportunity to discuss the {job_title} role at {company} and how I could contribute to the team’s priorities.",
    },
    "modern": {
        "fa": "خوشحال می‌شوم در گفت‌وگویی کوتاه دربارهٔ نقش {job_title} در {company} و راه‌هایی که می‌توانم به تیم کمک کنم صحبت کنیم.",
        "en": "I’d be glad to have a brief conversation about the {job_title} role at {company} and where I could help the team move forward.",
    },
    "technical": {
        "fa": "مشتاقم دربارهٔ نیازهای تخصصی {company} برای نقش {job_title} و نحوهٔ مشارکت عملی خود در حل آن‌ها گفت‌وگو کنم.",
        "en": "I’d welcome a conversation about {company}’s technical needs for the {job_title} role and how I can contribute to solving them.",
    },
    "direct": {
        "fa": "برای گفت‌وگو دربارهٔ نقش {job_title} در {company} آماده‌ام؛ از بررسی درخواست من سپاسگزارم.",
        "en": "I’m available to discuss the {job_title} position at {company}. Thank you for considering my application.",
    },
}
CLOSING_STYLE_LABELS = {"formal": "رسمی سازمانی", "modern": "مدرن / استارتاپی",
                        "technical": "فنی و تخصصی", "direct": "کوتاه و مستقیم"}
LANGUAGES = ("fa", "en")


def blank_cover_letter(resume_id=None, language="fa"):
    language = language if language in LANGUAGES else "fa"
    return {"id": None, "resume_id": resume_id, "title": "نامهٔ پوششی جدید" if language == "fa" else "New cover letter",
            "language": language, "job_title": "", "company": "", "target_needs": "",
            "opening": "", "body": "", "closing_enabled": True, "closing_style": "formal", "closing": ""}


def validate_cover_letter(value):
    if not isinstance(value, dict):
        raise ValueError("ساختار نامهٔ پوششی نامعتبر است.")
    result = blank_cover_letter()
    letter_id = value.get("id")
    if letter_id is not None:
        if not isinstance(letter_id, str) or len(letter_id) > 100:
            raise ValueError("شناسهٔ نامه نامعتبر است.")
        result["id"] = letter_id
    resume_id = value.get("resume_id")
    if resume_id is not None and (not isinstance(resume_id, str) or len(resume_id) > 100):
        raise ValueError("رزومهٔ پیوندشده نامعتبر است.")
    result["resume_id"] = resume_id
    language = value.get("language", "fa")
    if not isinstance(language, str) or language not in LANGUAGES:
        raise ValueError("زبان نامه باید فارسی یا انگلیسی باشد.")
    result["language"] = language
    limits = {"title": 150, "job_title": 180, "company": 180, "target_needs": 1500,
              "opening": 5000, "body": 10000, "closing": 4000}
    for key, limit in limits.items():
        raw = value.get(key, result.get(key, ""))
        if not isinstance(raw, str) or len(raw) > limit:
            raise ValueError(f"فیلد {key} باید متن و حداکثر {limit} نویسه باشد.")
        result[key] = raw.strip()
    if not result["title"]:
        raise ValueError("برای نامه عنوانی انتخاب کنید.")
    style = value.get("closing_style", "formal")
    if not isinstance(style, str) or style not in CLOSING_BANK:
        raise ValueError("سبک پایان‌بندی ناشناخته است.")
    result["closing_style"] = style
    enabled = value.get("closing_enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("وضعیت بخش پایانی نامعتبر است.")
    result["closing_enabled"] = enabled
    return result


def closing_text(style="formal", language="fa", job_title="", company=""):
    if (not isinstance(style, str) or style not in CLOSING_BANK
            or not isinstance(language, str) or language not in LANGUAGES):
        raise ValueError("سبک یا زبان پایان‌بندی ناشناخته است.")
    values = {"job_title": job_title.strip() or ("این موقعیت" if language == "fa" else "this position"),
              "company": company.strip() or ("سازمان شما" if language == "fa" else "your organization")}
    return CLOSING_BANK[style][language].format_map(values)


def closing_bank(language="fa", job_title="", company=""):
    return {style: closing_text(style, language, job_title, company) for style in CLOSING_BANK}


def render_variables(text, job_title="", company=""):
    """Replace known optional tokens; leave unknown user-authored braces untouched."""
    values = {"job_title": job_title.strip() or "[عنوان شغلی]",
              "company": company.strip() or "[نام شرکت/سازمان]"}
    return re.sub(r"\{(job_title|company)\}", lambda match: values[match.group(1)], text or "")


def default_paragraphs(resume, compass_profile=None, job_title="", company="", language="fa", target_needs=""):
    """Create an editable, evidence-safe starting point from local resume data."""
    person = (resume or {}).get("personal", {})
    skills = list((resume or {}).get("skills", []))[:4]
    interests = list((resume or {}).get("interests", []))[:2]
    values = list((compass_profile or {}).get("values", []))[:2]
    roles = [item.get("role", "") for item in (resume or {}).get("experience", []) if item.get("role")]
    projects = [item.get("name", "") for item in (resume or {}).get("projects", []) if item.get("name")]
    evidence_labels = (roles + projects)[:2]
    job = job_title.strip() or ("[عنوان شغلی هدف]" if language == "fa" else "[target role]")
    org = company.strip() or ("[نام شرکت/سازمان]" if language == "fa" else "[company/organization]")
    skill_text = "، ".join(skills) if skills else ("[مهارت‌های مرتبط]" if language == "fa" else "[relevant skills]")
    interest_text = " و ".join(interests) if interests else ("[حوزهٔ مورد علاقه]" if language == "fa" else "[area of interest]")
    value_text = " و ".join(values) if values else ("[ارزش‌های کاری]" if language == "fa" else "[work values]")
    evidence_text = " و ".join(evidence_labels) if evidence_labels else ("[پروژه/تجربهٔ مرتبط]" if language == "fa" else "[relevant project/experience]")
    applicant = person.get("full_name", "").strip() or ("[نام شما]" if language == "fa" else "[your name]")
    need = target_needs.strip() or ("[نیاز کلیدی آگهی]" if language == "fa" else "[key need from the posting]")
    if language == "fa":
        opening = (f"با سلام، برای موقعیت {job} در {org} درخواست می‌دهم. تمرکز این نقش بر {need} "
                   "با تجربه و علاقهٔ من در [نقطهٔ اتصال واقعی] هم‌راستاست.")
        body = (f"برای پیوند دادن تجربهٔ {evidence_text} و مهارت‌هایی مانند {skill_text} با نیاز «{need}»، "
                "یک نمونهٔ واقعی بیاورید: در [پروژه/نقش مشخص]، [اقدام واقعی] انجام دادم و [نتیجهٔ قابل اثبات، بدون عددسازی] حاصل شد. "
                "این بخش را برای تکمیل روایت رزومه بنویسید، نه تکرار فهرست آن. "
                f"علاقه‌مندی‌ام به {interest_text} و اهمیت‌دادنم به {value_text} نیز می‌تواند دلیل تناسب من با این فرصت باشد.")
    else:
        opening = (f"Dear Hiring Team, I’m applying for the {job} role at {org}. The position’s focus on {need} "
                   "connects with my experience and interest in [genuine point of connection].")
        body = (f"To connect my experience in {evidence_text} and skills such as {skill_text} to “{need},” "
                "add one genuine example: in [specific project/role], I [real action] and [verifiable outcome]. "
                "Use this paragraph to complement, not repeat, the résumé. "
                f"My interest in {interest_text} and commitment to {value_text} are further reasons this opportunity appeals to me.")
    return {"title": (f"نامهٔ پوششی — {job_title}" if language == "fa" and job_title else
                       f"Cover letter — {job_title}" if language == "en" and job_title else
                       "نامهٔ پوششی جدید" if language == "fa" else "New cover letter"),
            "opening": opening, "body": body,
            "signature": applicant}


def sop_vs_cover_guide(language="fa"):
    if language == "en":
        return ("A job cover letter focuses on fit, evidence of value, and a clear invitation to interview or talk. "
                "An academic statement of purpose (SOP) instead explains research interests, faculty/program fit, and an academic path; "
                "do not use an interview-style CTA as its ending.")
    return ("نامهٔ پوششی شغلی بر تناسب با نقش، شواهد ارزش‌آفرینی و دعوت روشن به مصاحبه یا گفت‌وگو تمرکز دارد. "
            "انگیزه‌نامهٔ تحصیلی (SOP) به پرسش پژوهشی، تناسب با برنامه/استادان و مسیر آکادمیک می‌پردازد؛ "
            "پایان‌بندی دعوت به مصاحبهٔ شغلی را برای SOP کپی نکنید.")
