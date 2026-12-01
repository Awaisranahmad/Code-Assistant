"""Tests for Code-Assistant (Universal AI Content Detector).

Stdlib unittest only — no network, no API key, no Streamlit server.
Run from the repo root:

    python -m unittest discover -s tests -v

The heavy/UI imports (streamlit, groq, PyPDF2, python-docx, pandas,
plotly, numpy) are stubbed in sys.modules before app.py is imported,
exactly like the tests for the other Streamlit repos in this rotation.
"""
import io
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.pop("GROQ_API_KEY", None)


# ---------- stubs ----------

class _Dummy:
    """Accepts any attribute access / call; works as a context manager."""
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        return _Dummy()

    def __getattr__(self, name):
        return _Dummy()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _StreamlitStub:
    def __init__(self):
        self.secrets = {}

    def set_page_config(self, *args, **kwargs):
        pass

    def title(self, *args, **kwargs):
        pass

    def text_area(self, *args, **kwargs):
        return ""

    def file_uploader(self, *args, **kwargs):
        return None

    def button(self, *args, **kwargs):
        return False

    def columns(self, n):
        return [_Dummy() for _ in range(n)]

    def __getattr__(self, name):
        return _Dummy()


class RateLimitError(Exception):
    pass


class _GroqStub:
    def __init__(self, api_key=None):
        self.api_key = api_key
        self.chat = _Dummy()


class _FakeDF:
    def to_string(self):
        return "csv text"


def _mod(name, **attrs):
    m = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(m, key, value)
    sys.modules[name] = m
    return m


sys.modules["streamlit"] = _StreamlitStub()
sys.modules["groq"] = _mod("groq", Groq=_GroqStub, RateLimitError=RateLimitError)
sys.modules["PyPDF2"] = _mod("PyPDF2", PdfReader=_Dummy)
sys.modules["docx"] = _mod("docx", Document=_Dummy)
sys.modules["pandas"] = _mod(
    "pandas",
    read_csv=lambda f: _FakeDF(),
    read_excel=lambda f: _FakeDF(),
)
sys.modules["plotly"] = _mod("plotly")
sys.modules["plotly.graph_objects"] = _mod(
    "plotly.graph_objects", Figure=_Dummy, Pie=_Dummy
)
sys.modules["numpy"] = _mod(
    "numpy",
    mean=lambda xs: sum(xs) / len(xs) if xs else 0,
    var=lambda xs: (sum((x - sum(xs) / len(xs)) ** 2 for x in xs) / len(xs)) if xs else 0,
)

import app  # noqa: E402


# ---------- fakes for ask_ai ----------

class _FakeResponse:
    def __init__(self, text):
        self.choices = [types.SimpleNamespace(message=types.SimpleNamespace(content=text))]


class _FakeCompletions:
    """behaviour: {model: [outcome, ...]}; an outcome is a reply string
    or an exception instance to raise."""
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.calls = []

    def create(self, model, messages, temperature):
        self.calls.append(model)
        outcomes = self.behaviour.get(model, [])
        if not outcomes:
            raise Exception("unexpected model: " + model)
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _FakeResponse(outcome)


class _FakeClient:
    def __init__(self, behaviour):
        self.chat = types.SimpleNamespace(completions=_FakeCompletions(behaviour))


class _FakeFile(io.BytesIO):
    def __init__(self, name, data=b"hello world", size=None):
        super().__init__(data)
        self.name = name
        self.size = len(data) if size is None else size


class _BrokenFile(io.BytesIO):
    def __init__(self, name):
        super().__init__(b"")
        self.name = name
        self.size = 10

    def read(self, *args, **kwargs):
        raise ValueError("corrupt file")


# ---------- tests ----------

class TestParseResult(unittest.TestCase):
    def test_clamps_ai_percent_above_100(self):
        parsed = app.parse_result(
            "AI_PERCENT: 150\nENGINE: GPT\nCONFIDENCE: High\nREPORT: done."
        )
        self.assertEqual(parsed["ai"], 100)
        self.assertEqual(parsed["human"], 0)

    def test_normal_values(self):
        parsed = app.parse_result(
            "AI_PERCENT: 73\nENGINE: GPT-4\nCONFIDENCE: Medium\nREPORT: Looks human."
        )
        self.assertEqual(parsed["ai"], 73)
        self.assertEqual(parsed["human"], 27)
        self.assertEqual(parsed["engine"], "GPT-4")
        self.assertEqual(parsed["confidence"], "Medium")
        self.assertEqual(parsed["report"], "Looks human.")

    def test_missing_fields_use_defaults(self):
        parsed = app.parse_result("garbage with no fields")
        self.assertEqual(parsed["ai"], 50)
        self.assertEqual(parsed["human"], 50)
        self.assertEqual(parsed["engine"], "Unknown")
        self.assertEqual(parsed["confidence"], "Medium")
        self.assertEqual(parsed["report"], "Analysis complete.")


