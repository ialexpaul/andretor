"""Traspaso a asesor humano (human takeover) sobre el mismo chat.

Cuando el bot escala un caso (Caso A o B del BPMN), el caso se "abre" aquí:
  - el bot deja de responder a ese cliente;
  - los mensajes del cliente se acumulan para el asesor;
  - el asesor responde desde /asesor y su mensaje llega al mismo chat del cliente
    (WhatsApp real por Twilio/Meta, o el chat web de simulación);
  - al terminar, el asesor puede "devolver al bot" y el asistente retoma.

Estado en memoria (igual que el MemorySaver del grafo): se pierde al reiniciar el
servidor. Los casos quedan además registrados en la tabla casos_escalados.
"""

import threading
import time
from typing import Any, Dict, List, Optional

_LOCK = threading.Lock()
_CASOS: Dict[str, Dict[str, Any]] = {}
_SEQ = 0  # contador global: los ids de mensaje nunca se repiten entre casos

MAX_MSGS = 200
MAX_IMG_B64 = 1_500_000  # no guardar imágenes enormes en memoria


def _ahora() -> int:
    return int(time.time() * 1000)


def abrir_caso(
    telefono: str,
    minimarket_id: str,
    phone_number_id: Optional[str],
    contexto: List[Dict[str, Any]],
    motivo: str = "",
) -> Dict[str, Any]:
    """Abre (o devuelve) el caso activo del cliente. Idempotente."""
    with _LOCK:
        caso = _CASOS.get(telefono)
        if caso and caso["estado"] == "abierto":
            return caso
        caso = {
            "telefono": telefono,
            "minimarket_id": minimarket_id,
            "phone_number_id": phone_number_id,
            "estado": "abierto",
            "motivo": motivo,
            "abierto_en": _ahora(),
            "no_leidos": 0,
            "msgs": [],
        }
        _CASOS[telefono] = caso
        for m in contexto[-10:]:
            _agregar_sin_lock(caso, m["rol"], m.get("texto", ""), m.get("img"), contar_no_leido=False)
        return caso


def _agregar_sin_lock(caso, rol: str, texto: str, img: Optional[str] = None, contar_no_leido: bool = True) -> Dict[str, Any]:
    global _SEQ
    _SEQ += 1
    if img and len(img) > MAX_IMG_B64:
        img = None
    msg = {"id": _SEQ, "rol": rol, "texto": texto, "img": img, "ts": _ahora()}
    caso["msgs"].append(msg)
    del caso["msgs"][:-MAX_MSGS]
    if rol == "cliente" and contar_no_leido:
        caso["no_leidos"] += 1
    return msg


def caso_abierto(telefono: str) -> bool:
    c = _CASOS.get(telefono)
    return bool(c and c["estado"] == "abierto")


def agregar(telefono: str, rol: str, texto: str, img: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Agrega un mensaje ('cliente' | 'asesor' | 'sistema') al caso abierto."""
    with _LOCK:
        caso = _CASOS.get(telefono)
        if not caso or caso["estado"] != "abierto":
            return None
        return _agregar_sin_lock(caso, rol, texto, img)


def cerrar(telefono: str) -> bool:
    with _LOCK:
        caso = _CASOS.get(telefono)
        if not caso or caso["estado"] != "abierto":
            return False
        caso["estado"] = "cerrado"
        caso["cerrado_en"] = _ahora()
        return True


def obtener(telefono: str, marcar_leido: bool = False) -> Optional[Dict[str, Any]]:
    with _LOCK:
        caso = _CASOS.get(telefono)
        if not caso:
            return None
        if marcar_leido:
            caso["no_leidos"] = 0
        return {k: v for k, v in caso.items() if not k.startswith("_")}


def listar(solo_abiertos: bool = True) -> List[Dict[str, Any]]:
    """Resumen de casos para la bandeja del asesor (más recientes primero)."""
    with _LOCK:
        filas = []
        for c in _CASOS.values():
            if solo_abiertos and c["estado"] != "abierto":
                continue
            ult = c["msgs"][-1] if c["msgs"] else None
            filas.append({
                "telefono": c["telefono"],
                "minimarket_id": c["minimarket_id"],
                "estado": c["estado"],
                "motivo": c["motivo"],
                "no_leidos": c["no_leidos"],
                "abierto_en": c["abierto_en"],
                "ultimo": (ult["texto"][:80] if ult else ""),
                "ultimo_ts": ult["ts"] if ult else c["abierto_en"],
            })
        return sorted(filas, key=lambda f: f["ultimo_ts"], reverse=True)


def mensajes_para_cliente(telefono: str, desde: int = 0) -> Dict[str, Any]:
    """Mensajes del asesor posteriores a `desde` (para el chat web del cliente)."""
    with _LOCK:
        caso = _CASOS.get(telefono)
        if not caso:
            return {"activo": False, "mensajes": []}
        nuevos = [
            {"id": m["id"], "texto": m["texto"], "ts": m["ts"], "rol": m["rol"]}
            for m in caso["msgs"] if m["rol"] in ("asesor", "sistema") and m["id"] > desde
        ]
        return {"activo": caso["estado"] == "abierto", "mensajes": nuevos}
