# CONTEXTO ARKANI NEXUS - PARA CLAUDE
Actualizado: 2026-09-24 23:27:27
Último commit: 50fe3e8 - Limpieza: respaldos fuera de git + estado 24sep

## Arquitectura activa
- arkani_web.py (Flask + SocketIO, puerto 8081)
- arkani_engine.py (motor principal)
- nexus_fractal_vm.py (VM fractal)
- arkani_bridge.py (core + agent)
- nexus_mapper_daemon.py (puerto 5010)
- URL: https://outscore-goes-january.ngrok-free.dev

## Git History (últimos 10 commits)
50fe3e8 Limpieza: respaldos fuera de git + estado 24sep
5dba113 Arkani v6: qwen3 + memoria fractal + taller + habilidades + enlace NEXUS-RAD + estado 24sep
0969dd7 Auto: Contexto actualizado 2026-09-24 00:00:29
ec06a2e Habilidad aprobada: calcular_volumen_elipsoidal
9d25656 Auto: Contexto actualizado 2026-09-23 23:24:54
27b1f1c Auto: Contexto actualizado 2026-09-23 21:47:00
c7e692a Auto: Contexto actualizado 2026-09-23 20:52:58
3b8eff1 Auto: Contexto actualizado 2026-09-23 19:05:58
2d98b58 Excluir visor_temp (contiene DICOM) del repositorio
0097e02 Fix: daemon --watch, routing autoprograma en bridge, GitHub configurado (excluye datos medicos y binarios grandes)

## Pendientes
- nexus_remote_daemon.py (M2M JWT)
- .env secrets
- Dashboard completo
- Voz Piper TTS
