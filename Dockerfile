FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY ui ./ui
COPY .streamlit ./.streamlit
RUN pip install ".[api,ui,asr]"
# Whisper model is downloaded on first audio request; mount a volume to keep it.
ENV SANRAKSHA_WHISPER_MODEL=small HF_HOME=/models
EXPOSE 8000 8501
CMD ["uvicorn", "sanraksha.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
