# Cómo se conecta un módulo a Arkani (NEXUS-WORLD / Unity, SAM, CAR...)

Arkani es el cerebro; cada módulo le habla por una sola puerta:

```
POST http://192.168.100.49:8081/api/modulo/chat
Encabezados:  Content-Type: application/json
              X-Arkani-Key: <llave del módulo>
Cuerpo:       {"modulo": "world", "mensaje": "hola Arkani"}
Respuesta:    {"respuesta": "...", "modulo": "world"}
```

- La **llave** de cada módulo está en `/opt/arkani/NEXUS/NEXUS-LANG/modulos.json`
  (campo `api_key`; se genera sola la primera vez que abres la web de Arkani).
  Verla:  `python3 -c "import json;print(json.load(open('/opt/arkani/NEXUS/NEXUS-LANG/modulos.json'))['world']['api_key'])"`
- Desde otra casa, usa la IP de **Tailscale** del servidor en vez de 192.168.100.49.
- Arkani responde con su cerebro completo (memoria, habilidades), puede tardar 5–60 s.

Prueba rápida desde la terminal:
```bash
LLAVE=$(python3 -c "import json;print(json.load(open('/opt/arkani/NEXUS/NEXUS-LANG/modulos.json'))['world']['api_key'])")
curl -s -X POST http://127.0.0.1:8081/api/modulo/chat -H "Content-Type: application/json" \
     -H "X-Arkani-Key: $LLAVE" -d '{"modulo":"world","mensaje":"hola, quien eres?"}'
```

## NEXUS-WORLD con Unity (para tu primo)

**Carpeta del proyecto en el servidor:** `/opt/arkani/NEXUS/NEXUS-WORLD/`
- `NEXUS-WORLD/unity/` → el proyecto Unity (agregar al `.gitignore`: `Library/`, `Temp/`, `Obj/`, `Build/`, `Logs/`)
- `NEXUS-WORLD/webgl/` → el build WebGL (File → Build Settings → WebGL → Build aquí)

**Publicar el build WebGL para que el botón "↗ Abrir módulo" funcione:**
```bash
cd /opt/arkani/NEXUS/NEXUS-WORLD/webgl && python3 -m http.server 8095
```
y en `modulos.json`, en `"world"`, poner `"puerto": 8095`. La barra de NEXUS-WORLD se pondrá verde.

**Script C# para Unity (`ArkaniCliente.cs`):**
```csharp
using System;
using System.Collections;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

public class ArkaniCliente : MonoBehaviour
{
    public string servidor = "http://192.168.100.49:8081";   // o la IP de Tailscale
    public string apiKey = "PEGA_AQUI_LA_LLAVE_DE_WORLD";

    [Serializable] class Peticion { public string modulo = "world"; public string mensaje; }
    [Serializable] public class Respuesta { public string respuesta; public string error; }

    public IEnumerator Preguntar(string mensaje, Action<string> alResponder)
    {
        string json = JsonUtility.ToJson(new Peticion { mensaje = mensaje });
        using (var req = new UnityWebRequest(servidor + "/api/modulo/chat", "POST"))
        {
            req.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(json));
            req.downloadHandler = new DownloadHandlerBuffer();
            req.SetRequestHeader("Content-Type", "application/json");
            req.SetRequestHeader("X-Arkani-Key", apiKey);
            req.timeout = 180;
            yield return req.SendWebRequest();
            if (req.result != UnityWebRequest.Result.Success) { alResponder("Error: " + req.error); yield break; }
            var r = JsonUtility.FromJson<Respuesta>(req.downloadHandler.text);
            alResponder(string.IsNullOrEmpty(r.error) ? r.respuesta : "Error: " + r.error);
        }
    }
}
// Uso: StartCoroutine(GetComponent<ArkaniCliente>().Preguntar("hola", t => Debug.Log(t)));
```

La llave es la "contraseña" del módulo: no la subas a GitHub dentro del proyecto Unity.
