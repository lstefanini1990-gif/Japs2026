import json, pathlib, tempfile, unittest, zipfile
from unittest.mock import patch
from build_atlas import build
from seed_sql import generate
from boundaries import fetch

class AtlasTests(unittest.TestCase):
    def fixture(self, path, ambiguous=False):
        (path/'countryInfo.txt').write_text('JP\tJPN\t392\tJA\tJapan\n',encoding='utf-8')
        (path/'admin1CodesASCII.txt').write_text('JP.26\tKyoto\tKyoto\t123\n',encoding='utf-8')
        record=['456','Kyoto','Kyoto','','35.01','135.76','P','PPLA','JP','','26','','','','100000','0','','Asia/Tokyo','2026-01-01']
        records=['\t'.join(record)]
        if ambiguous:
            record[0]='457'
            records.append('\t'.join(record))
        with zipfile.ZipFile(path/'cities15000.zip','w') as z:
            z.writestr('cities15000.txt','\n'.join(records))
        return dict(subdivisions=[dict(id='region:JP-26',country='JP',name='Kyoto')],
                    cities=[dict(id='city:JP:kyoto',country='JP',name='Kyoto')])

    def test_import_and_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)
            data=build(path,self.fixture(path),'cities15000.zip')
            self.assertTrue(data['release_ready'])
            self.assertEqual(data['cities'][0]['region'],'region:JP-26')
            self.assertEqual(data['cities'][0]['latitude'],35.01)
            self.assertIn('travel_geo_cities','\n'.join(generate(data)))
            self.assertEqual(len(data['source_hashes']),3)

    def test_ambiguity_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=pathlib.Path(tmp)
            data=build(path,self.fixture(path,True),'cities15000.zip')
            self.assertFalse(data['release_ready'])
            self.assertEqual(len(data['review']['cities']),1)
            with self.assertRaises(ValueError): list(generate(data))

    def test_boundary_validation(self):
        meta=dict(boundaryISO='JPN',boundaryType='ADM1',boundaryID='test',
                  simplifiedGeometryGeoJSON='https://example.org/fixture.geojson',
                  boundarySource='fixture',boundaryLicense='test')
        geo=dict(type='FeatureCollection',features=[dict(type='Feature',geometry=dict(
            type='Polygon',coordinates=[[[0,0],[1,0],[1,1],[0,0]]]))])
        with tempfile.TemporaryDirectory() as tmp:
            with patch('boundaries.get',side_effect=[json.dumps(meta).encode(),json.dumps(geo).encode()]):
                result=fetch(dict(country='JP',iso3='JPN'),pathlib.Path(tmp))
                self.assertEqual(result['feature_count'],1)
                self.assertEqual(len(result['geometry_sha256']),64)
            with patch('boundaries.get',return_value=b'{}'):
                with self.assertRaises(ValueError): fetch(dict(country='JP',iso3='JPN'),pathlib.Path(tmp))

if __name__=='__main__': unittest.main()
