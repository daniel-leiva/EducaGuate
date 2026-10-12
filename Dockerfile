# ==============================================================================
# EducaGuate — Dockerfile Multi-etapa
# Etapa 1: Compilador de estilos con Tailwind CSS v4 (Node.js)
# Etapa 2: Servidor de aplicación Python 3.12 con Flask y SQLAlchemy
# ==============================================================================

# --- Etapa 1: Construcción de Assets Frontend ---
FROM node:22-slim AS css-builder

WORKDIR /build

COPY package.json package-lock.json ./
RUN npm ci

COPY src/ ./src/
COPY app/templates/ ./app/templates/
COPY app/static/js/ ./app/static/js/

RUN npm run build:css

# --- Etapa 2: Servidor de Aplicación Flask ---
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY run.py .

# Copiar el archivo CSS compilado desde la etapa de build
COPY --from=css-builder /build/app/static/css/styles.css ./app/static/css/styles.css

EXPOSE 5000

CMD ["python", "-m", "flask", "--app", "run.py", "run", "--host=0.0.0.0", "--port=5000"]
