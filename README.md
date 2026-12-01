# 🛡️ Code-Assistant — Universal AI Content Detector

Paste text or upload a file and find out whether it was likely written by AI. The app analyses writing style (sentence length, variance, vocabulary diversity) and asks Groq's LLM for a forensic verdict, then shows the result as an AI/Human chart plus a written report.

## ✨ Features

- 📝 **Paste or upload** — paste text directly, or upload PDF, DOCX, CSV, XLSX, JSON, XML or plain-text files (up to 10 MB)
- 🔍 **AI verdict** — AI percentage, detected engine, confidence level and a forensic report from Groq
- 📊 **Charts** — AI vs Human donut chart plus sentence-variance / vocabulary-diversity / average-sentence-length bars
- 📈 **Text stats** — word count, unique words and character count
- 🔁 **Model fallback** — if the main model is ever retired, the app automatically retries with a second model instead of breaking

## 🛠️ Tech Stack

- **Language** — Python 3.10+
- **UI** — Streamlit
- **LLM** — Groq (`openai/gpt-oss-20b`, fallback `openai/gpt-oss-120b`)
- **Charts** — Plotly
- **File reading** — PyPDF2, python-docx, pandas, openpyxl

## 📦 Requirements

- Python 3.10 or higher
- Groq API key ([get one for free](https://console.groq.com/))

Install dependencies:

```bash
pip install -r requirements.txt
```

## 🚀 Installation & Setup

### 1. Clone the repository

```bash
git clone https://github.com/Awaisranahmad/Code-Assistant.git
cd Code-Assistant
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure your API key

Copy the example secrets file and add your own key:

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

```toml
GROQ_API_KEY = "your_groq_api_key_here"
```

Alternatively, set an environment variable:

```bash
export GROQ_API_KEY=<your_groq_api_key>
```

The key is read from Streamlit secrets first, then the environment. It is never hardcoded in the code.

### 4. Run the application

```bash
streamlit run app.py
```

### 5. Access the application

Open your browser and navigate to:

```
http://localhost:8501
```

## 💡 Usage

1. Paste text into the box, or upload a file (PDF, DOCX, CSV, XLSX, JSON, XML, TXT).
2. Click **Run AI Scan**.
3. Read the AI percentage, the detected engine, confidence and the forensic report.

Only the first 2000 characters are sent to the AI. Files larger than 10 MB are rejected with a warning.

## 🧪 Tests

```bash
python -m unittest discover -s tests -v
```

18 stdlib `unittest` checks, runnable with no API key or network: result parsing (including the 0–100 clamp on AI_PERCENT), model configuration, API-key loading (secrets → env var → none), file reading (text/CSV, oversized and corrupt files), Groq fallback on a retired model, rate-limit retries, and style statistics.

## 🔒 Security

- **API key** — read from `.streamlit/secrets.toml` or the `GROQ_API_KEY` environment variable only. `.streamlit/secrets.toml` is gitignored; never commit a real key.
- **Uploads** — files over 10 MB are rejected; unreadable files show a friendly warning instead of leaking internal error text.
- **AI output** — the AI percentage is clamped to 0–100 so a stray value can never break the chart.

> ⚠️ **If you used the old version:** the previous `app.py` had a real Groq API key written directly in the code, in this public repo. Revoke that key in the [Groq console](https://console.groq.com/keys) and create a fresh one — anyone who saw the repo could have copied it.

## 📂 Project Structure

```
Code-Assistant/
├── app.py                              # Main Streamlit application
├── requirements.txt                    # Python dependencies
├── tests/
│   └── test_app.py                     # 18 stdlib unittest checks
├── .streamlit/
│   └── secrets.toml.example            # Copy to secrets.toml, add your key
└── .gitignore                          # Keeps secrets.toml out of git
```

## 📄 Changelog

### 2026-12-01

- **Fixed: app works again.** Groq retired `llama-3.1-8b-instant` on 2026-08-16, so every scan failed with 404 `model_not_found`. The model is now Groq's recommended replacement `openai/gpt-oss-20b`, with `openai/gpt-oss-120b` as an automatic fallback if a model is ever retired again.
- **Security: API key no longer hardcoded.** The key is now read from `.streamlit/secrets.toml` or the `GROQ_API_KEY` env var; added `.gitignore` + `.streamlit/secrets.toml.example`. **Revoke the old committed key in the Groq console.**
- **Fixed: AI percentage clamped to 0–100** (a value like 150 used to make the Human slice negative and break the chart); parsing moved into a testable `parse_result()` helper.
- **Uploads hardened:** 10 MB size limit; corrupt or unreadable files now show a friendly warning instead of dumping the internal error into the page; other API errors (not just rate limits) no longer crash the app.
- **Removed unused `textstat` dependency** from `requirements.txt`.
- **New test suite:** `tests/test_app.py` — 18 checks, no API key or network needed.

## 📄 License

This project is open-source and available under the MIT License.

## 🤝 Contributing

Contributions are welcome! Fork the repository, create a feature branch, and open a Pull Request.

---

**Made with ❤️ for developers everywhere**
