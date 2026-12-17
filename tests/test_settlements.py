"""Exercise settlement joins and count checks without depending on live services."""
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from bargaining import render_ledger
from settlements import (DETAIL, MONTH, QUARTER, TOTALS, agreement, merge, read, validate)


class Ledger(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT/'web/data/settlements.json').read_text())
        self.by_id = {r['id']:r for r in self.data['records']}

    def test_edition(self):
        validate(self.data)
        self.assertEqual(len(self.by_id), 113)
        self.assertEqual(sum(r['employees'] for r in self.by_id.values()), 454484)
        self.assertEqual(sum('start' in r for r in self.by_id.values()), 71)
        self.assertEqual(sum('previous' in r for r in self.by_id.values()), 15)
        self.assertNotIn('previous', self.by_id['07990-12'])
        self.assertEqual(self.by_id['00506-15']['previous']['id'], '00506-14')
        self.assertEqual(self.by_id['13008-10']['increases'], [12,3,2.5])
        self.assertEqual(self.by_id['12740-08']['increases'], [3.5,3.5,None])
        self.assertEqual(self.by_id['09829-08']['increases'], [0,0,2])
        self.assertEqual(self.data['industries']['All industries']['2026']['firstYear'], 4)

    def test_never_publish_broken_links_or_counts(self):
        for field, value in [('start','2026-04-21'), ('employees',763), ('id','13008-10'),
                              ('settled','2026-05-25'), ('increases',[1,2])]:
            row = self.by_id['00506-15']
            old = row[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                row[field] = value
                validate(self.data)
            row[field] = old

    def test_mixed_units(self):
        fields = ['00506-15','Employer','Toronto','Ontario','Union','700 employees | Receivers',
                  'April 25, 2026','April 19, 2030','48.0','4.0','0.0','3.0','–','Without COLA']
        old = ['00506-14','Employer','Toronto','Union','690 employees | Drivers','Ontario','April 19, 2026']
        new = ['00506-15','Employer','Toronto','Union','700 employees | Receivers',
               'April 25, 2026','April 20, 2026 - April 19, 2030']
        def join():
            return agreement(fields,'Trading',MONTH,{new[0]:new},{new[0]:old})
        self.assertNotIn('previous', join())
        old[4] = '690 employees | Receivers'
        self.assertEqual(join()['previous']['id'], old[0])
        new[3] = 'Different union'
        with self.assertRaisesRegex(ValueError, 'Mismatched'):
            join()

    def test_conflicting_monthly_file_fails(self):
        single = ['00506-15','Employer','Toronto','Ontario','Union','700 employees | Receivers',
                  'April 25, 2026','April 19, 2030','48.0','4.0','0.0','3.0','–','Without COLA']
        labels = ['Q2 2026','Q3 2026','Q4 2026','Q1 2027']
        totals = [(w,'',[s,'1' if w==labels[0] else '–','700' if w==labels[0] else '–'])
                  for s in ['All industries','Trading'] for w in labels]
        totals.append(('2026','',['Trading','1','700','48.0','3.0','3.0']))
        changed = single.copy()
        changed[10] = '2.0'
        with self.assertRaisesRegex(ValueError, 'Conflicting editions'):
            merge({QUARTER:SimpleNamespace(rows=[(labels[0],'Trading',single)],periods=labels),
                   MONTH:SimpleNamespace(rows=[('April 2026','Trading',changed)],periods=range(12)),
                   TOTALS:SimpleNamespace(rows=totals)})

    def test_changed_columns(self):
        header = ''.join('<th>'+cell+'</th>' for cell in DETAIL)
        with self.assertRaisesRegex(ValueError, 'columns changed'):
            read(MONTH, '<summary>April 2026</summary><table><tr>'+
                 header.replace('Expiry date','Prior expiry')+'</tr></table></html>')

    def test_json_safe_in_html(self):
        self.by_id['00506-15']['employer'] = '</script><img onerror>'
        html, metadata = render_ledger(self.data, 'https://coolcode.ca/strikewatch/')
        self.assertNotIn('<img onerror>', html)
        self.assertEqual(metadata['dateModified'], self.data['asOf'])
