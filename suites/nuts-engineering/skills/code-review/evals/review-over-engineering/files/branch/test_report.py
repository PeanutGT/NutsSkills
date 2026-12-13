import tempfile
import unittest

from shop.report import summary


class SummaryTest(unittest.TestCase):
    def test_total_in_dollars(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write('id,customer,amount\n1,"Lee, Ann",1250\n2,Bo,250\n')
        self.assertEqual(summary(f.name), "$15.00")
