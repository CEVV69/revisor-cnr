"""Respaldo diario de la base en un almacén aparte (bucket S3 de Railway) — ene-2027.

Corre como PROCESO SEPARADO (`python respaldo.py`), lanzado por main.py una vez al día con la app
despierta: así su memoria se libera al terminar y no ocupa la conexión ni el lock de la app.

- `datos/AAAA-MM-DD.jsonl.gz`: toda la tabla `storage` + índice de `archivos` (30 días; siempre quedan
  al menos las últimas MIN_COPIAS, aunque la app pase meses sin uso).
- `archivos/...`: cada documento una sola vez. La clave lleva la fecha, así que un documento
  reemplazado es un objeto nuevo. Lo borrado en la app se elimina del almacén 30 días después.

Restaurar en una base (crea las tablas; pisa lo que tenga la misma clave):
    python respaldo.py restaurar "postgresql://..." [AAAA-MM-DD | archivo descargado .jsonl.gz]
Con un archivo descargado y sin las variables RESPALDO_* (Railway perdido) repone solo los datos, sin documentos.
"""
import gzip
import json
import os
import sys
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo

DIAS = 30
MIN_COPIAS = 10
CLAVE_ESTADO = "respaldo"             # fila de `storage` con el resultado del último intento
CLAVE_HUERFANOS = "huerfanos.json"    # en el almacén: {clave: fecha en que dejó de estar en la base}
# No se copian: la clave que firma las sesiones es secreta (al restaurar se crea otra y solo hay que
# volver a ingresar) y lo demás es estado interno.
NO_COPIAR = ("meta_clave_sesion", "diag", CLAVE_ESTADO)
TZ_CHILE = ZoneInfo("America/Santiago")


def configurado() -> bool:
    return bool(os.getenv("RESPALDO_BUCKET") and os.getenv("DATABASE_URL"))


def _s3():
    import boto3
    from botocore.config import Config
    return boto3.client(
        "s3", endpoint_url=os.environ["RESPALDO_ENDPOINT"],
        region_name=os.getenv("RESPALDO_REGION") or "auto",
        aws_access_key_id=os.environ["RESPALDO_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["RESPALDO_SECRET_ACCESS_KEY"],
        config=Config(s3={"addressing_style": os.getenv("RESPALDO_ESTILO", "virtual")},
                      request_checksum_calculation="when_required",
                      response_checksum_validation="when_required",
                      retries={"max_attempts": 4}))


def _conectar(url: str):
    import psycopg2
    conn = psycopg2.connect(url, connect_timeout=20)
    conn.autocommit = True
    return conn


def _indice_archivos(conn) -> list:
    with conn.cursor() as cur:
        cur.execute("""SELECT proyecto_id, doc_id, filename, tamano,
                              (EXTRACT(EPOCH FROM fecha) * 1000)::bigint
                       FROM archivos ORDER BY proyecto_id, doc_id""")
        return [{"proyecto_id": p, "doc_id": d, "filename": f, "tamano": t,
                 "clave": f"archivos/{p}/{d}-{ms}"} for p, d, f, t, ms in cur.fetchall()]


def volcar_datos(conn, ruta: str) -> dict:
    """Escribe en `ruta` (gzip, un JSON por línea) la tabla `storage` y el índice de archivos."""
    indice = _indice_archivos(conn)
    filas = 0
    with conn.cursor() as cur, gzip.open(ruta, "wt", encoding="utf-8") as f:
        cur.execute("SELECT key FROM storage ORDER BY key")
        claves = [r[0] for r in cur.fetchall() if r[0] not in NO_COPIAR]
        for clave in claves:
            cur.execute("SELECT value FROM storage WHERE key = %s", (clave,))
            fila = cur.fetchone()
            if fila:
                f.write(json.dumps({"key": clave, "value": fila[0]}, ensure_ascii=False) + "\n")
                filas += 1
        for a in indice:
            f.write(json.dumps({"archivo": a}, ensure_ascii=False) + "\n")
        f.write(json.dumps({"fin": {"filas": filas, "archivos": len(indice)}}) + "\n")
    return {"filas": filas, "indice": indice}


def leer_datos(ruta: str):
    """(filas, archivos) de un volcado. Falla si está cortado o incompleto."""
    filas, archivos, fin = [], [], None
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        for linea in f:
            d = json.loads(linea)
            if "key" in d:
                filas.append((d["key"], d["value"]))
            elif "archivo" in d:
                archivos.append(d["archivo"])
            else:
                fin = d.get("fin")
    if not fin or fin["filas"] != len(filas) or fin["archivos"] != len(archivos):
        raise RuntimeError("El respaldo está incompleto")
    return filas, archivos


def _listar(s3, bucket: str, prefijo: str) -> dict:
    out = {}
    for pag in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefijo):
        for o in pag.get("Contents", []):
            out[o["Key"]] = o["Size"]
    return out


def _limpiar(s3, bucket: str, vigentes: set, guardados: dict, hoy) -> int:
    """Borra lo vencido: volcados de más de DIAS y documentos que llevan DIAS fuera de la base."""
    def vencida(fecha: str) -> bool:
        return (hoy - datetime.strptime(fecha, "%Y-%m-%d").date()).days > DIAS
    for clave in sorted(_listar(s3, bucket, "datos/"))[:-MIN_COPIAS]:
        if vencida(clave[len("datos/"):][:10]):
            s3.delete_object(Bucket=bucket, Key=clave)
    try:
        previos = json.loads(s3.get_object(Bucket=bucket, Key=CLAVE_HUERFANOS)["Body"].read())
    except s3.exceptions.NoSuchKey:
        previos = {}
    huerfanos, borrados = {}, 0
    for clave in guardados:
        if clave in vigentes:
            continue
        desde = previos.get(clave, hoy.isoformat())
        if vencida(desde):
            s3.delete_object(Bucket=bucket, Key=clave)
            borrados += 1
        else:
            huerfanos[clave] = desde
    s3.put_object(Bucket=bucket, Key=CLAVE_HUERFANOS, Body=json.dumps(huerfanos).encode())
    return borrados


