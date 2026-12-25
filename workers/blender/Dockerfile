# Renderly Blender worker — dedicated image run by the `rendering` Celery queue.
# Blender is launched as an isolated headless subprocess by the (regular
# Python) Celery task; this image only adds Blender + Mesa to the API app.
# Build context is the REPO ROOT (see docker-compose.yml).

FROM python:3.12-slim AS blender-dl
ARG BLENDER_VERSION=4.5.18
ARG BLENDER_SHA256=1109ac2261edee8d1074283ddefc6f150a7590e1d6c73ac00144ce64cc81ffad
ARG BLENDER_URL=https://download.blender.org/release/Blender4.5/blender-4.5.18-linux-x64.tar.xz
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates xz-utils \
 && curl -fsSL -o /tmp/blender.tar.xz "${BLENDER_URL}" \
 && echo "${BLENDER_SHA256}  /tmp/blender.tar.xz" | sha256sum -c - \
 && mkdir -p /opt/blender \
 && tar -xJf /tmp/blender.tar.xz -C /opt/blender --strip-components=1 \
 && rm /tmp/blender.tar.xz

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    LIBGL_ALWAYS_SOFTWARE=1

# Headless OpenGL (Mesa llvmpipe) for Eevee + Blender's X/Wayland libs.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libxi6 libxxf86vm1 libxkbcommon0 libwayland-client0 libxfixes3 libxcursor1 \
      libgl1 libegl1 libgl1-mesa-dri libsm6 libice6 \
      libxrender1 libxext6 libx11-6 xvfb \
 && rm -rf /var/lib/apt/lists/*

COPY --from=blender-dl /opt/blender /opt/blender
RUN ln -s /opt/blender/blender /usr/local/bin/blender \
 && mkdir -p /tmp/renderly-renders

WORKDIR /app
COPY apps/api/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/api/app ./app
COPY workers/blender ./workers/blender

# Smoke the install at build time (fails the build if Blender can't run).
RUN blender --background --factory-startup \
      --python-expr "import bpy; print('BLENDER_OK', bpy.app.version_string)"

CMD ["celery", "-A", "app.worker.celery_app", "worker", "--loglevel=INFO", "--queues=rendering", "--concurrency=1"]
