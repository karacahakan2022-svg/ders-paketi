"""Hocanın kendi kuralları: profilde saklanır, her üretim talimatına eklenir."""
import pytest
from pydantic import ValidationError

from app import odev, prompts, sinav_prompts
from app.profile import RULE_MAX, RULES_MAX, CourseProfile, rules_block

COURSE = {"code": "DİY402", "name_tr": "Yatçılık", "name_en": "Yachting", "term": "2027 Bahar"}
RULES = ["Her konuyu Türkiye'den bir örnekle anlat.", "  ", "Sınavda hesap sorusu üçte biri geçmesin."]


def test_rules_block():
    assert rules_block({}) == ""
    assert rules_block({"rules": ["", "  "]}) == ""
    b = rules_block({"rules": RULES})
    assert b.startswith("ÖĞRETİM ELEMANININ KURALLARI")
    assert "- Her konuyu Türkiye'den bir örnekle anlat." in b
    assert b.count("\n- ") == 2  # boş kural atlanır


def test_profile_limits():
    assert CourseProfile().rules == []
    CourseProfile(rules=["a"] * RULES_MAX)
    with pytest.raises(ValidationError):
        CourseProfile(rules=["a"] * (RULES_MAX + 1))
    with pytest.raises(ValidationError):
        CourseProfile(rules=["a" * (RULE_MAX + 1)])


def test_rules_reach_every_writer():
    prof = CourseProfile(rules=RULES).model_dump()
    st = {"slides_per_week": 10, "narration": "standart", "treatment": "dengeli", "density": "orta", "refs_placement": "son_sayfa"}
    texts = [
        prompts.build_writer(COURSE, prof, 3, st, "tr", "", "", ""),
        sinav_prompts.build_writer(COURSE, prof, {"1": 2}, ["tr"], {"1": "x"}, ""),
        odev.build_user(COURSE, prof, next(iter(odev.KINDS)), {"team": 1, "duration": 4}, {"1": "x"}, "tr", ""),
    ]
    for t in texts:
        assert "ÖĞRETİM ELEMANININ KURALLARI" in t and "Sınavda hesap sorusu" in t
    empty = CourseProfile().model_dump()
    assert "KURALLARI" not in prompts.build_writer(COURSE, empty, 3, st, "tr", "", "", "")
