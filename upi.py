"""A UPI QR code for the season fee, shown after signing up.

Only appears when DBL_UPI_ID (for example someone@okbank) is set on the
server. DBL_UPI_NAME is the name shown in the payer's UPI app. Neither is
written in the code.
"""

import io
import os
import urllib.parse

import qrcode
import qrcode.image.svg

FEE_RUPEES = 2000


def upi_id():
    return os.environ.get("DBL_UPI_ID", "").strip()


def pay_link(swimmer):
    """The upi:// link: opens any UPI app with ₹2,000 and a note filled in."""
    query = urllib.parse.urlencode({
        "pa": upi_id(),
        "pn": os.environ.get("DBL_UPI_NAME", "Deep Blue League"),
        "am": f"{FEE_RUPEES}.00",
        "cu": "INR",
        "tn": f"DBL {swimmer}"[:50],
    }, quote_via=urllib.parse.quote)
    return "upi://pay?" + query


def qr_svg(link):
    """The QR code as an SVG picture."""
    image = qrcode.make(link, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    out = io.BytesIO()
    image.save(out)
    return out.getvalue().decode()
