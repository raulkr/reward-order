import json
from pathlib import Path
import unittest
from reward_order import check, unique

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.spec = {"cases":{"a":{"expected":1},"b":{},"c":{}},
                     "relations":[["a",">","b"],["b","=","c"],["c","<","a"]]}
        self.observed = dict(a=1, b=0.7, c=0.7)
    def test_success(self):
        self.assertEqual(check(self.spec, self.observed)['passed'],4)
    def test_tie(self):
        self.assertEqual(len(check(self.spec, dict(self.observed,c=0.6))['failures']),1)
    def test_order(self):
        self.assertEqual(len(check(self.spec,dict(a=1,b=1,c=1))['failures']),2)
    def test_value(self):
        self.assertEqual(len(check(self.spec, dict(self.observed,a=0.99))['failures']),1)
    def test_invalid_data(self):
        for value in [None,False,'1',[],{},-1,1.1,float('inf'),float('nan')]:
            with self.assertRaises(ValueError):
                check(self.spec,dict(self.observed,a=value))
        with self.assertRaises(ValueError):
            json.loads('{"a":1, "a":0}',object_pairs_hook=unique)
    def test_missing_or_extra(self):
        for data in [dict(a=1,b=0.7),dict(self.observed,d=0.5)]:
            with self.assertRaises(ValueError):
                check(self.spec,data)
    def test_no_assertions(self):
        with self.assertRaises(ValueError):
            check({'cases':{'a':{}}},{'a':1})
    def test_tolerance(self):
        self.assertEqual(check(self.spec, dict(self.observed,c=0.70000000001))['passed'],4)
        self.assertEqual(check(self.spec, dict(self.observed,c=0.70000000001),0)['passed'],3)
    def test_published(self):
        root = Path(__file__).resolve().parent
        result = check(json.loads((root/'checks/ci-budget.json').read_text()),
                       json.loads((root/'results/observed.json').read_text()))
        self.assertEqual(result['passed'],15)

if __name__ == '__main__':
    unittest.main()