class TestModels(unittest.TestCase):
    def test_uses_groq_recommended_replacements(self):
        self.assertEqual(app.MODEL, "openai/gpt-oss-20b")
        self.assertEqual(app.FALLBACK_MODEL, "openai/gpt-oss-120b")

    def test_no_hardcoded_api_key_in_source(self):
        path = os.path.join(os.path.dirname(__file__), "..", "app.py")
        with open(path) as f:
            src = f.read()
        self.assertNotIn("gsk_", src)
        self.assertNotIn("llama-3.1-8b-instant", src)


class TestGetApiKey(unittest.TestCase):
    def setUp(self):
        self._streamlit = sys.modules["streamlit"]
        self._saved_secrets = self._streamlit.secrets
        self._saved_env = os.environ.pop("GROQ_API_KEY", None)

    def tearDown(self):
        self._streamlit.secrets = self._saved_secrets
        if self._saved_env is None:
            os.environ.pop("GROQ_API_KEY", None)
        else:
            os.environ["GROQ_API_KEY"] = self._saved_env

    def test_reads_from_streamlit_secrets(self):
        self._streamlit.secrets = {"GROQ_API_KEY": "gsk_from_secrets"}
        self.assertEqual(app.get_api_key(), "gsk_from_secrets")

    def test_falls_back_to_env_var(self):
        self._streamlit.secrets = {}
        os.environ["GROQ_API_KEY"] = "gsk_from_env"
        self.assertEqual(app.get_api_key(), "gsk_from_env")

    def test_none_when_no_key_anywhere(self):
        self._streamlit.secrets = {}
        self.assertIsNone(app.get_api_key())


class TestReadFile(unittest.TestCase):
    def test_plain_text_file(self):
        self.assertEqual(app.read_file(_FakeFile("notes.txt")), "hello world")

    def test_csv_file(self):
        self.assertEqual(app.read_file(_FakeFile("data.csv")), "csv text")

    def test_oversized_file_returns_empty(self):
        big = _FakeFile("big.txt", size=11 * 1024 * 1024)
        self.assertEqual(app.read_file(big), "")

    def test_corrupt_file_returns_empty_not_exception_text(self):
        self.assertEqual(app.read_file(_BrokenFile("bad.txt")), "")


class TestAskAi(unittest.TestCase):
    def setUp(self):
        self._saved_client = app.client

    def tearDown(self):
        app.client = self._saved_client

    def test_no_client_reports_missing_key(self):
        app.client = None
        result = app.ask_ai("test")
        self.assertIn("No Groq API key", result)
        self.assertIn("AI_PERCENT: 50", result)

    def test_retries_rate_limit_then_succeeds(self):
        app.client = _FakeClient({app.MODEL: [
            RateLimitError("slow down"),
            RateLimitError("slow down"),
            "AI_PERCENT: 10\nENGINE: X\nCONFIDENCE: High\nREPORT: ok.",
        ]})
        with mock.patch.object(app.time, "sleep", lambda s: None):
            self.assertIn("AI_PERCENT: 10", app.ask_ai("test"))

    def test_retired_model_falls_back_to_second_model(self):
        app.client = _FakeClient({
            app.MODEL: [Exception("404 model_not_found: the model does not exist")],
            app.FALLBACK_MODEL: ["AI_PERCENT: 20\nENGINE: Y\nCONFIDENCE: Low\nREPORT: ok."],
        })
        with mock.patch.object(app.time, "sleep", lambda s: None):
            result = app.ask_ai("test")
        self.assertIn("AI_PERCENT: 20", result)
        self.assertEqual(
            app.client.chat.completions.calls,
            [app.MODEL, app.FALLBACK_MODEL],
        )

    def test_generic_api_error_returns_safe_report(self):
        app.client = _FakeClient({app.MODEL: [Exception("connection reset")]})
        result = app.ask_ai("test")
        self.assertIn("could not be reached", result)
        self.assertIn("AI_PERCENT: 50", result)


class TestStyleAnalysis(unittest.TestCase):
    def test_basic_stats(self):
        avg, var, div = app.style_analysis("Hello world. This is a test!")
        self.assertEqual(avg, 3.0)
        self.assertEqual(var, 1.0)
        self.assertEqual(div, 1.0)

    def test_empty_text(self):
        avg, var, div = app.style_analysis("")
        self.assertEqual((avg, var, div), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
