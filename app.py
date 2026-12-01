import os

import streamlit as st
from groq import Groq, RateLimitError
from PyPDF2 import PdfReader
from docx import Document
import pandas as pd
import plotly.graph_objects as go
import numpy as np
import json
import xml.etree.ElementTree as ET
import re
import time

# ---------------- CONFIG ----------------
# Groq retired the old Llama 3.1 8B model on 2026-08-16 (free/dev tiers),
# so the app's scans were failing with 404 model_not_found. Groq's
# recommended replacement is openai/gpt-oss-20b; gpt-oss-120b is the
# fallback, so a future retirement degrades instead of breaking the app.
MODEL = "openai/gpt-oss-20b"
FALLBACK_MODEL = "openai/gpt-oss-120b"
MAX_UPLOAD_MB = 10
MAX_CONTENT_CHARS = 2000


# ---------------- API ----------------
def get_api_key():
    """Groq key from Streamlit secrets, else the GROQ_API_KEY env var.

    The key is never hardcoded: the old code had a real key committed in
    this public repo. If you used that key, revoke it in the Groq console
    and put a fresh one in .streamlit/secrets.toml (see the example file).
    """
    try:
        key = st.secrets.get("GROQ_API_KEY")
    except Exception:
        key = None
    return key or os.environ.get("GROQ_API_KEY")


def get_client():
    key = get_api_key()
    return Groq(api_key=key) if key else None


client = get_client()

st.set_page_config(page_title="AI File Detector", page_icon="🛡️", layout="wide")


# ---------------- FILE READER ----------------
def read_file(file):
    """Extract text from an uploaded file.

    Returns "" when the file cannot be read (too large, corrupt or
    unsupported) — the caller shows a warning. Internal error details are
    never returned to the UI.
    """
    name = file.name.lower()

    size = getattr(file, "size", 0) or 0
    if size > MAX_UPLOAD_MB * 1024 * 1024:
        return ""

    try:

        if name.endswith(".pdf"):
            pdf = PdfReader(file)
            return " ".join(p.extract_text() or "" for p in pdf.pages)

        elif name.endswith(".docx"):
            doc = Document(file)
            return "\n".join(p.text for p in doc.paragraphs)

        elif name.endswith(".csv"):
            df = pd.read_csv(file)
            return df.to_string()

        elif name.endswith(".xlsx"):
            df = pd.read_excel(file)
            return df.to_string()

        elif name.endswith(".json"):
            data = json.load(file)
            return json.dumps(data, indent=2)

        elif name.endswith(".xml"):
            tree = ET.parse(file)
            root = tree.getroot()
            return ET.tostring(root, encoding="unicode")

        else:
            return file.read().decode(errors="ignore")

    except Exception:
        return ""


# ---------------- STYLE ANALYSIS ----------------
def style_analysis(text):

    sentences = re.split(r'[.!?]', text)
    words = text.split()

    sentence_lengths = [len(s.split()) for s in sentences if s.strip()]

    avg_sentence = np.mean(sentence_lengths) if sentence_lengths else 0
    variance = np.var(sentence_lengths) if sentence_lengths else 0

    vocab = len(set(words))
    total = len(words)

    diversity = vocab / total if total else 0

    return avg_sentence, variance, diversity


# ---------------- RESULT PARSING ----------------
def parse_result(result):
    """Parse the AI reply into a dict.

    AI_PERCENT is clamped to 0-100, so a stray value from the model
    (e.g. 150) can never produce a negative Human slice in the chart.
    """
    ai_match = re.search(r"AI_PERCENT:\s*(\d+)", result)
    ai = int(ai_match.group(1)) if ai_match else 50
    ai = max(0, min(100, ai))

    engine_match = re.search(r"ENGINE:\s*(.*)", result)
    engine = engine_match.group(1).strip() if engine_match else "Unknown"

    conf_match = re.search(r"CONFIDENCE:\s*(.*)", result)
    conf = conf_match.group(1).strip() if conf_match else "Medium"

    report_match = re.search(r"REPORT:\s*(.*)", result, re.S)
    report = report_match.group(1).strip() if report_match else "Analysis complete."

    return {
        "ai": ai,
        "human": 100 - ai,
        "engine": engine,
        "confidence": conf,
        "report": report,
    }


# ---------------- GROQ SAFE REQUEST ----------------
def ask_ai(prompt):
    """Ask Groq for the verdict.

    Retries rate limits, falls back to the second model if the first is
    retired/unknown, and never raises into the UI — failures come back
    as a safe fallback report instead of crashing the app.
    """
    if client is None:
        return ("AI_PERCENT: 50\nENGINE: Unknown\nCONFIDENCE: Low\n"
                "REPORT: No Groq API key found. Add GROQ_API_KEY to "
                ".streamlit/secrets.toml or set it as an environment variable.")

    for model in (MODEL, FALLBACK_MODEL):
        for _attempt in range(3):
            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0
                )

                return response.choices[0].message.content

            except RateLimitError:
                time.sleep(5)

            except Exception as e:
                if "model_not_found" in str(e).lower() or "does not exist" in str(e).lower():
                    break  # retired/unknown model — try the fallback model
                return ("AI_PERCENT: 50\nENGINE: Unknown\nCONFIDENCE: Low\n"
                        "REPORT: The AI service could not be reached. "
                        "Please try again in a moment.")

    return "AI_PERCENT: 50\nENGINE: Unknown\nCONFIDENCE: Low\nREPORT: Rate limit reached."


# ---------------- UI ----------------
st.title("🛡️ Universal AI Content Detector")

col1, col2 = st.columns(2)

with col1:
    text_input = st.text_area("Paste content")

with col2:
    file = st.file_uploader("Upload any file")

content = ""

if file:
    content = read_file(file)
    if not content:
        st.warning("Could not read that file (too large, corrupt, or unsupported). Try another file or paste the text instead.")
else:
    content = text_input

analyze = st.button("Run AI Scan")

# ---------------- ANALYSIS ----------------

if analyze and content:

    content = content[:MAX_CONTENT_CHARS]

    avg, var, div = style_analysis(content)

    prompt = f"""
You are an AI forensic investigator.

Analyze if this text was written by AI.

Return EXACT format:

AI_PERCENT: number
ENGINE: name
CONFIDENCE: High Medium or Low
REPORT: explanation

TEXT:
{content}
"""

    result = ask_ai(prompt)

    parsed = parse_result(result)
    ai = parsed["ai"]
    human = parsed["human"]
    engine = parsed["engine"]
    conf = parsed["confidence"]
    report = parsed["report"]

    # ---------------- CHART 1 ----------------

    fig = go.Figure(data=[go.Pie(
        labels=["AI","Human"],
        values=[ai,human],
        hole=.6
    )])

    st.plotly_chart(fig, use_container_width=True)

    # ---------------- CHART 2 ----------------

    fig2 = go.Figure()

    fig2.add_bar(
        x=["Sentence Variance","Vocabulary Diversity","Avg Sentence Length"],
        y=[var, div*100, avg]
    )

    st.plotly_chart(fig2, use_container_width=True)

    # ---------------- STATS ----------------

    st.subheader("Text Stats")

    c1, c2, c3 = st.columns(3)

    c1.metric("Words", len(content.split()))
    c2.metric("Unique Words", len(set(content.split())))
    c3.metric("Characters", len(content))

    # ---------------- ENGINE ----------------

    st.subheader("Detected Engine")

    st.info(engine)

    st.write("Confidence:", conf)

    # ---------------- REPORT ----------------

    st.subheader("Forensic Report")

    st.write(report)

elif analyze:
    st.warning("Please upload file or paste text.")
