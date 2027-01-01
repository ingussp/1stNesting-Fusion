"""Normalize exact straight Bézier segments omitted by Fusion's SVG reader."""
from contextlib import contextmanager
from pathlib import Path
import re
import tempfile


_NUMBER=r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][-+]?\d+)?'
# Only explicit absolute commands. Do not disturb implicit repetitions or
# the reflected control point of a following smooth quadratic (T/t).
_QUADRATIC=re.compile(r'Q\s*'+r'[\s,]+'.join(['('+_NUMBER+')']*4)+r'(?=\s*(?:[AaCcHhLlMmQqSsVvZz]|$))')
_PATH=re.compile(r"""(<(?:[\w.-]+:)?path\b[^>]*?\sd\s*=\s*)(["'])(.*?)\2""",re.S)


def normalize_svg(data):
    def straight(match):
        x,y,u,v=match.groups()
        if (float(x),float(y))==(float(u),float(v)):
            return 'L'+u+' '+v
        return match.group()
    def path(match):
        prefix,quote,commands=match.groups()
        return prefix+quote+_QUADRATIC.sub(straight,commands)+quote
    return _PATH.sub(path,data)


@contextmanager
def svg_source(filename):
    # Latin-1 is a byte-preserving view. Only ASCII path commands change.
    original=Path(filename).read_bytes().decode('latin-1')
    normalized=normalize_svg(original)
    if normalized==original:
        yield str(filename)
        return
    with tempfile.TemporaryDirectory() as folder:
        copy=Path(folder)/Path(filename).name
        copy.write_bytes(normalized.encode('latin-1'))
        yield str(copy)
