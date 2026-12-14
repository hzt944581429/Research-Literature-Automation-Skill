import argparse, json, os, sys, time, tempfile
from pathlib import Path
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from src.providers import search
from src.zotero.client import ZoteroClient
from src.zotero.deduplication import DeduplicationEngine, normalize_doi, normalize_pmcid

TAG='Literature-Automation'
PROVIDERS={'europe_pmc','crossref','openalex'}

def validate(c):
    assert c['confirmed'] is True, 'User confirmation required'
    ZoneInfo(c['timezone'])
    assert type(c['daily_limit']) is int and c['daily_limit']>0
    assert type(c['search_limit']) is int and 1<=c['search_limit']<=100
    assert c['primary_window'] in ('month','days')
    assert type(c['primary_days']) is int and c['primary_days']>0
    assert type(c['fallback_days']) is int and c['fallback_days']>=0
    assert c['rank_mode'] in ('none','jcr','allowlist')
    assert c['rank_mode']!='jcr' or (c['jcr_quartiles'] and set(c['jcr_quartiles'])<={'Q1','Q2','Q3','Q4'})
    assert c['rank_mode']!='allowlist' or c['journal_allowlist']
    assert c['publication_types'] and all(isinstance(x,str) and x.strip() for x in c['publication_types'])
    assert type(c['pdf_enabled']) is bool and 0<c['pdf_max_mb']<=100
    assert c['topics']
    for t in c['topics']:
        assert t['name'].strip() and t['collection_key'].strip() and t['queries']
        assert set(t['queries'])<=PROVIDERS and all(q.strip() for q in t['queries'].values())
    return c

def windows(c,today):
    start=today.replace(day=1) if c['primary_window']=='month' else today-timedelta(days=c['primary_days']-1)
    yield start,today
    older=today-timedelta(days=max(0,c['fallback_days']-1))
    if c['fallback_days'] and older<start: yield older,start-timedelta(days=1)

def remaining(items,c,today):
    count=0
    for item in items:
        d=item['data']
        if any(t.get('tag')==TAG for t in d.get('tags',[])):
            added=datetime.fromisoformat(d['dateAdded'].replace('Z','+00:00'))
            if added.astimezone(ZoneInfo(c['timezone'])).date()==today: count+=1
    return max(0,c['daily_limit']-count)

def ranker(c):
    cache={}
    def rank(journal):
        if c['rank_mode']=='none': return True,''
        if c['rank_mode']=='allowlist': return journal.casefold() in {x.casefold() for x in c['journal_allowlist']},''
        if journal not in cache:
            import requests
            time.sleep(.6)
            try:
                r=requests.get('https://www.easyscholar.cc/open/getPublicationRank',params={'secretKey':os.environ['EASYSCHOLAR_API_KEY'],'publicationName':journal},timeout=30,allow_redirects=False)
                if r.status_code!=200: raise RuntimeError()
                data=r.json()
                if data.get('code')!=200: raise RuntimeError()
                cache[journal]=str((((data.get('data') or {}).get('officialRank') or {}).get('all') or {}).get('sci') or '').upper()
            except Exception: raise RuntimeError('Journal ranking request failed') from None
        return cache[journal] in c['jcr_quartiles'],cache[journal]
    return rank

def select(c,items,today,limit,search_fn=search,rank_fn=None):
    engine=DeduplicationEngine(items); rank_fn=rank_fn or ranker(c)
    for start,end in windows(c,today):
        candidates=[]; truncated=False
        for topic in c['topics']:
            for provider,query in topic['queries'].items():
                rows,cut=search_fn(provider,query,start,end,c['search_limit']); truncated|=cut
                for r in rows:
                    try: published=date.fromisoformat(r.get('first_publication_date') or '')
                    except ValueError: continue
                    if not start<=published<=end: continue
                    types={str(x).lower() for x in r.get('publication_types',[])}
                    if any('retract' in x or 'withdraw' in x for x in types): continue
                    if not types.intersection(c['publication_types']): continue
                    if not all(r.get(x) for x in ('title','authors')) or not normalize_doi(r.get('doi')): continue
                    if engine.find(r)['status']!='NEW_CANDIDATE': continue
                    candidates.append((published,r,topic))
        chosen=[]; seen=set(); synthetic=list(items)
        for _,r,t in sorted(candidates,key=lambda x:x[0],reverse=True):
            doi=normalize_doi(r['doi'])
            if doi in seen or DeduplicationEngine(synthetic).find(r)['status']!='NEW_CANDIDATE': continue
            ok,rank=rank_fn(r.get('journal') or '')
            if not ok: continue
            r=dict(r,doi=doi,topic=t,rank=rank); chosen.append(r); seen.add(doi)
            synthetic.append({'key':f'candidate-{len(chosen)}','data':{'title':r['title'],'DOI':doi,'itemType':'journalArticle','extra':f"PMID: {r.get('pmid') or ''}\nPMCID: {r.get('pmcid') or ''}"}})
            if len(chosen)>=limit: break
        print(f'Window {start} to {end}: selected={len(chosen)}, truncated={truncated}')
        if chosen: return chosen
        if truncated: raise RuntimeError('Search truncated with no eligible results; increase limit before fallback')
    return []

