# Sandbox de Blender para Arkani: sin red, sin privilegios, solo /trabajo (lectura) y /salida (escritura)
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      libx11-6 libxi6 libxxf86vm1 libxfixes3 libxrender1 libxext6 libxkbcommon0 libxkbcommon-x11-0 \
      libsm6 libice6 libgl1 libegl1 libglu1-mesa libwayland-client0 libwayland-cursor0 libwayland-egl1 \
      libdecor-0-0 libdbus-1-3 libfontconfig1 libfreetype6 libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY blender /opt/blender/blender
COPY lib /opt/blender/lib
COPY VERSION_DIR /opt/blender/VERSION_DIR
COPY arnes.py /arnes.py
ENV HOME=/tmp
# si falta alguna biblioteca, la construcción falla aquí mismo (mejor que fallar de noche)
RUN /opt/blender/blender -b --factory-startup -noaudio --version
ENTRYPOINT ["/opt/blender/blender", "-b", "--factory-startup", "-noaudio", "--python-exit-code", "1", "-P", "/arnes.py"]
