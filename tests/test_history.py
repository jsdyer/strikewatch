from pathlib import Path
import copy
import json
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'scripts'))
from history_view import render_history, validate
from publish import BASE, link


class History(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((root/'web/data/history.json').read_text())

    def test_custom_case_included_and_escaped(self):
        row = dict(self.data['cases'][0], id='new-case-2025', name='Test <service>', category='New & local',
                   start='2025-02-12', end='2025-03-10')
        self.data['cases'].append(row)
        html, dataset = render_history(self.data, link, BASE)
        self.assertIn('Test &lt;service&gt;', html)
        self.assertIn('data-group="New &amp; local"', html)
        self.assertEqual(html.count('class="past-case"'),len(self.data['cases']))
        self.assertIn(str(len(self.data['cases'])),dataset['description'])

    def test_reject_inconsistent_case(self):
        first=self.data['cases'][0]
        for bad in [{'end':'1918-03-22'}, {'outcome':''}, {'end':'2099-01-01'},
                    {'sources':[['Site','javascript:alert(1)'],first['sources'][0]]}, {'sources':[]},
                    {'id':self.data['cases'][1]['id']}]:
            changed=copy.deepcopy(self.data)
            changed['cases'][0].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate(changed)

    def test_daily_counts_and_dates(self):
        row=next(r for r in self.data['cases'] if r['id']=='westjet-2024')
        html,_=render_history(self.data,link,BASE)
        self.assertIn('412 were due to fly on later dates.',html)
        self.assertIn('1,171',html)
        self.assertEqual(html.count('class="later"'),4)
        row['chart']['counts'][0]+=1
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_related_case(self):
        html,_=render_history(self.data,link,BASE)
        self.assertIn('class="compare" href="#metro-vancouver-2001"',html)
        self.data['related']['westjet-2024']='missing'
        with self.assertRaises(ValueError):
            render_history(self.data,link,BASE)
