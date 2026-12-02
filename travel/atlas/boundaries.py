"""Download ADM1 boundary files for the generated atlas. Keep source metadata,
licenses and SHA-256 checksums. No positional or name-based join to regions.
Run: python boundaries.py generated.json boundaries --country JPN --country ITA
Omit --country to attempt all supported countries. Missing data is reported.
"""
import argparse, hashlib, json, pathlib, urllib.request

def get(url):
    if not url.startswith('https://'):
        raise ValueError('HTTPS required')
    with urllib.request.urlopen(url,timeout=60) as f:
        return f.read()

def fetch(country, destination):
    iso3 = country['iso3']
    url = f'https://www.geoboundaries.org/api/current/gbOpen/{iso3}/ADM1/'
    metadata = json.loads(get(url))
    if metadata.get('boundaryISO') != iso3 or metadata.get('boundaryType') != 'ADM1':
        raise ValueError('Unexpected boundary identity')
    data = get(metadata['simplifiedGeometryGeoJSON'])
    shape = json.loads(data)
    if shape.get('type') != 'FeatureCollection' or not shape.get('features'):
        raise ValueError('Invalid or empty boundary collection')
    if any((f.get('geometry') or {}).get('type') not in ('Polygon','MultiPolygon') for f in shape['features']):
        raise ValueError('Unexpected geometry type')
    path = destination/(iso3+'.geojson')
    path.write_bytes(data)
    return dict(country_code=country['country'], iso3=iso3,
        boundary_id=metadata['boundaryID'], source_url=metadata['simplifiedGeometryGeoJSON'],
        source_name=metadata.get('boundarySource','geoBoundaries'), license=metadata['boundaryLicense'],
        license_url=metadata.get('licenseSource'), geometry_sha256=hashlib.sha256(data).hexdigest(),
        feature_count=len(shape['features']), file=path.name)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('atlas',type=pathlib.Path)
    p.add_argument('destination',type=pathlib.Path)
    p.add_argument('--country',action='append')
    a=p.parse_args()
    a.destination.mkdir(parents=True,exist_ok=True)
    successes, failures=[],[]
    for country in json.loads(a.atlas.read_text())['countries']:
        if a.country and country['iso3'] not in a.country: continue
        try: successes.append(fetch(country,a.destination))
        except Exception as e: failures.append(dict(iso3=country['iso3'],error=str(e)))
    (a.destination/'manifest.json').write_text(json.dumps(dict(sources=successes,review=failures),indent=2))
    print('Downloaded:',len(successes),'Needs review:',len(failures))
    if failures: raise SystemExit(2)
