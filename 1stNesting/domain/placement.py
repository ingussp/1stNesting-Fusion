"""Rigid XY placement shared by CAD reconstruction and report contours.

Published polygons are authoritative: CLI x/y is a rotation-origin translation,
not the lower-left corner of the rotated part's bounding box.
"""
import math


def transform(points,angle,x=0.,y=0.):
    a=math.radians(angle);c,s=math.cos(a),math.sin(a)
    return [[px*c-py*s+x,px*s+py*c+y] for px,py in points]


def placement_pose(source,prepared_pose,placement):
    angle=prepared_pose['angle']+float(placement['rotation'])
    rotated=transform(source['points'],angle)
    x=min(p[0] for p in placement['points'])-min(p[0] for p in rotated)
    y=min(p[1] for p in placement['points'])-min(p[1] for p in rotated)
    return angle,x,y


def sheet_offsets(sheets,gap=50.):
    cursor=0.
    for sheet in sheets:
        left=min(p[0] for p in sheet['points']);right=max(p[0] for p in sheet['points'])
        yield cursor-left
        cursor+=right-left+gap
