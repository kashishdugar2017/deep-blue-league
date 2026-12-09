"""Paying the season fee online with Razorpay.

Switched on only when the three Razorpay values are set on the server:
RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET and RAZORPAY_WEBHOOK_SECRET.
They are never written in the code.
"""

import base64
import hashlib
import hmac
import json
import os
import urllib.request

FEE_PAISE = 200000          # ₹2,000
API = "https://api.razorpay.com/v1"


def key_id():
    return os.environ.get("RAZORPAY_KEY_ID", "")


def switched_on():
    return bool(key_id() and os.environ.get("RAZORPAY_KEY_SECRET"))


def _auth():
    raw = f"{key_id()}:{os.environ.get('RAZORPAY_KEY_SECRET', '')}".encode()
    return "Basic " + base64.b64encode(raw).decode()


def create_order(receipt, notes):
    """Asks Razorpay for an order of ₹2,000. Returns the order id."""
    body = json.dumps({"amount": FEE_PAISE, "currency": "INR",
                       "receipt": receipt[:40], "notes": notes}).encode()
    req = urllib.request.Request(API + "/orders", data=body, method="POST",
                                 headers={"Authorization": _auth(),
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as reply:
        return json.load(reply)["id"]


def _same(expected, given):
    return hmac.compare_digest(expected, given or "")


def payment_is_real(order_id, payment_id, signature):
    """Checks the signature Razorpay gives the browser after a payment."""
    secret = os.environ.get("RAZORPAY_KEY_SECRET", "").encode()
    expected = hmac.new(secret, f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return bool(secret) and _same(expected, signature)


def webhook_is_real(raw_body, signature):
    """Checks the signature on a message Razorpay sends straight to the server."""
    secret = os.environ.get("RAZORPAY_WEBHOOK_SECRET", "").encode()
    expected = hmac.new(secret, raw_body, hashlib.sha256).hexdigest()
    return bool(secret) and _same(expected, signature)
