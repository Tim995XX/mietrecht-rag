"""Tests für die Sprachmodell-Steckdose, ohne echte Anfragen ins Internet."""

import pytest
import requests

from rag_projekt import llm
from rag_projekt.llm import Sprachmodell, lade_sprachmodell


@pytest.fixture(autouse=True)
def saubere_umgebung(monkeypatch):
    """Einstellungen aus der echten Umgebung dürfen die Tests nicht beeinflussen."""
    for name in ("LLM_ANBIETER", "LLM_MODELL", "LLM_PRUEFER_MODELL", "GROQ_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def _env(tmp_path, inhalt: str):
    datei = tmp_path / ".env"
    datei.write_text(inhalt)
    return datei


def test_groq_ist_voreinstellung(tmp_path):
    modell = lade_sprachmodell(_env(tmp_path, "GROQ_API_KEY=geheim\n"))
    assert modell.basis_url == "https://api.groq.com/openai/v1"
    assert modell.modell == "openai/gpt-oss-120b"
    assert modell.schluessel == "geheim"


def test_pruefer_ist_ein_anderes_modell(tmp_path):
    env = _env(tmp_path, "GROQ_API_KEY=geheim\n")
    assert lade_sprachmodell(env, pruefer=True).modell == "qwen/qwen3.8-27b"


def test_ollama_braucht_keinen_schluessel_und_modell_ist_einstellbar(tmp_path):
    modell = lade_sprachmodell(_env(tmp_path, "LLM_ANBIETER=ollama\nLLM_MODELL=gemma4:e4b\n"))
    assert modell.basis_url == "http://localhost:11434/v1"
    assert modell.modell == "gemma4:e4b"
    assert modell.schluessel is None


def test_fehlender_schluessel_gibt_verstaendlichen_fehler(tmp_path):
    with pytest.raises(RuntimeError, match="GROQ_API_KEY fehlt"):
        lade_sprachmodell(_env(tmp_path, "LLM_ANBIETER=groq\n"))


def test_unbekannter_anbieter(tmp_path):
    with pytest.raises(ValueError, match="Unbekannter LLM_ANBIETER"):
        lade_sprachmodell(_env(tmp_path, "LLM_ANBIETER=gibtsnicht\n"))


class _FalscheAntwort:
    def __init__(self, status_code=200, headers=None):
        self.status_code = status_code
        self.headers = headers or {}
        self.text = "Fehlertext des Anbieters"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Fehler")

    def json(self):
        return {"choices": [{"message": {"content": "Hallo!"}}]}


def test_antworte_schickt_openai_kompatible_anfrage(monkeypatch):
    gesendet = {}

    def falsches_post(url, headers, json, timeout):
        gesendet.update(url=url, headers=headers, json=json)
        return _FalscheAntwort()

    monkeypatch.setattr(llm.requests, "post", falsches_post)

    antwort = Sprachmodell("https://beispiel.de/v1", "testmodell", "geheim").antworte("Regeln", "Frage")

    assert antwort == "Hallo!"
    assert gesendet["url"] == "https://beispiel.de/v1/chat/completions"
    assert gesendet["headers"] == {"Authorization": "Bearer geheim"}
    assert gesendet["json"]["model"] == "testmodell"
    assert gesendet["json"]["messages"] == [
        {"role": "system", "content": "Regeln"},
        {"role": "user", "content": "Frage"},
    ]


@pytest.fixture
def wartezeiten(monkeypatch):
    """Ersetzt time.sleep, damit die Tests nicht wirklich warten."""
    gewartet = []
    monkeypatch.setattr(llm.time, "sleep", gewartet.append)
    return gewartet


def test_wartet_bei_limit_und_versucht_es_erneut(monkeypatch, wartezeiten):
    antworten = iter([_FalscheAntwort(429, {"retry-after": "7"}), _FalscheAntwort()])
    monkeypatch.setattr(llm.requests, "post", lambda *args, **kwargs: next(antworten))

    assert Sprachmodell("https://beispiel.de/v1", "testmodell").antworte("Regeln", "Frage") == "Hallo!"
    assert wartezeiten == [7.0]


def test_gibt_nach_letztem_versuch_auf(monkeypatch, wartezeiten):
    monkeypatch.setattr(llm.requests, "post", lambda *args, **kwargs: _FalscheAntwort(429))

    with pytest.raises(requests.HTTPError, match="429"):
        Sprachmodell("https://beispiel.de/v1", "testmodell").antworte("Regeln", "Frage")
    assert wartezeiten == [llm.STANDARD_WARTEZEIT] * (llm.MAX_VERSUCHE - 1)


def test_gibt_bei_sehr_langer_wartezeit_sofort_auf(monkeypatch, wartezeiten):
    antwort = _FalscheAntwort(429, {"retry-after": "3600"})  # z. B. Tageslimit erschöpft
    monkeypatch.setattr(llm.requests, "post", lambda *args, **kwargs: antwort)

    with pytest.raises(requests.HTTPError, match="429"):
        Sprachmodell("https://beispiel.de/v1", "testmodell").antworte("Regeln", "Frage")
    assert wartezeiten == []
