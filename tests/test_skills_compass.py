from database import Database
from logic.skills_compass import (
    add_custom, achievement_prompts, clean_profile, find_suggestions, move_priority,
    recommendations, related_skills, remove_custom, replace_custom, summary_drafts, toggle_choice,
)
from logic.resume_engine import blank_resume
from ui.app import ResumeForgeApp
from ui.theme import configure_theme


class FakePage:
    def __init__(self):
        self.controls = []
        self.dialogs = []
        self.web = False
        self.platform = None

    def add(self, control):
        self.controls.append(control)

    def update(self):
        pass

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)

    def pop_dialog(self):
        self.dialogs.pop()


def test_local_bank_search_custom_items_and_deduplication():
    profile = clean_profile({"skills": ["Excel", "  excel  "]})
    assert profile["skills"] == ["Excel"]
    assert "Power BI" in find_suggestions("skills", "power")
    assert "Python" in find_suggestions("skills", "Pythn")
    assert "Excel" not in find_suggestions("skills", "", profile=profile)
    suggestions = find_suggestions("interests", "تحلیل")
    assert "تحلیل داده" in suggestions

    profile, added = add_custom(profile, "skills", "مدیریت کیفیت")
    assert added and profile["skills"][-1] == "مدیریت کیفیت"
    profile, added = add_custom(profile, "skills", "مدیریت کیفیت")
    assert not added
    profile, edited = replace_custom(profile, "skills", "مدیریت کیفیت", "مدیریت کیفیت آماری")
    assert edited and profile["skills"][-1] == "مدیریت کیفیت آماری"
    profile, edited = replace_custom(profile, "skills", "مدیریت کیفیت آماری", "Excel")
    assert not edited  # a built-in entry cannot be shadowed by a custom alias
    profile, removed = remove_custom(profile, "skills", "مدیریت کیفیت آماری")
    assert removed and "مدیریت کیفیت آماری" not in profile["skills"]
    profile, removed = remove_custom(profile, "skills", "missing")
    assert not removed


def test_priorities_recommendations_and_truthful_drafts():
    profile = clean_profile({"skills": ["SQL", "تحلیل داده"], "interests": ["پژوهش و کشف"], "values": ["شفافیت"]})
    profile = move_priority(profile, "skills", "تحلیل داده", -1)
    assert profile["skills"] == ["تحلیل داده", "SQL"]
    assert recommendations(profile)["template"] == "classic"
    related = related_skills({"interests": ["تحلیل داده"], "skills": ["SQL"]})
    assert related[0] == "تحلیل داده" and "Excel" in related and "SQL" not in related
    assert all("[" in draft and "]" in draft for draft in summary_drafts(profile))
    assert all("[نتیجهٔ قابل اثبات]" in prompt or "[دامنه یا سنجهٔ واقعی]" in prompt
               for prompt in achievement_prompts(profile))


def test_skills_compass_covers_more_than_operations_and_supports_sector_recommendations():
    from logic.skills_compass import bank_for
    domains = bank_for("skills", "domain")
    assert "پرستاری" in domains and "حقوق" in domains and "بازاریابی" in domains
    assert "توسعهٔ نرم‌افزار" in bank_for("interests")
    assert "طراحی تجربهٔ کاربر" in bank_for("skills", "technical")

    technology = recommendations({"skills": ["Python"], "interests": ["توسعهٔ نرم‌افزار"]})
    health = recommendations({"skills": ["پرستاری"], "interests": ["سلامت و مراقبت از بیمار"]})
    creative = recommendations({"skills": ["Figma"], "interests": ["طراحی گرافیک و هنر"]})
    assert technology["template"] == "ats"
    assert health["template"] == "classic"
    assert creative["template"] == "creative"


def test_profile_persists_in_local_database(tmp_path):
    db = Database(tmp_path / "resume.db")
    profile = {"skills": ["Excel", "تحلیل داده"], "interests": ["بهبود فرایند"],
               "values": ["کیفیت و دقت"], "custom_skills": ["ابزار اختصاصی"]}
    db.save_skills_compass_profile(profile)
    assert db.get_skills_compass_profile() == clean_profile(profile)
    assert db.get_skills_compass_profile() == clean_profile(profile)


def test_compass_ui_return_and_apply_workflows(tmp_path):
    import flet as ft

    page = FakePage()
    configure_theme(page)
    db = Database(tmp_path / "resume.db")
    app = ResumeForgeApp(page, db)
    profile = clean_profile({"skills": ["SQL", "تحلیل داده"], "interests": ["تحلیل داده"]})
    db.save_skills_compass_profile(profile)

    app.show_skills_compass()
    assert app.mode == "skills_compass"
    assert isinstance(app.compass_tabs, ft.Tabs)
    app.return_from_skills_compass()
    assert app.mode == "home"

    app.new_resume()
    app.show_skills_compass()
    app.return_from_skills_compass()
    assert app.mode == "editor"
    app.show_skills_compass()
    app.apply_compass_recommendation(recommendations(profile), profile)
    assert app.mode == "editor"
    assert app.editor.template.value == "ats"
    assert app.editor.skills_field.value.splitlines()[:2] == profile["skills"]
    assert app.editor.interests_field.value.splitlines() == profile["interests"]

    app.show_skills_compass()
    app.apply_compass_summary("[عنوان شغلی هدف]؛ نمونهٔ واقعی: [دستاورد قابل اثبات].")
    assert app.mode == "editor"
    assert app.editor.personal["summary"].value.startswith("[عنوان")
    app.show_skills_compass()
    app.apply_compass_phrase("[اقدام واقعی] به [نتیجهٔ قابل اثبات] انجامید.")
    assert app.mode == "editor"
    assert app.editor.records["experience"][-1]["description"].value.startswith("[اقدام")


def test_custom_bank_items_can_be_renamed_and_deleted_from_ui(tmp_path):
    import flet as ft

    page = FakePage()
    configure_theme(page)
    db = Database(tmp_path / "resume.db")
    profile = clean_profile({"skills": ["ابزار داخلی"], "custom_skills": ["ابزار داخلی"]})
    db.save_skills_compass_profile(profile)
    app = ResumeForgeApp(page, db)
    app.show_skills_compass()

    def controls_of(root):
        yield root
        for child in getattr(root, "controls", []) or []:
            yield from controls_of(child)
        content = getattr(root, "content", None)
        if content is not None and not isinstance(content, str):
            yield from controls_of(content)

    edit = next(control for control in controls_of(app.content.content)
                if isinstance(control, ft.IconButton) and control.tooltip == "ویرایش مورد دلخواه")
    edit.on_click(None)
    dialog = page.dialogs[-1]
    dialog.content.value = "بهبود فرایند داخلی"
    dialog.actions[-1].on_click(None)
    saved = db.get_skills_compass_profile()
    assert saved["skills"] == ["بهبود فرایند داخلی"]
    assert saved["custom_skills"] == ["بهبود فرایند داخلی"]

    app.show_skills_compass()
    delete = next(control for control in controls_of(app.content.content)
                  if isinstance(control, ft.IconButton) and control.tooltip == "حذف مورد از بانک شخصی")
    delete.on_click(None)
    saved = db.get_skills_compass_profile()
    assert saved["skills"] == [] and saved["custom_skills"] == []


def test_compass_from_editor_returns_to_same_unsaved_resume(tmp_path):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    doc = blank_resume()
    doc["personal"]["full_name"] = "نام آزمایشی"
    app.edit(doc)
    editor = app.editor
    app.show_skills_compass()
    assert app.editor is editor
    app.return_from_skills_compass()
    assert app.mode == "editor" and app.editor is editor
