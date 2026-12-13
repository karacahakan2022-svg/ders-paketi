# Ders Paketi arka ucu: API ve işçi aynı imajı kullanır.
# Derleme bağlamı depo köküdür (supabase/migrations imaja girsin diye).
FROM public.ecr.aws/docker/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/home/app

# LibreOffice (PDF), poppler (sayfa görüntüsü ve metin), yazı tipleri (Carlito = Calibri ölçülü)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libreoffice-impress libreoffice-writer \
        poppler-utils fontconfig \
        fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu-core fonts-liberation2 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app

WORKDIR /srv/server
COPY server/requirements.txt ./
RUN pip install -r requirements.txt

COPY supabase/migrations /srv/supabase/migrations
COPY server/ /srv/server/
ENV MIGRATIONS_DIR=/srv/supabase/migrations \
    TOOLKIT_DIR=/srv/server/toolkit

USER app
EXPOSE 10000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers"]
