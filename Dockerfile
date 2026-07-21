FROM python:3.11

WORKDIR /app

COPY . /app
RUN apt-get update && \
    apt-get install -y \
    libssl-dev imagemagick ffmpeg \
    build-essential gcc libpq-dev libc-dev libmagic1 libpq5 libjemalloc2 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN chmod +x /usr/lib/x86_64-linux-gnu/libjemalloc.so.2

ENV LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libjemalloc.so.2

COPY deploy/ImageMagick-policy.xml /etc/ImageMagick-6/policy.xml

RUN pip install --no-cache-dir -r requirements-dev.txt

ENV PYTHONUNBUFFERED=1 PYTHONMALLOC=malloc MALLOC_CONF=background_thread:true,max_background_threads:1,metadata_thp:auto,dirty_decay_ms:80000,muzzy_decay_ms:80000
EXPOSE 8081

#ENTRYPOINT python3 web_app.py
