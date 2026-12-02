"""Build the Travel Companion atlas from local GeoNames source dumps.
Download countryInfo.txt, admin1CodesASCII.txt and cities15000.zip from
https://download.geonames.org/export/dump/ (CC BY 4.0).
Optional: cities500.zip for smaller curated destinations.
Run: python build_atlas.py --source dumps --output generated.json
No network or third-party dependencies. Does not overwrite seed.json.
"""
import argparse, csv, hashlib, json, pathlib, unicodedata, zipfile

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s.casefold()) if c.isalnum())

def rows(path):
    if path.suffix == '.zip':
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.endswith('.txt')]
            if len(names) != 1:
                raise ValueError(f'Unexpected ZIP contents: {path}')
            yield from csv.reader(z.read(names[0]).decode('utf-8').splitlines(), delimiter='\t')
    else:
        with path.open(encoding='utf-8') as f:
            yield from csv.reader(f, delimiter='\t')

def build(source, seed, city_file):
    paths = [source/'countryInfo.txt', source/'admin1CodesASCII.txt', source/city_file]
    countries, regions, city_index = {}, {}, {}
    for r in rows(paths[0]):
        if not r or r[0].startswith('#'): continue
        code, iso3, name = r[0], r[1], r[4]
        countries[code] = dict(id='country:'+code, country=code, name=name, iso3=iso3)
    for r in rows(paths[1]):
        if len(r) < 4: continue
        country = r[0].split('.')[0]
        if country not in countries: continue
        regions[r[0]] = dict(id='geonames:'+r[3], country=country, name=r[1],
                              parent='country:'+country, admin1=r[0], geonameid=r[3])
    for r in rows(paths[2]):
        if len(r) < 19 or r[6] != 'P' or r[8] not in countries: continue
        for name in set([r[1], r[2], *r[3].split(',')]):
            if name:
                city_index.setdefault((r[8], norm(name)), {})[r[0]] = r
    # Preserve the IDs from the existing seed, never silently merge ambiguous names.
    output_regions, region_review = [], []
    by_source_id = {}
    for item in seed['subdivisions']:
        matches = [r for r in regions.values() if r['country']==item['country']
                   and norm(r['name'])==norm(item['name'])]
        if len(matches)==1 and matches[0]['geonameid'] not in by_source_id:
            row = dict(matches[0], id=item['id'])
            by_source_id[row['geonameid']] = row['id']
            output_regions.append(row)
        else:
            region_review.append(dict(id=item['id'], candidates=[r['geonameid'] for r in matches]))
    for item in regions.values():
        if item['geonameid'] not in by_source_id:
            output_regions.append(item)
            by_source_id[item['geonameid']] = item['id']
    cities, city_review = [], []
    for item in seed['cities']:
        matches = list(city_index.get((item['country'], norm(item['name'])), {}).values())
        # No population-based guessing for ambiguous cities.
        if len(matches)!=1:
            city_review.append(dict(id=item['id'], candidates=[r[0] for r in matches]))
            continue
        r = matches[0]
        region = regions.get(r[8]+'.'+r[10])
        region_id = by_source_id[region['geonameid']] if region else None
        row = dict(item, geonameid=r[0], latitude=float(r[4]), longitude=float(r[5]),
                   region=region_id, parent=region_id or 'country:'+r[8])
        cities.append(row)
        if region_id is None:
            city_review.append(dict(id=item['id'], reason='missing admin1'))
    ids = [r['id'] for r in [*countries.values(),*output_regions,*cities]]
    assert len(set(ids)) == len(ids), 'Duplicate atlas IDs'
    assert all(r['parent'] in set(ids) for r in [*output_regions,*cities]), 'Broken parent'
    assert all(-90<=r['latitude']<=90 and -180<=r['longitude']<=180 for r in cities)
    return dict(version='5.1.0', attribution='GeoNames, CC BY 4.0, https://www.geonames.org/',
                source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                countries=list(countries.values()), subdivisions=output_regions, cities=cities,
                review=dict(subdivisions=region_review,cities=city_review),
                release_ready=not(region_review or city_review))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--source', type=pathlib.Path, required=True)
    p.add_argument('--output', type=pathlib.Path, required=True)
    p.add_argument('--city-file', default='cities15000.zip')
    p.add_argument('--seed', type=pathlib.Path, default=pathlib.Path(__file__).with_name('seed.json'))
    args=p.parse_args()
    result=build(args.source,json.loads(args.seed.read_text(encoding='utf-8')),args.city_file)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print({k:len(result[k]) for k in ('countries','subdivisions','cities')})
    print('Release ready:',result['release_ready'])
    if not result['release_ready']: raise SystemExit(2)
