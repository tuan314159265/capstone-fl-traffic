"""Group active traffic points into reproducible 0.1-degree request cells (not model grids)."""
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def main():
    cells={};assignments=[]
    for group in json.loads((ROOT/'infra/aws/collection_groups.json').read_text())['groups']:
        for p in json.loads((ROOT/group['points']).read_text()):
            lat=math.floor(p['latitude']*10+1e-9);lon=math.floor(p['longitude']*10+1e-9)
            cell_id=f'om_{lat}_{lon}'
            cells[cell_id]={'cell_id':cell_id,'latitude':(lat+.5)/10,'longitude':(lon+.5)/10,'cell_size_degrees':.1}
            assignments.append({'query_point_id':p['intersection_id']+':'+p['approach_label'],'cell_id':cell_id})
    payload={'cells':sorted(cells.values(),key=lambda c:c['cell_id']),
             'assignments':sorted(assignments,key=lambda a:a['query_point_id'])}
    version=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    result={'version':version,'created_at':datetime.now(timezone.utc).isoformat(),**payload,
        'note':'Request aggregation cells, not exact Open-Meteo model grid. Returned grid coordinates are preserved separately.'}
    (ROOT/'data/weather_grid.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'cells':len(cells),'points':len(assignments),'requests_per_day':len(cells)*96,'version':version}))


if __name__=='__main__':main()
