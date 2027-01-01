"""Read the clearance-reserved stock remainder measured by the engine."""
import math
from .model import area, ring


def reusable_offcut(data):
    report=data.get('reusableOffcut') or data.get('grainMatchingEnvelopeReport')
    if not isinstance(report,dict) or report.get('evaluated') is not True or report.get('enabled') is False:
        return None
    try:
        measured=float(report['area'])
        width=float(report['minWidthMm'])
        if not math.isfinite(measured) or not math.isfinite(width) or measured<0 or width<=0:
            return None
        if not measured:
            return dict(area=0.,percentage=0.,sheetIndex=None,points=[],holes=[],minWidthMm=width)
        points=ring(report['points'])
        holes=[ring(h) for h in report.get('holes',[])]
        if abs(area(points)-sum(map(area,holes))-measured)>max(.01,measured*1e-6):
            return None
        for i,sheet in enumerate(data['sheets']):
            if str(sheet['id'])==str(report['sheetId']) and sheet.get('parts'):
                net=area(sheet['points'])-sum(map(area,sheet.get('holes',[])))
                if net>0 and measured<=net+.0001:
                    return dict(area=measured,percentage=100*measured/net,sheetIndex=i,
                                points=points,holes=holes,minWidthMm=width)
    except (ValueError,TypeError,KeyError,OverflowError):
        return None
    return None
