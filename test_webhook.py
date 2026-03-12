"""Test all 9 intents against the webhook."""
import json
import time
import urllib.request
import urllib.error

URL = "http://localhost:8001/webhook"
SESSION = "projects/techhomeasistente-wjuy/agent/sessions/test-session-001"

TESTS = [
    {
        "label": "1. resolver.averia",
        "payload": {
            "responseId": "test-1", "session": SESSION,
            "queryResult": {
                "queryText": "mi lavadora no enciende",
                "action": "resolver.averia",
                "parameters": {"tipo_producto": "lavadora", "sintoma": "no enciende"},
                "intent": {"displayName": "resolver.averia", "name": ""},
                "intentDetectionConfidence": 0.95,
                "outputContexts": []
            }
        }
    },
    {
        "label": "2. resolver.averia - codigo.error",
        "payload": {
            "responseId": "test-2", "session": SESSION,
            "queryResult": {
                "queryText": "aparece el código E3",
                "action": "",
                "parameters": {"codigo_error": "E3", "tipo_producto": "lavadora"},
                "intent": {"displayName": "resolver.averia - codigo.error", "name": ""},
                "intentDetectionConfidence": 0.93,
                "outputContexts": []
            }
        }
    },
    {
        "label": "3. garantia.consultar",
        "payload": {
            "responseId": "test-3", "session": SESSION,
            "queryResult": {
                "queryText": "quiero consultar la garantía de mi frigorifico",
                "action": "garantia.consultar",
                "parameters": {"tipo_producto": "frigorifico", "numero_serie": "NF-219847-2024"},
                "intent": {"displayName": "garantia.consultar", "name": ""},
                "intentDetectionConfidence": 0.91,
                "outputContexts": []
            }
        }
    },
    {
        "label": "4. garantia.consultar - numero.serie",
        "payload": {
            "responseId": "test-4", "session": SESSION,
            "queryResult": {
                "queryText": "mi número de serie es LF-483921-2024",
                "action": "",
                "parameters": {"numero_serie": "LF-483921-2024"},
                "intent": {"displayName": "garantia.consultar - numero.serie", "name": ""},
                "intentDetectionConfidence": 0.90,
                "outputContexts": []
            }
        }
    },
    {
        "label": "5. consultar.caracteristicas",
        "payload": {
            "responseId": "test-5", "session": SESSION,
            "queryResult": {
                "queryText": "qué características tiene la lavadora modelo TH-LF900X",
                "action": "consultar.caracteristicas",
                "parameters": {"tipo_producto": "lavadora", "modelo": "TH-LF900X"},
                "intent": {"displayName": "consultar.caracteristicas", "name": ""},
                "intentDetectionConfidence": 0.90,
                "outputContexts": []
            }
        }
    },
    {
        "label": "6. consultar.manual",
        "payload": {
            "responseId": "test-6", "session": SESSION,
            "queryResult": {
                "queryText": "cómo activo el Modo Vacaciones del frigorifico",
                "action": "consultar.manual",
                "parameters": {"tipo_producto": "frigorifico", "funcion": "Modo Vacaciones"},
                "intent": {"displayName": "consultar.manual", "name": ""},
                "intentDetectionConfidence": 0.88,
                "outputContexts": []
            }
        }
    },
    {
        "label": "7. devolucion.solicitar",
        "payload": {
            "responseId": "test-7", "session": SESSION,
            "queryResult": {
                "queryText": "quiero devolver el lavavajillas porque no funciona",
                "action": "devolucion.solicitar",
                "parameters": {"motivo": "no funciona", "fecha_compra": ""},
                "intent": {"displayName": "devolucion.solicitar", "name": ""},
                "intentDetectionConfidence": 0.87,
                "outputContexts": []
            }
        }
    },
    {
        "label": "8. garantia.reclamacion",
        "payload": {
            "responseId": "test-8", "session": SESSION,
            "queryResult": {
                "queryText": "quiero reclamar la garantía, mi número de serie es LF-483921-2024",
                "action": "garantia.reclamacion",
                "parameters": {"numero_serie": "LF-483921-2024", "descripcion_problema": "la lavadora no enciende"},
                "intent": {"displayName": "garantia.reclamacion", "name": ""},
                "intentDetectionConfidence": 0.89,
                "outputContexts": []
            }
        }
    },
    {
        "label": "9. comparar.productos",
        "payload": {
            "responseId": "test-9", "session": SESSION,
            "queryResult": {
                "queryText": "compara el TH-LF900X con el TH-LF750X",
                "action": "comparar.productos",
                "parameters": {"producto1": "TH-LF900X", "producto2": "TH-LF750X"},
                "intent": {"displayName": "comparar.productos", "name": ""},
                "intentDetectionConfidence": 0.86,
                "outputContexts": []
            }
        }
    },
]

for i, test in enumerate(TESTS):
    if i > 0:
        time.sleep(4)  # avoid Groq rate limit (30 req/min)
    print(f"\n{'='*60}")
    print(f"  {test['label']}")
    print(f"{'='*60}")
    body = json.dumps(test["payload"]).encode("utf-8")
    req = urllib.request.Request(
        URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            text = result.get("fulfillmentText", result)
            print(f"  RESPONSE: {text}")
    except urllib.error.HTTPError as e:
        body_err = e.read().decode("utf-8")
        print(f"  ERROR {e.code}: {body_err}")
    except Exception as e:
        print(f"  EXCEPTION: {e}")
