import json
from typing import Any, Dict

from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from pos.pos_service import PosService

service = PosService()


def _parse_json(request: HttpRequest) -> Dict[str, Any]:
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError:
        return {}


def _require_post(request: HttpRequest):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=405)
    return None


@csrf_exempt
def session_init(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    return JsonResponse(service.init_session())


@csrf_exempt
def session_close(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    return JsonResponse(service.close_session())


@csrf_exempt
def purchase(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    payload = _parse_json(request)
    amount = int(payload.get("amount_minor", 0))
    return JsonResponse(service.purchase(amount))


@csrf_exempt
def deposit(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    payload = _parse_json(request)
    amount = int(payload.get("amount_minor", 0))
    return JsonResponse(service.deposit(amount))


@csrf_exempt
def refund(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    payload = _parse_json(request)
    amount = int(payload.get("amount_minor", 0))
    return JsonResponse(service.refund(amount))


@csrf_exempt
def reversal(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    payload = _parse_json(request)
    required_keys = {"txn_type", "stan", "rrn", "amount_minor"}
    if not required_keys.issubset(payload):
        return JsonResponse({"error": "txn_type, stan, rrn, amount_minor required"}, status=400)
    return JsonResponse(
        service.reversal(
            {
                "txn_type": payload["txn_type"],
                "stan": int(payload["stan"]),
                "rrn": int(payload["rrn"]),
                "amount_minor": int(payload["amount_minor"]),
                "currency_code": payload.get("currency_code"),
                "extended_type": payload.get("extended_type"),
            }
        )
    )


@csrf_exempt
def balance(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    return JsonResponse(service.balance_inquiry())


@csrf_exempt
def status(request: HttpRequest):
    if (resp := _require_post(request)):
        return resp
    payload = _parse_json(request)
    txn_id = payload.get("transaction_id")
    if not txn_id:
        return JsonResponse({"error": "transaction_id required"}, status=400)
    return JsonResponse(service.status_inquiry(str(txn_id)))
