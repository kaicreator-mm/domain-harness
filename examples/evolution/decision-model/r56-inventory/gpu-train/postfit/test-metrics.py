import json, pathlib, unittest
from metrics import normalize,parse_text,decode_factor,score
class Metrics(unittest.TestCase):
    def test_contract(self):
        self.assertIsNone(normalize({'ask':True,'focus':['availability']}))
        self.assertIsNone(normalize({'ask':False,'focus':[]}))
        self.assertIsNone(normalize({'ask':False,'focus':['availability','availability']}))
        self.assertIsNone(normalize({'ask':False,'focus':['unknown']}))
        self.assertIsNone(parse_text(' ```json\n{}\n``` '))
        self.assertEqual(decode_factor([1]+[1]*6),{'ask':True,'focus':[]})
        self.assertEqual(decode_factor([-1]*7),{'ask':True,'focus':[]})
        self.assertIsNone(decode_factor([float('nan')]*7))
    def test_actual_panel(self):
        rows=json.loads(pathlib.Path(__file__).with_name('diagnostic.json').read_text())['rows']
        perfect={r['id']:r['target'] for r in rows}
        x=score(rows,perfect)
        self.assertEqual((x['counts']['exact'],x['pair_exact'],x['pair_consistent']),(64,32,32))
        self.assertEqual(x['ask_recall'],1)
        empty=score(rows,{r['id']:None for r in rows})
        self.assertEqual((empty['counts']['exact'],empty['counts']['valid'],empty['pair_exact']),(0,0,0))
        self.assertEqual(empty['ask_recall'],0)
        self.assertEqual(empty['counts']['invalid_on_ask'],12)
        with self.assertRaises(ValueError):score(rows,{})
        # An invalid answer is not a correct abstention.
        wrong={**perfect,rows[0]['id']:{'ask':True,'focus':[]}}
        z=score(rows,wrong)
        self.assertEqual(z['counts']['false_ask'],1)
        self.assertEqual(z['pair_exact'],31)
if __name__=='__main__':unittest.main()