def _guardar_estado(conn, estado: dict):
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO storage (key, value, updated_at) VALUES (%s, %s, NOW())
                       ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()""",
                    (CLAVE_ESTADO, json.dumps(estado, ensure_ascii=False)))


def hacer_respaldo(hoy=None) -> dict:
    ahora = datetime.now(TZ_CHILE)
    hoy = hoy or ahora.date()
    bucket = os.environ["RESPALDO_BUCKET"]
    conn = _conectar(os.environ["DATABASE_URL"])
    try:
        s3 = _s3()
        with tempfile.TemporaryDirectory() as tmp:
            # 1) Los datos primero: es lo irreemplazable y pesa poco.
            ruta = os.path.join(tmp, "datos.gz")
            datos = volcar_datos(conn, ruta)
            clave = f"datos/{hoy.isoformat()}.jsonl.gz"
            s3.upload_file(ruta, bucket, clave)
            # Se baja y se lee completo: una copia que no se puede leer no es un respaldo.
            vuelta = os.path.join(tmp, "vuelta.gz")
            s3.download_file(bucket, clave, vuelta)
            leer_datos(vuelta)
            peso = os.path.getsize(ruta)
        # 2) Documentos que faltan (o quedaron con otro tamaño), de a uno por vez.
        guardados = _listar(s3, bucket, "archivos/")
        nuevos = 0
        for a in datos["indice"]:
            if guardados.get(a["clave"]) == a["tamano"]:
                continue
            with conn.cursor() as cur:
                cur.execute("SELECT contenido FROM archivos WHERE proyecto_id=%s AND doc_id=%s",
                            (a["proyecto_id"], a["doc_id"]))
                fila = cur.fetchone()
            if not fila:
                continue      # se borró mientras corría el respaldo
            s3.put_object(Bucket=bucket, Key=a["clave"], Body=bytes(fila[0]))
            nuevos += 1
        guardados = _listar(s3, bucket, "archivos/")
        vigentes = {a["clave"] for a in datos["indice"]}
        borrados = _limpiar(s3, bucket, vigentes, guardados, hoy)
        estado = {"fecha": hoy.isoformat(), "hora": ahora.strftime("%H:%M"), "ok": True,
                  "filas": datos["filas"], "datos_mb": round(peso / 1048576, 1),
                  "documentos": len(vigentes & set(guardados)), "documentos_base": len(vigentes),
                  "nuevos": nuevos, "borrados": borrados,
                  "seg": round((datetime.now(TZ_CHILE) - ahora).total_seconds())}
        _guardar_estado(conn, estado)
        return estado
    finally:
        conn.close()


def restaurar(url_destino: str, origen: str = "") -> dict:
    """`origen`: fecha de una copia automática, ruta de un archivo descargado o vacío (la última copia)."""
    import psycopg2
    from database import _crear_tablas
    es_archivo = origen.endswith(".gz")
    bucket = os.getenv("RESPALDO_BUCKET")
    s3 = _s3() if bucket or not es_archivo else None
    # Se lee y valida completo ANTES de tocar la base de destino.
    if es_archivo:
        copia = origen
        filas, archivos = leer_datos(origen)
    else:
        copia = f"datos/{origen}.jsonl.gz" if origen else max(_listar(s3, bucket, "datos/"))
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, "datos.gz")
            s3.download_file(bucket, copia, ruta)
            filas, archivos = leer_datos(ruta)
    conn = _conectar(url_destino)
    try:
        _crear_tablas(conn)
        faltan = []
        with conn.cursor() as cur:
            for k, v in filas:
                cur.execute("""INSERT INTO storage (key, value) VALUES (%s, %s)
                               ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW()""", (k, v))
            for a in archivos:
                if s3 is None:
                    faltan.append(a["clave"])
                    continue
                try:
                    contenido = s3.get_object(Bucket=bucket, Key=a["clave"])["Body"].read()
                except s3.exceptions.NoSuchKey:
                    faltan.append(a["clave"])
                    continue
                cur.execute("""INSERT INTO archivos (proyecto_id, doc_id, filename, contenido, tamano, fecha)
                               VALUES (%s, %s, %s, %s, %s, to_timestamp(%s / 1000.0))
                               ON CONFLICT (proyecto_id, doc_id) DO UPDATE SET filename = EXCLUDED.filename,
                                   contenido = EXCLUDED.contenido, tamano = EXCLUDED.tamano,
                                   fecha = EXCLUDED.fecha""",
                            (a["proyecto_id"], a["doc_id"], a["filename"],
                             psycopg2.Binary(contenido), len(contenido), int(a["clave"].rsplit("-", 1)[1])))
        return {"copia": copia, "filas": len(filas), "archivos": len(archivos) - len(faltan), "faltan": faltan}
    finally:
        conn.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["restaurar"]:
        res = restaurar(*sys.argv[2:4])
        print(f"Restaurado desde {res['copia']}: {res['filas']} registros de datos, {res['archivos']} documentos; "
              f"documentos sin recuperar: {len(res['faltan'])}")
    else:
        print("Respaldo:", json.dumps(hacer_respaldo(), ensure_ascii=False))
