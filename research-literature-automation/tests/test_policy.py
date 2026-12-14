import unittest
from datetime import date
from src.run import select,remaining,windows

class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.c=dict(timezone='UTC',daily_limit=3,primary_window='month',primary_days=1,fallback_days=365,search_limit=10,publication_types=['journal-article'],topics=[dict(name='Test',collection_key='TEST',queries={'crossref':'test'})])
        self.today=date(2026,5,15)
    def row(self,day,doi='10.1234/test'):
        return dict(title='Synthetic article',doi=doi,journal='Synthetic journal',authors=[dict(last_name='Example')],first_publication_date=day,publication_types=['journal-article'])
    def test_primary_no_fill(self):
        calls=[]
        def search(*args):
            calls.append(args);return [self.row('2026-05-01')],False
        self.assertEqual(len(select(self.c,[],self.today,3,search,lambda j:(True,''))),1)
        self.assertEqual(len(calls),1)
    def test_fallback(self):
        def search(p,q,s,e,l): return ([self.row('2026-04-01')],False) if e.month==4 else ([],False)
        self.assertEqual(len(select(self.c,[],self.today,3,search,lambda j:(True,''))),1)
    def test_truncated_no_fallback(self):
        with self.assertRaises(RuntimeError): select(self.c,[],self.today,3,lambda *a:([],True),lambda j:(True,''))
    def test_daily_cap(self):
        items=[{'data':{'dateAdded':'2026-05-15T01:00:00Z','tags':[{'tag':'Literature-Automation'}]}}]*3
        self.assertEqual(remaining(items,self.c,self.today),0)
    def test_duplicate(self):
        r=self.row('2026-05-01')
        self.assertEqual(len(select(self.c,[],self.today,3,lambda *a:([r,r],False),lambda j:(True,''))),1)
    def test_rank_rejection(self):
        self.assertEqual(select(self.c,[],self.today,3,lambda *a:([self.row('2026-05-01')],False),lambda j:(False,'')),[])
