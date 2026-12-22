"""Request every path of a walk from outside; anything but 403 is a FAIL."""
import datetime
import http.client
import pathlib
import sys

here = pathlib.Path(__file__).parent
number = sys.argv[1]
paths = (here / "lists" / f"{number}.txt").read_text().split()
print(f"walk {number} | {datetime.datetime.now():%a %d %b %Y %H:%M} | {len(paths)} paths")
for path in paths:
    c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=5)
    c.request("GET", path, headers={"Host": "booking.fjordline-ferries.no"})
    r = c.getresponse()
    body = r.read().decode("utf-8", "replace")
    if r.status == 403:
        print(f"403   {path}")
    else:
        print(f"FAIL  {path} answered {r.status}, {len(body)} bytes: {body[:60]!r}")
