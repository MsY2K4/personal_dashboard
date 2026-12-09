FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --system app
USER app
ENV HOST=0.0.0.0 PORT=8000
CMD ["python", "run.py"]
