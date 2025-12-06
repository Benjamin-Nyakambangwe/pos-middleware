import logging
import socket
from typing import Any, Dict, Optional, Tuple

from django.conf import settings

from pos.models import TransactionJournal
from pos.services.state import next_stan_rrn
from pos.tcp_client import PosTcpClient
from pos.xml_codec import (
    build_admin,
    build_inquiry,
    build_transaction,
    parse_response,
)

logger = logging.getLogger(__name__)


def _format_stan(stan: int) -> str:
    return f"{stan:06d}"


def _format_rrn(rrn: int) -> str:
    return f"{rrn:012d}"


def _is_terminal_response(xml_text: str) -> bool:
    parsed = parse_response(xml_text)
    element = parsed.get("element") or ""
    return element.endswith("Transaction") or element.endswith("Error") or element.endswith("Admin")


class PosService:
    def __init__(self) -> None:
        self.client = PosTcpClient(
            settings.POS_HOST,
            settings.POS_PORT,
            timeout=settings.POS_TIMEOUT_SECONDS,
            reconnect_delay=settings.POS_RECONNECT_DELAY_SECONDS,
        )
        self.terminal_id = settings.POS_TERMINAL_ID
        self.currency_code = settings.POS_CURRENCY_CODE

    # ---- Session management ----
    def init_session(self) -> Dict[str, Any]:
        xml = build_admin("INIT", self.terminal_id)
        resp_xml = self.client.send_xml(xml)
        return parse_response(resp_xml) | {"raw_xml": resp_xml}

    def close_session(self) -> Dict[str, Any]:
        xml = build_admin("CLOSE", self.terminal_id)
        resp_xml = self.client.send_xml(xml)
        return parse_response(resp_xml) | {"raw_xml": resp_xml}

    # ---- Financial transactions ----
    def purchase(self, amount_minor: int) -> Dict[str, Any]:
        return self._financial_txn("PURCHASE", amount_minor, None)

    def deposit(self, amount_minor: int) -> Dict[str, Any]:
        # ExtendedTransactionType 6501 for Change into Wallet
        return self._financial_txn("DEPOSIT", amount_minor, "6501")

    def refund(self, amount_minor: int) -> Dict[str, Any]:
        return self._financial_txn("REFUND", amount_minor, None)

    def reversal(self, original: Dict[str, Any]) -> Dict[str, Any]:
        """
        Manual reversal using original transaction details.
        Expected keys in original: txn_type, stan, rrn, amount_minor, currency_code, extended_type.
        """
        stan = _format_stan(int(original["stan"]))
        rrn = _format_rrn(int(original["rrn"]))
        xml = build_transaction(
            original["txn_type"],
            self.terminal_id,
            stan,
            original.get("amount_minor"),
            original.get("currency_code", self.currency_code),
            extended_type=original.get("extended_type"),
            reversal=True,
            retrieval_ref=rrn,
        )
        resp_xml = self.client.send_xml(xml)
        parsed = parse_response(resp_xml)
        self._log_journal(
            stan=int(stan),
            rrn=int(rrn),
            txn_type=f"REVERSAL-{original['txn_type']}",
            amount_minor=original.get("amount_minor"),
            currency_code=original.get("currency_code", self.currency_code),
            parsed=parsed,
            raw_request=xml,
            raw_response=resp_xml,
            reversal=True,
        )
        return parsed | {"raw_xml": resp_xml, "reversal": True}

    # ---- Inquiry ----
    def balance_inquiry(self) -> Dict[str, Any]:
        stan, rrn = next_stan_rrn()
        xml = build_inquiry("BALANCE", self.terminal_id, _format_stan(stan), self.currency_code)
        resp_xml = self.client.send_xml(xml)
        parsed = parse_response(resp_xml)
        self._log_journal(
            stan=stan,
            rrn=rrn,
            txn_type="BALANCE",
            amount_minor=None,
            currency_code=self.currency_code,
            parsed=parsed,
            raw_request=xml,
            raw_response=resp_xml,
            reversal=False,
        )
        return parsed | {"raw_xml": resp_xml}

    def status_inquiry(self, transaction_id: str) -> Dict[str, Any]:
        stan, rrn = next_stan_rrn()
        xml = build_inquiry("TRAN_INQUIRY", self.terminal_id, transaction_id, self.currency_code)
        resp_xml = self.client.send_xml(xml)
        parsed = parse_response(resp_xml)
        self._log_journal(
            stan=stan,
            rrn=rrn,
            txn_type="STATUS",
            amount_minor=None,
            currency_code=self.currency_code,
            parsed=parsed,
            raw_request=xml,
            raw_response=resp_xml,
            reversal=False,
        )
        return parsed | {"raw_xml": resp_xml}

    # ---- Internal helpers ----
    def _financial_txn(self, txn_type: str, amount_minor: int, extended_type: Optional[str]) -> Dict[str, Any]:
        stan, rrn = next_stan_rrn()
        stan_str, rrn_str = _format_stan(stan), _format_rrn(rrn)
        xml = build_transaction(
            txn_type,
            self.terminal_id,
            stan_str,
            amount_minor,
            self.currency_code,
            extended_type=extended_type,
            retrieval_ref=rrn_str,
        )
        try:
            responses = self.client.send_xml_collect(xml, _is_terminal_response)
            final_xml = responses[-1]
            events = [parse_response(r) for r in responses[:-1]]
            parsed = parse_response(final_xml)
            self._log_journal(
                stan=stan,
                rrn=rrn,
                txn_type=txn_type,
                amount_minor=amount_minor,
                currency_code=self.currency_code,
                parsed=parsed,
                raw_request=xml,
                raw_response=final_xml,
                reversal=False,
            )
            return parsed | {"raw_xml": final_xml, "timeout": False, "events": events}
        except socket.timeout:
            logger.warning("Transaction timed out, sending reversal: %s", txn_type)
            self._log_journal(
                stan=stan,
                rrn=rrn,
                txn_type=txn_type,
                amount_minor=amount_minor,
                currency_code=self.currency_code,
                parsed={"response_code": "TO"},
                raw_request=xml,
                raw_response="",
                reversal=False,
            )
            reversal_resp = self._send_reversal(
                txn_type=txn_type,
                stan=stan_str,
                rrn=rrn_str,
                amount_minor=amount_minor,
                extended_type=extended_type,
            )
            return reversal_resp | {"timeout": True, "events": []}

    def confirm_transaction(
        self,
        transaction_id: str,
        amount_minor: int,
        currency_code: Optional[str] = None,
        txn_type: str = "PURCHASE",
    ) -> Dict[str, Any]:
        """
        Confirm a previous transaction (MessageType=CONFIRM) using the original TransactionId.
        """
        stan_int = int(transaction_id)
        stan_str = _format_stan(stan_int)
        rrn = next_stan_rrn()[1]  # allocate an rrn for journaling
        xml = build_transaction(
            txn_type,
            self.terminal_id,
            stan_str,
            amount_minor,
            currency_code or self.currency_code,
            message_type="CONFIRM",
        )
        responses = self.client.send_xml_collect(xml, _is_terminal_response)
        final_xml = responses[-1]
        events = [parse_response(r) for r in responses[:-1]]
        parsed = parse_response(final_xml)
        self._log_journal(
            stan=stan_int,
            rrn=rrn,
            txn_type=f"CONFIRM-{txn_type}",
            amount_minor=amount_minor,
            currency_code=currency_code or self.currency_code,
            parsed=parsed,
            raw_request=xml,
            raw_response=final_xml,
            reversal=False,
        )
        return parsed | {"raw_xml": final_xml, "events": events}

    def reverse_transaction(
        self,
        transaction_id: str,
        amount_minor: int,
        currency_code: Optional[str] = None,
        txn_type: str = "PURCHASE",
        extended_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send a reversal for a prior transaction using its TransactionId and amount.
        """
        stan_int = int(transaction_id)
        stan_str = _format_stan(stan_int)
        rrn = next_stan_rrn()[1]  # allocate rrn for journaling
        xml = build_transaction(
            txn_type,
            self.terminal_id,
            stan_str,
            amount_minor,
            currency_code or self.currency_code,
            extended_type=extended_type,
            reversal=True,
        )
        responses = self.client.send_xml_collect(xml, _is_terminal_response)
        final_xml = responses[-1]
        events = [parse_response(r) for r in responses[:-1]]
        parsed = parse_response(final_xml)
        self._log_journal(
            stan=stan_int,
            rrn=rrn,
            txn_type=f"REVERSAL-{txn_type}",
            amount_minor=amount_minor,
            currency_code=currency_code or self.currency_code,
            parsed=parsed,
            raw_request=xml,
            raw_response=final_xml,
            reversal=True,
        )
        return parsed | {"raw_xml": final_xml, "events": events, "reversal": True}

    def _send_reversal(
        self,
        txn_type: str,
        stan: str,
        rrn: str,
        amount_minor: int,
        extended_type: Optional[str],
    ) -> Dict[str, Any]:
        xml = build_transaction(
            txn_type,
            self.terminal_id,
            stan,
            amount_minor,
            self.currency_code,
            extended_type=extended_type,
            reversal=True,
            retrieval_ref=rrn,
        )
        resp_xml = self.client.send_xml(xml)
        parsed = parse_response(resp_xml)
        self._log_journal(
            stan=int(stan),
            rrn=int(rrn),
            txn_type=f"REVERSAL-{txn_type}",
            amount_minor=amount_minor,
            currency_code=self.currency_code,
            parsed=parsed,
            raw_request=xml,
            raw_response=resp_xml,
            reversal=True,
        )
        return parsed | {"raw_xml": resp_xml, "reversal": True}

    @staticmethod
    def _log_journal(
        stan: int,
        rrn: int,
        txn_type: str,
        amount_minor: Optional[int],
        currency_code: str,
        parsed: Dict[str, Any],
        raw_request: str,
        raw_response: str,
        reversal: bool,
    ) -> None:
        TransactionJournal.objects.create(
            stan=stan,
            rrn=rrn,
            txn_type=txn_type,
            amount_minor=amount_minor,
            currency_code=currency_code,
            response_code=parsed.get("response_code") or "",
            message_reason_code=parsed.get("message_reason_code") or "",
            reversal=reversal,
            raw_request=raw_request,
            raw_response=raw_response,
        )

