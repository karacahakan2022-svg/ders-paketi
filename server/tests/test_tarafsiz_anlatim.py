"""K-001 (docs/karar-gunlugu.md): tarafsız anlatım kuralı bütün yazım talimatlarında bulunur."""
from app import prompts, sinav_prompts


def test_tarafsiz_anlatim_hafta_ve_sinav_talimatinda():
    for text in (prompts.SYSTEM, sinav_prompts.WRITER):
        assert prompts.TARAFSIZ_ANLATIM in text
    assert "eleştirilmez" in prompts.TARAFSIZ_ANLATIM
    for w in ("engel", "sorun", "yük", "yetersiz", "ağır", "pahalı"):
        assert w in prompts.TARAFSIZ_ANLATIM.lower()
