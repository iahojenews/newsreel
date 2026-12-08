import unittest

from newsreel.cli import node_ok


class NodeVersion(unittest.TestCase):
    def test_minimum_from_hyperframes(self):
        self.assertTrue(node_ok('v22.19.0'))
        self.assertTrue(node_ok('v26.13.1'))
        self.assertFalse(node_ok('v22.18.9'))
        self.assertFalse(node_ok('v20.20.2'))
        self.assertFalse(node_ok(''))


if __name__ == '__main__':
    unittest.main()
