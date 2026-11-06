"""Export a source-geometry review figure without external map tiles or keys."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


def lines(geometry):
    return [geometry['coordinates']] if geometry['type']=='LineString' else geometry['coordinates']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    args=parser.parse_args();folder=args.input
    data=json.loads((folder/'integration.json').read_text())
    sources=json.loads((folder/'sources.json').read_text())
    points={p['query_point_id']:p for p in sources['tomtom_points']}
    here={p['key']:p for p in sources['here_segments']}
    colors={'matched_oneway':'#287568','ambiguous':'#ca963a','tomtom_geometry_mismatch':'#bd5752'}
    fig,axes=plt.subplots(1,2,figsize=(13,6.2),layout='constrained')
    for ax in axes:
        for road in data['osm']['physical_edges']:
            for line in lines(road['geometry']):ax.plot(*zip(*line),color='#c5cdca',linewidth=.7,zorder=1)
        ax.set_aspect(1.02);ax.ticklabel_format(useOffset=False)
        ax.set_xlabel('Kinh độ');ax.set_ylabel('Vĩ độ');ax.grid(alpha=.15)
    west,south,east,north=data['osm']['bbox_wsen']
    axes[0].set(xlim=(west,east),ylim=(south,north),title='15 điểm Bến Thành trong vùng HERE')
    for row in data['mappings']:
        if row['status'].startswith('outside'):continue
        point=points[row['query_point_id']];x,y=point['longitude'],point['latitude']
        axes[0].scatter(x,y,s=45,color=colors.get(row['status'],'#7b8581'),edgecolors='white',zorder=5)
        axes[0].annotate(row['query_point_id'].split(':')[0].upper(),(x,y),xytext=(4,4),textcoords='offset points',fontsize=7)
    review=next(r for r in data['mappings'] if r['status']=='tomtom_geometry_mismatch')
    point=points[review['query_point_id']];x,y=point['longitude'],point['latitude']
    for geometry,color,label in [(point['geometry'],'#845898','TomTom'),
                                  (here[review['here_segment_key']]['geometry'],'#3c95ac','HERE')]:
        for line in lines(geometry):axes[1].plot(*zip(*line),color=color,linewidth=2,alpha=.85,label=label)
    axes[1].scatter(x,y,s=85,color='#bd5752',edgecolors='white',zorder=6)
    axes[1].annotate('BT07: vị trí truy vấn',(x,y),xytext=(5,7),textcoords='offset points',fontsize=9)
    axes[1].set(xlim=(x-.0023,x+.0023),ylim=(y-.0017,y+.0017),title='BT07: hình học TomTom lệch đường tại điểm')
    legend=[Line2D([0],[0],marker='o',linestyle='',color=color,label=label) for color,label in
            [('#287568','Đạt ngưỡng ghép v1'),('#ca963a','Mơ hồ'),('#bd5752','Lệch hình học'),('#7b8581','Chưa ghép được')]]
    axes[0].legend(handles=legend,loc='lower left',fontsize=8)
    axes[1].legend(handles=[Line2D([0],[0],color=c,label=n) for c,n in
                           [('#c5cdca','OSM'),('#845898','TomTom'),('#3c95ac','HERE')]],loc='lower left',fontsize=8)
    fig.suptitle('Kiểm tra ghép nguồn giao thông: giữ riêng các trường hợp mơ hồ',fontsize=13)
    fig.supxlabel('Bản đồ © OpenStreetMap contributors · ODbL · openstreetmap.org/copyright\n'
                  +'Snapshot OSM '+data['osm']['fetched_at'][:10],fontsize=8)
    for suffix in ('png','svg'):fig.savefig(folder/('spatial_review.'+suffix),dpi=180)
    plt.close(fig)
    print('Saved: '+str(folder/'spatial_review.png'))


if __name__=='__main__':main()
