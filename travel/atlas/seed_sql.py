"""Generate reviewable, transactional SQL for a validated atlas.
Run against a staging database only after schema.preview.sql has been reviewed.
"""
import argparse,json,pathlib

def literal(value):
    if value is None: return 'NULL'
    if isinstance(value,(float,int)): return str(value)
    return "'"+str(value).replace("'","''")+"'"

def insert(table, columns, rows, key):
    assignments=', '.join(f'{c}=excluded.{c}' for c in columns if c!=key)
    for i in range(0,len(rows),200):
        values=',\n'.join('('+','.join(map(literal,r))+')' for r in rows[i:i+200])
        yield f'insert into public.{table} ({",".join(columns)}) values\n{values}\non conflict ({key}) do update set {assignments};'

def generate(data):
    if not data['release_ready'] or any(data['review'].values()):
        raise ValueError('Unresolved atlas review entries; refusing import')
    yield 'begin;'
    yield 'set local standard_conforming_strings=on;'
    yield from insert('travel_geo_countries',['code','iso3','name'],
        [(r['country'],r['iso3'],r['name']) for r in data['countries']], 'code')
    yield from insert('travel_geo_regions',['id','country_code','geonameid','admin1','name'],
        [(r['id'],r['country'],int(r['geonameid']),r['admin1'],r['name']) for r in data['subdivisions']], 'id')
    yield from insert('travel_geo_cities',['id','country_code','region_id','geonameid','name','latitude','longitude'],
        [(r['id'],r['country'],r['region'],int(r['geonameid']),r['name'],r['latitude'],r['longitude']) for r in data['cities']], 'id')
    yield 'commit;'

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('atlas',type=pathlib.Path)
    p.add_argument('output',type=pathlib.Path)
    a=p.parse_args()
    a.output.write_text('\n'.join(generate(json.loads(a.atlas.read_text(encoding='utf-8'))))+'\n',encoding='utf-8')
