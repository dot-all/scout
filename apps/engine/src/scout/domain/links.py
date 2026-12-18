from urllib.parse import quote

TENDER_PAGE = "https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx"


def public_tender_url(code: str) -> str:
    return f"{TENDER_PAGE}?idlicitacion={quote(code)}"
