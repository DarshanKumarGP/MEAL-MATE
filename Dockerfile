FROM node:24-bookworm-slim AS client
WORKDIR /client
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV GENERATE_SOURCEMAP=false CI=false
RUN npm run build

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=client /client/build /app/client
RUN DEBUG=True python manage.py collectstatic --noinput --verbosity 0
USER 10001
CMD ["sh","-ec","python manage.py migrate --noinput && python manage.py initialize_catalog && exec gunicorn mealmate_project.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 3 --timeout 90"]
