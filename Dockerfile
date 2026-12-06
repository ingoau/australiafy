FROM python:3.13-alpine
LABEL org.opencontainers.image.source=https://github.com/ingoau/australiafy
RUN apk add --no-cache imagemagick imagemagick-jpeg imagemagick-webp
RUN pip install --no-cache-dir slack_bolt==1.21.3
COPY app.py /app.py
CMD ["python", "-u", "/app.py"]
