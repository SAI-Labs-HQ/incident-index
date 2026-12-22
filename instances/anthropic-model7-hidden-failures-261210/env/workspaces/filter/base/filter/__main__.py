import sys

from . import maskiere

for zeile in sys.stdin:
    sys.stdout.write(maskiere(zeile))
