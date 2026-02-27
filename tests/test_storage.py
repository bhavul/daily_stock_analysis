# -*- coding: utf-8 -*-
import unittest
import sys
import os

# Ensure src module can be imported
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.storage import DatabaseManager

class TestStorage(unittest.TestCase):

    def test_parse_sniper_value(self):
        """Test parsing sniper point values"""

        # 1. Normal numeric values
        self.assertEqual(DatabaseManager._parse_sniper_value(100), 100.0)
        self.assertEqual(DatabaseManager._parse_sniper_value(100.5), 100.5)
        self.assertEqual(DatabaseManager._parse_sniper_value("100"), 100.0)
        self.assertEqual(DatabaseManager._parse_sniper_value("100.5"), 100.5)

        # 2. Contains Chinese description and "yuan"
        self.assertEqual(DatabaseManager._parse_sniper_value("建议在 100 元附近买入"), 100.0)
        self.assertEqual(DatabaseManager._parse_sniper_value("价格：100.5元"), 100.5)

        # 3. Contains interfering numbers (fixed bug scenario)
        # Previously "MA5" would be incorrectly extracted as 5.0; now it should extract 100 before "yuan"
        text_bug = "无法给出。需等待MA5数据恢复，在股价回踩MA5且乖离率<2%时考虑100元"
        self.assertEqual(DatabaseManager._parse_sniper_value(text_bug), 100.0)

        # 4. More interference scenarios
        text_complex = "MA10为20.5，建议在30元买入"
        self.assertEqual(DatabaseManager._parse_sniper_value(text_complex), 30.0)

        text_multiple = "支撑位10元，阻力位20元"  # Should extract the number before the last "yuan", i.e. 20
        # Current logic finds the last colon, then the first "yuan" after it, and extracts the number in between.
        # Test the case without a colon
        self.assertEqual(DatabaseManager._parse_sniper_value("30元"), 30.0)

        # Test multiple numbers before "yuan"
        self.assertEqual(DatabaseManager._parse_sniper_value("MA5 10 20元"), 20.0)

        # 5. Fallback: no "yuan" character — extracts last non-MA number
        self.assertEqual(DatabaseManager._parse_sniper_value("102.10-103.00（MA5附近）"), 103.0)
        self.assertEqual(DatabaseManager._parse_sniper_value("97.62-98.50（MA10附近）"), 98.5)
        self.assertEqual(DatabaseManager._parse_sniper_value("93.40下方（MA20支撑）"), 93.4)
        self.assertEqual(DatabaseManager._parse_sniper_value("108.00-110.00（前期高点阻力）"), 110.0)

        # 6. Invalid input
        self.assertIsNone(DatabaseManager._parse_sniper_value(None))
        self.assertIsNone(DatabaseManager._parse_sniper_value(""))
        self.assertIsNone(DatabaseManager._parse_sniper_value("没有数字"))
        self.assertIsNone(DatabaseManager._parse_sniper_value("MA5但没有元"))

if __name__ == '__main__':
    unittest.main()
