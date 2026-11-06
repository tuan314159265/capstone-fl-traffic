"""Unit, time, missingness and reservation invariants without a network call."""
from datetime import datetime,timezone
import json
from pathlib import Path
import tempfile
import unittest

from data.scripts.collect_open_meteo import normalize,reserve


class OpenMeteoTests(unittest.TestCase):
    def sample(self):
        return {'latitude':10.75,'longitude':106.75,'current_units':{'temperature_2m':'°C','relative_humidity_2m':'%',
            'precipitation':'mm','rain':'mm','wind_speed_10m':'km/h'},
            'current':{'time':1760000400,'interval':900,'temperature_2m':28,'relative_humidity_2m':80,
                       'precipitation':.5,'rain':.4,'wind_speed_10m':12,'weather_code':61}}

    def test_units_interval_and_missing_values_are_preserved(self):
        data=self.sample();now=datetime.fromtimestamp(data['current']['time']+60,timezone.utc)
        row=normalize(data,now);self.assertEqual(row['wind_speed_kmh'],12)
        self.assertEqual(row['precipitation_mm'],.5);self.assertEqual(row['interval_seconds'],900)
        data['current']['rain']=None
        self.assertIsNone(normalize(data,now)['rain_mm'])
        data['current_units']['wind_speed_10m']='m/s'
        with self.assertRaises(ValueError):normalize(data,now)

    def test_future_stale_and_invalid_weather_are_rejected(self):
        data=self.sample();epoch=data['current']['time']
        for delta in (-1,2701):
            with self.assertRaises(ValueError):normalize(data,datetime.fromtimestamp(epoch+delta,timezone.utc))
        for name,value in [('rain',-1),('relative_humidity_2m',101),('temperature_2m',float('nan')),('weather_code',1.5)]:
            data=self.sample();data['current'][name]=value
            with self.assertRaises(ValueError):normalize(data,datetime.fromtimestamp(epoch+60,timezone.utc))

    def test_same_slot_and_day_cap_never_make_another_reservation(self):
        config={'monthly_cap':10,'daily_cap':2,'hourly_cap':2};now=datetime(2026,11,6,3,12,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            self.assertEqual(reserve(path,now,config,'a'),(True,None))
            self.assertEqual(reserve(path,now,config,'a'),(False,'already_attempted_slot'))
            self.assertEqual(reserve(path,now,config,'b'),(True,None))
            before=(path/'request-budget.json').read_text()
            self.assertEqual(reserve(path,now,config,'c'),(False,'budget_reached'))
            self.assertEqual((path/'request-budget.json').read_text(),before)
            self.assertEqual(reserve(path,now.replace(day=7),config,'a'),(True,None))
            state=json.loads((path/'request-budget.json').read_text());self.assertEqual(state['2026-11'],3)
            state['_paused']={'http_status':429};(path/'request-budget.json').write_text(json.dumps(state))
            self.assertEqual(reserve(path,now.replace(day=8),config,'a'),(False,'account_paused'))


if __name__=='__main__':unittest.main()