def make_item(z,r):
    types={str(x).lower() for x in r['publication_types']}
    kind='preprint' if 'preprint' in types else 'conferencePaper' if 'proceedings-article' in types else 'bookSection' if 'book-chapter' in types else 'journalArticle'
    item=z.item_template(kind)
    item.update(title=r['title'],date=r['first_publication_date'],url='https://doi.org/'+r['doi'],abstractNote=r.get('abstract') or '',collections=[r['topic']['collection_key']],tags=[{'tag':TAG},{'tag':r['topic']['name']}],creators=[])
    if 'DOI' in item: item['DOI']=r['doi']
    if 'publicationTitle' in item: item['publicationTitle']=r.get('journal') or ''
    if r['rank']: item['tags'].append({'tag':'JCR-'+r['rank']})
    for a in r['authors']:
        if a.get('last_name'): item['creators'].append(dict(creatorType='author',firstName=a.get('first_name') or '',lastName=a['last_name']))
        elif a.get('full_name'): item['creators'].append(dict(creatorType='author',name=a['full_name']))
    if not item['creators']: raise RuntimeError('No usable authors')
    item['extra']='\n'.join([f"DOI: {r['doi']}"]+[f'{k.upper()}: {r[k]}' for k in ('pmid','pmcid') if r.get(k)])
    return item

def attach(z,r,key,c):
    pmc=normalize_pmcid(r.get('pmcid'))
    if not pmc or r.get('is_open_access')!='Y': return False
    import requests
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'article.pdf'; size=0
            with requests.get(f'https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextPDF',stream=True,timeout=(15,60)) as response:
                response.raise_for_status()
                with p.open('wb') as f:
                    for chunk in response.iter_content(65536):
                        size+=len(chunk)
                        if size>c['pdf_max_mb']*1024**2: return False
                        f.write(chunk)
            with p.open('rb') as f:
                if f.read(5)!=b'%PDF-': return False
            z.attachment_simple([str(p)],parentid=key)
            return any(x['data'].get('contentType')=='application/pdf' and x['data'].get('linkMode')=='imported_file' for x in z.children(key))
    except Exception: return False

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',default='config.json');p.add_argument('--write',action='store_true');a=p.parse_args()
    c=validate(json.loads(Path(a.config).read_text(encoding='utf-8-sig')))
    reader=ZoteroClient(); access=reader.test_connection()
    if a.write and not access['write_permission']: raise RuntimeError('Zotero write permission missing')
    keys={x['key'] for x in reader.get_collections()}
    if any(t['collection_key'] not in keys for t in c['topics']): raise RuntimeError('Collection not found')
    items=reader.get_top_level_items(); today=datetime.now(ZoneInfo(c['timezone'])).date(); limit=remaining(items,c,today)
    if not limit: print('Daily limit reached'); return
    selected=select(c,items,today,limit)
    print(f'Eligible candidates: {len(selected)}')
    if not a.write: return
    from pyzotero import zotero
    z=zotero.Zotero(reader.user_id,'user',reader.api_key)
    for r in selected:
        fresh=reader.get_top_level_items()
        if not remaining(fresh,c,today): break
        if DeduplicationEngine(fresh).find(r)['status']!='NEW_CANDIDATE': continue
        result=z.create_items([make_item(z,r)])
        key=result.get('successful',{}).get('0',{}).get('key')
        if not key: raise RuntimeError('Zotero write failed')
        created=z.item(key)['data']
        if created.get('title')!=r['title']: raise RuntimeError('Zotero verification failed')
        print('Created item; PDF attachment metadata verified:',attach(z,r,key,c) if c['pdf_enabled'] else False)

if __name__=='__main__':
    try: main()
    except Exception as e:
        print('Run failed:',type(e).__name__,file=sys.stderr); sys.exit(1)
