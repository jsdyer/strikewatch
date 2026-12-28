import json, re,sys, tempfile,unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
import shutil
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from build import ROOT,build
from publish import situation,BASE,PAGES,spotlight,dated_case,tribunal,detail
class Publication(unittest.TestCase):
    def test_live_review_safeguards(self):
        d=json.loads((ROOT/'web/data/watch.json').read_text())
        pilot=next(x for x in d['records'] if x['id']=='porter')
        pilot['reviewedAt']='2026-12-17T05:45:00Z'
        now=datetime(2026,12,17,6,tzinfo=timezone.utc)
        status={'porter':{'state':'tentative','checkedAt':'2026-12-17T05:54:00Z'}}
        self.assertEqual(situation(d,status,now)[0],'tentative')
        self.assertEqual(situation(d,{},now)[0],'unavailable')
        for obj in [{'porter':{'state':'changed'}},{'porter':{'state':'notice'}},
                    {'headlines':[{'topic':'porter','publishedAt':'2026-12-17T05:55:00Z'}]}]:
            self.assertEqual(situation(d,obj,now)[0],'review')
        self.assertEqual(situation(d,status,datetime(2026,12,22,tzinfo=timezone.utc))[0],'review')
        for day in (17,18,24):
            for state in ('unavailable','tentative','changed','notice'):
                html=spotlight(d,{'porter':{'state':state}},datetime(2026,12,day,tzinfo=timezone.utc))
                self.assertIn('tentative deal',html)
                self.assertIn('href="https://poe.alpa.org/"',html)
                self.assertNotIn('/conciliation',html)
                self.assertNotIn('could strike as early',html)
                self.assertNotIn('data-porterstamp',html)
        d['milestones'].append(['2026-12-17','porter','Walkout'])
        from publish import verify
        with self.assertRaises(ValueError):verify(d)
    def test_refused_live_check_keeps_dated_official_references_and_review_warning(self):
        watch=json.loads((ROOT/'web/data/watch.json').read_text())
        status={'porter':{'state':'unavailable','httpStatus':403,'checkedAt':'2026-12-28T11:52:22Z'}}
        for day in (17,28):
            html=spotlight(watch,status,datetime(2026,12,day,12,tzinfo=timezone.utc))
            self.assertIn('union site declined',html)
            self.assertIn('Check for changes',html)
            self.assertIn('www.flyporter.com/en-ca/about-porter/media-centre/news-details',html)
            self.assertIn('www.alpa.org/press-room/2026/12/porter-pilots',html)
            self.assertIn('https://poe.alpa.org/',html)
            self.assertNotIn('Union announcement checked',html)
            self.assertNotIn('Walkout averted',html)
        status['porter']['httpStatus']=503
        self.assertNotIn('declined',spotlight(watch,status,datetime(2026,12,28,tzinfo=timezone.utc)))

    def test_public_search_and_new_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ['README.md','tool.json']:shutil.copy(ROOT/name,root)
            shutil.copytree(ROOT/'web',root/'web')
            f=root/'web/data/watch.json';d=json.loads(f.read_text())
            d['records'].append(dict(d['records'][-1],id='test-union',name='A <new> & growing union'))
            f.write_text(json.dumps(d))
            build(root)
            out=root/'dist'
            urls=[v.text for v in ET.parse(out/'sitemap.xml').iter() if v.tag.endswith('}loc')]
            self.assertEqual(len(urls),len(PAGES)+1)
            names=set()
            for url in urls:
                p=(out/url.removeprefix(BASE)/'index.html').read_text()
                self.assertEqual(p.count('rel="canonical"'),1)
                self.assertIn('rel="canonical" href="'+url+'"',p)
                self.assertIn('property="og:image"',p)
                self.assertEqual(p.count('data-coolcode-commitments'),1)
                self.assertEqual(p.count('tool-metrics.js'),1)
                names.add(re.search('<title>(.+?)</title>',p)[1])
                graph=[json.loads(s) for s in re.findall('<script type="application/ld\\+json">(.+?)</script>',p)]
                self.assertTrue(any(x.get('@type')=='BreadcrumbList' for x in graph))
                self.assertTrue(any('@graph' in x for x in graph))
            self.assertEqual(len(names),len(urls))
            self.assertIn('A &lt;new&gt; &amp; growing union',(out/'index.html').read_text())
            self.assertGreater(len(ET.parse(out/'updates.xml').findall('channel/item')),0)

    def test_new_porter_reporting_takes_priority(self):
        watch=json.loads((ROOT/'web/data/watch.json').read_text())
        now=datetime(2026,12,15,10,tzinfo=timezone.utc)
        next(x for x in watch['records'] if x['id']=='porter')['reviewedAt']='2026-12-15T07:00:00Z'
        sample={'topic':'porter','title':'New report & response','source':'Test feed',
                'publishedAt':'2026-12-15T09:00:00Z','url':'https://example.org/new'}
        html=spotlight(watch,{'headlines':[sample]},now)
        self.assertIn('New since our review',html)
        self.assertIn('New report &amp; response',html)
        self.assertNotIn('could strike as early',html)
        sample['publishedAt']='2026-12-14T09:00:00Z'
        self.assertNotIn('New since our review',spotlight(watch,{'headlines':[sample]},now))

    def test_postmasters_result_survives_later_source_warnings(self):
        data=json.loads((ROOT/'web/data/watch.json').read_text())
        by={row['id']:row for row in data['records']}
        self.assertFalse(any(k=='canada-post' for _,k,_ in data['milestones']))
        for state in ('ratified','changed','unavailable'):
            html=detail('canada-post', by, data, {'postmasters':{'state':state}},
                        datetime(2026,12,18,tzinfo=timezone.utc))
            self.assertIn('92% of votes received', html)
            self.assertIn('Agreement ratified', html)
            self.assertNotIn('Check CPAA for any new result', html)
            self.assertEqual('could not confirm' in html, state!='ratified')

    def test_local_deadlines(self):
        case={'recheckAfter':'2026-12-16','summary':'Vote','stage':'Announced'}
        self.assertEqual(dated_case(case,datetime(2026,12,17,3,tzinfo=timezone.utc)),case)
        self.assertEqual(dated_case(case,datetime(2026,12,17,5,tzinfo=timezone.utc))['stage'],'Earlier update')
        t={'state':'unavailable','asOf':'2026-12-15T06:00:00Z','notices':[
           {'case':'1509382','organization':'Montréal','url':'https://example.org/',
            'start':'2026-12-16','end':'2027-01-08','startAt':'2026-12-16T05:01:00Z','endAt':'2027-01-08T05:00:00Z'}]}
        html=tribunal({'quebec':t})
        self.assertIn('Latest check failed',html)
        self.assertIn('12:01 AM',html)
        self.assertIn('Jan 8, 2027 at 12:00 AM',html)
