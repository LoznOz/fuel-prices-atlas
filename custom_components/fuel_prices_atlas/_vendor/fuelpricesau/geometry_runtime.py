
from __future__ import annotations
from dataclasses import dataclass
import json, math
from pathlib import Path
from .provider_relevance import SearchCircle

_EARTH_KM=6371.0088
_CODE_BY_ABBR={'NSW':'1','VIC':'2','QLD':'3','SA':'4','WA':'5','TAS':'6','NT':'7','ACT':'8'}

@dataclass(frozen=True, slots=True)
class _Feature:
    code: str
    name: str
    polygons: tuple
    bbox: tuple[float,float,float,float]

def _rings(geometry):
    t=geometry['type']; c=geometry['coordinates']
    if t=='Polygon': return (tuple(tuple(map(tuple, poly)) for poly in c),)
    if t=='MultiPolygon': return tuple(tuple(tuple(map(tuple, ring)) for ring in poly) for poly in c)
    raise ValueError(f'Unsupported geometry type: {t}')

def _bbox(polygons):
    xs=[]; ys=[]
    for poly in polygons:
        for ring in poly:
            for x,y in ring: xs.append(x); ys.append(y)
    return min(xs),min(ys),max(xs),max(ys)

def _point_in_ring(lon,lat,ring):
    inside=False
    j=len(ring)-1
    for i in range(len(ring)):
        xi,yi=ring[i]; xj,yj=ring[j]
        if ((yi>lat)!=(yj>lat)) and lon < (xj-xi)*(lat-yi)/(yj-yi)+xi:
            inside=not inside
        j=i
    return inside

def _point_in_polygon(lon,lat,poly):
    if not poly or not _point_in_ring(lon,lat,poly[0]): return False
    return not any(_point_in_ring(lon,lat,hole) for hole in poly[1:])

def _angular_distance(lon1,lat1,lon2,lat2):
    p1=math.radians(lat1); p2=math.radians(lat2)
    dp=p2-p1; dl=math.radians(lon2-lon1)
    h=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*math.asin(min(1.0,math.sqrt(h)))

def _bearing(lon1,lat1,lon2,lat2):
    p1=math.radians(lat1); p2=math.radians(lat2); dl=math.radians(lon2-lon1)
    return math.atan2(math.sin(dl)*math.cos(p2),
                      math.cos(p1)*math.sin(p2)-math.sin(p1)*math.cos(p2)*math.cos(dl))

def _segment_distance_km(lon,lat,a,b):
    # Spherical cross-track distance to the minor great-circle segment. This
    # remains a jurisdiction-intersection helper, not FPA's station-distance engine.
    d12=_angular_distance(a[0],a[1],b[0],b[1])
    if d12==0: return _angular_distance(lon,lat,a[0],a[1])*_EARTH_KM
    d13=_angular_distance(a[0],a[1],lon,lat)
    th13=_bearing(a[0],a[1],lon,lat); th12=_bearing(a[0],a[1],b[0],b[1])
    dxt=math.asin(max(-1.0,min(1.0,math.sin(d13)*math.sin(th13-th12))))
    # atan2 form remains stable around a 90-degree cross-track angle.
    dat=math.atan2(math.sin(d13)*math.cos(th13-th12), math.cos(d13))
    if 0.0 <= dat <= d12:
        return abs(dxt)*_EARTH_KM
    return min(_angular_distance(lon,lat,a[0],a[1]),
               _angular_distance(lon,lat,b[0],b[1]))*_EARTH_KM

def _bbox_may_intersect(bbox,search):
    minx,miny,maxx,maxy=bbox
    lat_pad=search.radius_km/110.574
    c=max(0.05,abs(math.cos(math.radians(search.latitude))))
    lon_pad=search.radius_km/(111.320*c)
    return not (search.longitude+lon_pad<minx or search.longitude-lon_pad>maxx or
                search.latitude+lat_pad<miny or search.latitude-lat_pad>maxy)

class ABSJurisdictionGeometry:
    """Small dependency-free runtime reader for the packaged ABS-derived asset."""
    def __init__(self, asset_path: str|Path|None=None):
        path=Path(asset_path) if asset_path else Path(__file__).with_name('data')/'au_states_abs_asgs2026_100m.geojson'
        raw=json.loads(path.read_text(encoding='utf-8'))
        self.metadata=dict(raw.get('fpa_metadata',{}))
        self._features={}
        for f in raw['features']:
            polys=_rings(f['geometry']); p=f['properties']
            self._features[p['code']]=_Feature(p['code'],p['name'],polys,_bbox(polys))

    def intersects_circle(self,jurisdiction: str,search: SearchCircle)->bool:
        code=_CODE_BY_ABBR.get(jurisdiction.upper(),jurisdiction)
        f=self._features.get(code)
        if f is None: raise KeyError(f'Unknown jurisdiction: {jurisdiction}')
        if search.radius_km < 0: raise ValueError('radius_km must be non-negative')
        if not _bbox_may_intersect(f.bbox,search): return False
        lon,lat=search.longitude,search.latitude
        for poly in f.polygons:
            if _point_in_polygon(lon,lat,poly): return True
        if search.radius_km==0: return False
        r=search.radius_km
        for poly in f.polygons:
            for ring in poly:
                prev=ring[-1]
                for cur in ring:
                    if _segment_distance_km(lon,lat,prev,cur)<=r: return True
                    prev=cur
        return False
