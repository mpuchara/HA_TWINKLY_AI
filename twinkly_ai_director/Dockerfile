FROM python:3.13-alpine
ARG BUILD_ARCH
ARG BUILD_VERSION
LABEL io.hass.name="Twinkly AI Director" \
      io.hass.description="Local RGBW animation renderer" \
      io.hass.type="addon" \
      io.hass.version="$BUILD_VERSION" \
      io.hass.arch="$BUILD_ARCH"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apk add --no-cache tzdata
RUN pip install --no-cache-dir --only-binary=:all: Pillow==12.3.0 xled==0.7.0
COPY director.py renderer.py media.py /app/
CMD ["python", "-u", "/app/director.py"]
