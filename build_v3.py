"""Script to build TechHomeAsistente_v3 Dialogflow agent files."""
import json, os, uuid, zipfile

BASE = r"d:\rep\herramientas_ia_clasic_proyecto\dialogflow_extracted"
ZIP_OUT = r"d:\rep\herramientas_ia_clasic_proyecto\TechHomeAsistente_v3.zip"


def seg(text, entity=None, alias=None):
    if entity:
        return {"text": text, "meta": "@" + entity, "alias": alias, "userDefined": True}
    return {"text": text, "userDefined": False}


def utt(*segs):
    return {"id": str(uuid.uuid4()), "data": list(segs), "isTemplate": False, "count": 0}


def save_usersays(name, utterances):
    path = os.path.join(BASE, "intents", name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(utterances, f, ensure_ascii=False, indent=2)
    print("Written:", name, "->", len(utterances), "utterances")


def prompt_es(value):
    return {"lang": "es", "value": value}


# ─────────────────────────────────────────────────────────────────────────────
# PASO 4: Frases de entrenamiento
# ─────────────────────────────────────────────────────────────────────────────

# 4.1 resolver.averia
save_usersays("resolver.averia_usersays_es.json", [
    utt(seg("mi "), seg("lavadora", "tipo-electrodomestico", "tipo_producto"), seg(" no "), seg("no enciende", "sintoma-averia", "sintoma")),
    utt(seg("el "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto"), seg(" "), seg("no enfría suficientemente", "sintoma-averia", "sintoma")),
    utt(seg("la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto"), seg(" tiene "), seg("ruido excesivo", "sintoma-averia", "sintoma")),
    utt(seg("el "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto"), seg(" tiene "), seg("escarcha en el congelador", "sintoma-averia", "sintoma")),
    utt(seg("mi "), seg("lavadora", "tipo-electrodomestico", "tipo_producto"), seg(" "), seg("no desagua", "sintoma-averia", "sintoma")),
    utt(seg("la puerta de la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto"), seg(" "), seg("la puerta no abre", "sintoma-averia", "sintoma")),
    utt(seg("tengo un problema con la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto")),
])

# 4.2 resolver.averia - codigo.error
save_usersays("resolver.averia - codigo.error_usersays_es.json", [
    utt(seg("aparece el código "), seg("E3", "codigo-error", "codigo_error")),
    utt(seg("sale el error "), seg("F5", "codigo-error", "codigo_error")),
    utt(seg("el código es "), seg("E1", "codigo-error", "codigo_error")),
    utt(seg("me aparece "), seg("F1", "codigo-error", "codigo_error")),
    utt(seg("el error que sale es "), seg("E7", "codigo-error", "codigo_error")),
    utt(seg("no aparece ningún código, solo hace ruido")),
    utt(seg("el piloto rojo parpadea")),
])

# 4.3 garantia.consultar
save_usersays("garantia.consultar_usersays_es.json", [
    utt(seg("quiero consultar la garantía de mi "), seg("lavadora", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("quiero consultar la garantía de mi "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("cuánto tiempo de garantía tiene la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto"), seg(" modelo "), seg("TH-LF900X", "modelo-producto", "modelo")),
    utt(seg("está en garantía mi "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto"), seg(" con número de serie "), seg("NF-219847-2024", "numero-serie", "numero_serie")),
    utt(seg("qué cubre la garantía del "), seg("lavavajillas", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("información sobre garantía del "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto")),
])

# 4.4 garantia.consultar - numero.serie
save_usersays("garantia.consultar - numero.serie_usersays_es.json", [
    utt(seg("mi número de serie es "), seg("LF-483921-2024", "numero-serie", "numero_serie")),
    utt(seg("el número es "), seg("NF-219847-2024", "numero-serie", "numero_serie")),
    utt(seg("el serial es "), seg("LF-156732-2023", "numero-serie", "numero_serie")),
])

# 4.5 consultar.caracteristicas
save_usersays("consultar.caracteristicas_usersays_es.json", [
    utt(seg("qué características tiene la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto"), seg(" modelo "), seg("TH-LF900X", "modelo-producto", "modelo")),
    utt(seg("especificaciones del "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto"), seg(" "), seg("TH-NF550C", "modelo-producto", "modelo")),
    utt(seg("cuántos litros tiene el "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("qué capacidad tiene la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto"), seg(" "), seg("TH-LF750X", "modelo-producto", "modelo")),
    utt(seg("dime las características del "), seg("lavavajillas", "tipo-electrodomestico", "tipo_producto"), seg(" "), seg("LV-14S", "modelo-producto", "modelo")),
    utt(seg("clase energética del "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("información técnica del "), seg("lavavajillas", "tipo-electrodomestico", "tipo_producto")),
])

# 4.6 consultar.manual
save_usersays("consultar.manual_usersays_es.json", [
    utt(seg("cómo configuro el programa "), seg("Algodón intensivo", "sys.any", "funcion"), seg(" de la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("cómo activo el "), seg("Modo Vacaciones", "sys.any", "funcion"), seg(" del "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("cómo limpio el filtro de la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("cómo funciona el "), seg("No Frost", "sys.any", "funcion"), seg(" del "), seg("frigorifico", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("instrucciones para el programa "), seg("Eco 40-60", "sys.any", "funcion"), seg(" de la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto")),
    utt(seg("cómo hacer la descalcificación de la "), seg("lavadora", "tipo-electrodomestico", "tipo_producto")),
])

# 4.7 devolucion.solicitar
save_usersays("devolucion.solicitar_usersays_es.json", [
    utt(seg("quiero devolver la lavadora porque "), seg("llegó dañada", "motivo-devolucion", "motivo")),
    utt(seg("quiero hacer una devolución, el frigorifico "), seg("no funciona", "motivo-devolucion", "motivo")),
    utt(seg("solicitar devolución por "), seg("producto dañado", "motivo-devolucion", "motivo")),
    utt(seg("quiero devolver mi compra, "), seg("no es lo que pedí", "motivo-devolucion", "motivo")),
    utt(seg("cómo puedo devolver mi lavavajillas")),
    utt(seg("política de devoluciones")),
])

# 4.8 garantia.reclamacion
save_usersays("garantia.reclamacion_usersays_es.json", [
    utt(seg("quiero reclamar la garantía, mi número de serie es "), seg("LF-483921-2024", "numero-serie", "numero_serie")),
    utt(seg("mi frigorifico serie "), seg("NF-219847-2024", "numero-serie", "numero_serie"), seg(" ha fallado y está en garantía")),
    utt(seg("iniciar proceso de garantía para "), seg("LF-156732-2023", "numero-serie", "numero_serie")),
    utt(seg("necesito reclamar la garantía de mi lavadora")),
    utt(seg("mi producto falló y está en garantía")),
])

# 4.9 comparar.productos
save_usersays("comparar.productos_usersays_es.json", [
    utt(seg("cuál es mejor el "), seg("TH-LF900X", "modelo-producto", "producto1"), seg(" o el "), seg("TH-LF750X", "modelo-producto", "producto2")),
    utt(seg("diferencias entre el "), seg("TH-NF550C", "modelo-producto", "producto1"), seg(" y el "), seg("NF-450C", "modelo-producto", "producto2")),
    utt(seg("compara la lavadora "), seg("TH-LF900X", "modelo-producto", "producto1"), seg(" con la "), seg("TH-LF1100X", "modelo-producto", "producto2")),
    utt(seg("qué diferencia hay entre "), seg("LV-12S", "modelo-producto", "producto1"), seg(" y "), seg("LV-14S", "modelo-producto", "producto2")),
])

print("\nUsersays OK")

# ─────────────────────────────────────────────────────────────────────────────
# PASO 5: Empaquetar TechHomeAsistente_v3.zip
# ─────────────────────────────────────────────────────────────────────────────
with zipfile.ZipFile(ZIP_OUT, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(BASE):
        for file in files:
            full = os.path.join(root, file)
            arcname = os.path.relpath(full, BASE)
            zf.write(full, arcname)

print(f"\nZIP created: {ZIP_OUT}")
files_in_zip = zipfile.ZipFile(ZIP_OUT).namelist()
print(f"Files in ZIP: {len(files_in_zip)}")
for f in sorted(files_in_zip):
    print(" ", f)
