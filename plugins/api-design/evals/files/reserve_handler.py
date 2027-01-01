# inventory-service/handlers/stock.py
# PATCH /v1/warehouses/{wh}/items/{sku}   body: {"on_hand": <int>}
#
# Pickers' handheld scanners reserve stock like this:
#   1. GET the item           -> {"sku": "A-100", "on_hand": 3}
#   2. compute on_hand - qty  locally on the device
#   3. PATCH the item with the new on_hand
#
# Two pickers grabbing the last units at the same time is common during peak.

from flask import Blueprint, jsonify, request

from .db import Item, session

bp = Blueprint("stock", __name__)


@bp.get("/v1/warehouses/<wh>/items/<sku>")
def get_item(wh, sku):
    item = session.get(Item, (wh, sku))
    return jsonify({"sku": item.sku, "on_hand": item.on_hand})


@bp.patch("/v1/warehouses/<wh>/items/<sku>")
def patch_item(wh, sku):
    body = request.get_json()
    item = session.get(Item, (wh, sku))
    if body["on_hand"] < 0:
        return jsonify({"error": "on_hand cannot be negative"}), 400
    item.on_hand = body["on_hand"]
    session.commit()
    return jsonify({"sku": item.sku, "on_hand": item.on_hand})
