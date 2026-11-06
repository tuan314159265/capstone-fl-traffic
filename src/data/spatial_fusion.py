"""Conservative spatial candidates; geometry alignment is not verified traffic direction."""

import math

from shapely.geometry import LineString


def parts(geometry):
    if geometry.geom_type=='LineString':return [geometry] if geometry.length>1 else []
    if geometry.geom_type=='MultiLineString':
        from shapely.ops import linemerge
        merged=linemerge(geometry)
        if merged.geom_type=='LineString':return parts(merged)
        return [p for g in merged.geoms for p in parts(g)]
    if hasattr(geometry,'geoms'):return [p for g in geometry.geoms for p in parts(g)]
    return []


def patch(line,point,half_length=30):
    from shapely.ops import substring
    center=line.project(point)
    return substring(line,max(0,center-half_length),min(line.length,center+half_length))


def tangent(line,point):
    center=line.project(point)
    a=line.interpolate(max(0,center-5));b=line.interpolate(min(line.length,center+5))
    return math.atan2(b.y-a.y,b.x-a.x)


def alignment(reference,source):
    if reference.geom_type!='LineString' or min(reference.length,source.length)<1:return None
    center=reference.interpolate(.5,normalized=True)
    angle=abs((tangent(reference,center)-tangent(source,center)+math.pi/2)%math.pi-math.pi/2)
    distances=[source.distance(reference.interpolate(i/4,normalized=True)) for i in range(5)]
    # Flat caps prevent a tiny segment from appearing to cover a long road
    # merely because its rounded endpoint buffers extend along that road.
    coverage=min(1,reference.intersection(source.buffer(20,cap_style=2)).length/reference.length)
    mean=sum(distances)/len(distances)
    score=.6*coverage+.25*math.exp(-mean/15)+.15*max(0,1-math.degrees(angle)/45)
    accepted=coverage>=.8 and mean<=20 and max(distances)<=30 and math.degrees(angle)<=25
    return {'coverage':coverage,'mean_distance_m':mean,'max_distance_m':max(distances),
            'axis_angle_degrees':math.degrees(angle),'score':score,'accepted':accepted}


def oneway_resolved(edge):
    return edge['tags'].get('oneway') is True and len(edge['directed_edges'])==1
