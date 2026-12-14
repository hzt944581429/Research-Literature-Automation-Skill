"""Bounded searches; no LLM or paid service is required by the runtime."""
from datetime import date
from src.discovery.europe_pmc import EuropePMCClient
from src.http_client import HTTPClient


def record(title, doi, journal, published, authors, kind, **extra):
    return dict(title=title or '', doi=doi or '', journal=journal or '',
                first_publication_date=published or '', year=(published or '')[:4],
                authors=authors, publication_types=[kind], **extra)


def search(provider, query, start, end, limit):
    http = HTTPClient()
    if provider == 'europe_pmc':
        result = EuropePMCClient(http).search(
            f'({query}) AND FIRST_PDATE:[{start} TO {end}] SORT_DATE:y', limit)
        return result['records'], result['truncated']
    if provider == 'crossref':
        data, _ = http.get_json('https://api.crossref.org/works', params={
            'query.bibliographic': query, 'filter': f'from-pub-date:{start},until-pub-date:{end}',
            'sort': 'published', 'order': 'desc', 'rows': limit})
        msg = data['message']; rows = msg['items']; out = []
        for x in rows:
            parts = (x.get('published') or {}).get('date-parts', [[]])[0]
            published = date(*parts).isoformat() if len(parts) == 3 else ''
            out.append(record((x.get('title') or [''])[0], x.get('DOI'),
                (x.get('container-title') or [''])[0], published,
                [dict(first_name=a.get('given',''), last_name=a.get('family',''), full_name=a.get('name','')) for a in x.get('author',[])],
                x.get('type',''), abstract=x.get('abstract','')))
        return out, msg['total-results'] > len(rows)
    if provider == 'openalex':
        import os
        params = {'search': query, 'filter': f'from_publication_date:{start},to_publication_date:{end}',
                  'sort':'publication_date:desc','per-page':min(limit,100)}
        if os.getenv('OPENALEX_API_KEY'): params['api_key']=os.environ['OPENALEX_API_KEY']
        data,_=http.get_json('https://api.openalex.org/works',params=params)
        out=[]
        for x in data['results']:
            source=(x.get('primary_location') or {}).get('source') or {}
            kind=x.get('type','')
            if kind=='article' and source.get('type')=='journal': kind='journal-article'
            out.append(record(x.get('display_name'),x.get('doi'),source.get('display_name'),x.get('publication_date'),
                [dict(full_name=(a.get('author') or {}).get('display_name','')) for a in x.get('authorships',[])],kind))
        return out, data['meta']['count']>len(out)
    raise ValueError('Unsupported provider')
