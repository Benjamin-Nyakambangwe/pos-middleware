from django.test import TestCase

from pos.services import state
from pos.tcp_client import PosTcpClient
from pos.xml_codec import build_transaction, parse_response


class StateTests(TestCase):
    def test_wrap_increment(self):
        self.assertEqual(
            state._wrap_increment(state.MAX_COUNTER),
            state.MIN_COUNTER,
        )

    def test_next_stan_rrn_increments(self):
        first_stan, first_rrn = state.next_stan_rrn()
        second_stan, second_rrn = state.next_stan_rrn()
        self.assertEqual(second_stan, first_stan + 1 if first_stan < state.MAX_COUNTER else state.MIN_COUNTER)
        self.assertEqual(second_rrn, first_rrn + 1 if first_rrn < state.MAX_COUNTER else state.MIN_COUNTER)


class TcpClientTests(TestCase):
    def test_build_frame_short(self):
        payload = b"abc"
        frame = PosTcpClient._build_frame(payload)
        self.assertEqual(frame[:2], bytes([0, len(payload)]))
        self.assertEqual(frame[2:], payload)


class XmlCodecTests(TestCase):
    def test_parse_response(self):
        sample = """
        <Esp:Interface xmlns:Esp="http://www.mosaicsoftware.com/Postilion/eSocket.POS/" Version="1.0">
            <Esp:Transaction ResponseCode="00" MessageReasonCode="0" TransactionId="123456" RetrievalRefNr="654321"/>
        </Esp:Interface>
        """
        parsed = parse_response(sample)
        self.assertEqual(parsed["response_code"], "00")
        self.assertEqual(parsed["transaction_id"], "123456")
        self.assertEqual(parsed["retrieval_ref"], "654321")

    def test_build_transaction_includes_attrs(self):
        xml = build_transaction("PURCHASE", "TERM0001", "123456", 500, "840")
        self.assertIn('TransactionAmount="500"', xml)
        self.assertIn('Type="PURCHASE"', xml)

    def test_build_transaction_confirm(self):
        xml = build_transaction("PURCHASE", "TERM0001", "123456", 500, "840", message_type="CONFIRM")
        self.assertIn('MessageType="CONFIRM"', xml)

# Create your tests here.
