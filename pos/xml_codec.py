import xml.etree.ElementTree as ET
from typing import Any, Dict, Optional

NAMESPACE = "http://www.mosaicsoftware.com/Postilion/eSocket.POS/"
ESP_TAG = f"{{{NAMESPACE}}}"
ET.register_namespace("Esp", NAMESPACE)


def _build_root() -> ET.Element:
    return ET.Element(f"{ESP_TAG}Interface", {"Version": "1.0"})


def build_admin(action: str, terminal_id: str) -> str:
    root = _build_root()
    ET.SubElement(root, f"{ESP_TAG}Admin", {"Action": action, "TerminalId": terminal_id})
    return ET.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")


def build_transaction(
    txn_type: str,
    terminal_id: str,
    transaction_id: str,
    amount_minor: Optional[int],
    currency_code: str,
    extended_type: Optional[str] = None,
    reversal: bool = False,
    retrieval_ref: Optional[str] = None,
    message_type: Optional[str] = None,
) -> str:
    root = _build_root()
    attrs = {
        "Type": txn_type,
        "TerminalId": terminal_id,
        "TransactionId": transaction_id,
        "CurrencyCode": currency_code,
    }
    if amount_minor is not None:
        attrs["TransactionAmount"] = str(amount_minor)
    if extended_type:
        attrs["ExtendedTransactionType"] = extended_type
    if reversal:
        attrs["Reversal"] = "TRUE"
    if retrieval_ref:
        attrs["RetrievalRefNr"] = retrieval_ref
    if message_type:
        attrs["MessageType"] = message_type
    ET.SubElement(root, f"{ESP_TAG}Transaction", attrs)
    return ET.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")


def build_inquiry(
    inquiry_type: str,
    terminal_id: str,
    transaction_id: str,
    currency_code: str,
) -> str:
    root = _build_root()
    attrs = {
        "Type": inquiry_type,
        "TerminalId": terminal_id,
        "TransactionId": transaction_id,
        "CurrencyCode": currency_code,
    }
    ET.SubElement(root, f"{ESP_TAG}Inquiry", attrs)
    return ET.tostring(root, encoding="utf-8", xml_declaration=False).decode("utf-8")


def parse_response(xml_text: str) -> Dict[str, Any]:
    tree = ET.fromstring(xml_text)
    # Pick first child element (Admin/Transaction/Inquiry)
    child = next(iter(tree), None)
    if child is None:
        return {}
    attrs = child.attrib
    return {
        "element": child.tag,
        "response_code": attrs.get("ResponseCode"),
        "message_reason_code": attrs.get("MessageReasonCode"),
        "transaction_id": attrs.get("TransactionId"),
        "retrieval_ref": attrs.get("RetrievalRefNr"),
        "raw_attributes": attrs,
    }

