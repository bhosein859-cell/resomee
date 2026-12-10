"""Shared labels and per-resume presentation overrides for all exporters."""
from copy import deepcopy

LABELS = {"summary": "دربارهٔ من", "education": "تحصیلات", "experience": "تجربه و پروژه‌ها",
          "projects": "پروژه‌های شاخص", "certifications": "گواهی‌ها و دوره‌ها",
          "languages": "زبان‌ها", "links": "لینک‌های حرفه‌ای", "awards": "جوایز و افتخارات",
          "skills": "مهارت‌ها", "interests": "علایق", "volunteering": "فعالیت‌های داوطلبانه",
          "publications": "مقالات و انتشارات", "references": "معرف‌ها"}


def section_order(document, theme):
    """Honor the user's order, then append newly-added template sections safely."""
    preferred = document.get("presentation", {}).get("section_order", [])
    base = theme["section_order"]
    return [kind for kind in preferred if kind in base] + [kind for kind in base if kind not in preferred]


def visible_sections(document, theme):
    hidden = set(document.get("presentation", {}).get("hidden_sections", []))
    return [kind for kind in section_order(document, theme) if kind not in hidden]


def section_label(document, kind):
    custom = document.get("presentation", {}).get("section_titles", {}).get(kind, "").strip()
    return custom or LABELS[kind]


def effective_theme(document, theme):
    result = deepcopy(theme)
    accent = document.get("presentation", {}).get("accent", "")
    if accent:
        result["accent"] = accent
        if result.get("layout") in ("banner", "minimal"):
            result["header"] = accent
    return result
