#!/usr/bin/env bash
# Espera a que termine el 4B y Arkani se encienda; luego el taller programa habilidades (quedan como PROPUESTAS)
L=/opt/arkani/NEXUS/NEXUS-LANG; LOG=/opt/arkani/NEXUS/modelos/taller_noche.log
exec >>"$LOG" 2>&1
while pgrep -f despues_4b.sh >/dev/null; do sleep 60; done
sleep 60
cd "$L" && source venv/bin/activate
while IFS= read -r pedido; do
  [ -z "$pedido" ] && continue
  echo; echo "═══ $(date '+%F %T') · $pedido ═══"
  timeout 1800 python3 arkani_taller.py "$pedido"
done <<'PEDIDOS'
funcion indice_resistencia(vps, vfd) que calcule el indice de resistencia Doppler (VPS-VFD)/VPS, validando que vps sea mayor que cero y que vfd no sea mayor que vps
funcion indice_pulsatilidad(vps, vfd, vmedia) que calcule el indice de pulsatilidad Doppler (VPS-VFD)/Vmedia, validando que vmedia sea mayor que cero
funcion indice_evans(ancho_astas_frontales_mm, diametro_interno_maximo_craneo_mm) que devuelva el indice de Evans y si es mayor a 0.3 indique ventriculomegalia
funcion angulo_cobb(angulo_linea_superior_grados, angulo_linea_inferior_grados) que calcule el angulo de Cobb como la diferencia absoluta normalizada entre 0 y 90 grados
funcion tirads_por_puntos(puntos) que devuelva la categoria ACR TI-RADS: 0 TR1, 2 TR2, 3 TR3, 4 a 6 TR4, 7 o mas TR5, y para 1 punto devuelva TR1
funcion edad_gestacional_lcc(lcc_mm) que calcule la edad gestacional en dias con la formula de Robinson 8.052 por raiz de LCC mas 23.73, y la devuelva tambien en semanas y dias
funcion indice_cardiotoracico(diametro_cardiaco_mm, diametro_toracico_mm) que devuelva el indice y si es mayor a 0.5 indique cardiomegalia
funcion volumen_prostatico(longitud_mm, transverso_mm, anteroposterior_mm) que calcule el volumen elipsoide en mililitros con el factor 0.52
PEDIDOS
echo; echo "═══ $(date '+%F %T') · FIN: revisa las propuestas en EDITOR ═══"
