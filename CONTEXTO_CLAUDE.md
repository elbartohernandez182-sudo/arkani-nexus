# CONTEXTO ARKANI NEXUS - PARA CLAUDE
Actualizado: 2026-09-23 19:05:58
Último commit: 2d98b58 - Excluir visor_temp (contiene DICOM) del repositorio

## Arquitectura activa
- arkani_web.py (Flask + SocketIO, puerto 8081)
- arkani_engine.py (motor principal)
- nexus_fractal_vm.py (VM fractal)
- arkani_bridge.py (core + agent)
- nexus_mapper_daemon.py (puerto 5010)
- URL: https://outscore-goes-january.ngrok-free.dev

## Git History (últimos 10 commits)
2d98b58 Excluir visor_temp (contiene DICOM) del repositorio
0097e02 Fix: daemon --watch, routing autoprograma en bridge, GitHub configurado (excluye datos medicos y binarios grandes)
f449891 Auto: Contexto actualizado 2026-09-21 23:36:02
bd10669 Auto: Contexto actualizado 2026-09-21 23:28:50
a0fbbca Auto: Contexto actualizado 2026-09-21 23:21:17
9b92a0f Auto: Contexto actualizado 2026-09-21 23:17:05
efeb534 Auto: Contexto actualizado 2026-09-21 23:12:27
bebfb6c Auto: Contexto actualizado 2026-09-21 22:59:06
c4f194f Auto: Contexto actualizado 2026-09-21 22:30:04
84b8e97 Auto: Contexto actualizado 2026-09-21 22:19:10

## Pendientes
- nexus_remote_daemon.py (M2M JWT)
- .env secrets
- Dashboard completo
- Voz Piper TTS
