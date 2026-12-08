"""Metres and feet-and-inches. The spec is always in metres; this only changes what people see and type."""
import re

FT = 0.3048
SQFT = FT * FT


def ft_in(m, inch_step=1):
    """1.0 -> 3' 3\". Rounded to the nearest inch (or inch_step)."""
    neg = m < 0
    total = round(abs(m) / 0.0254 / inch_step) * inch_step
    f, i = divmod(int(total), 12)
    s = "%d' %d\"" % (f, i)
    return "-" + s if neg else s


def length(m, units="m", nd=2):
    if units == "ft":
        return ft_in(m)
    return ("%." + str(nd) + "f m") % m


def area(m2, units="m"):
    if units == "ft":
        return "%.0f sq ft" % (m2 / SQFT)
    return "%.1f sq m" % m2


_FTIN = re.compile(r"""^\s*(-?\d+(?:\.\d+)?)\s*(?:'|ft|feet)?\s*(?:(\d+(?:\.\d+)?)\s*(?:"|in|inch|inches)?)?\s*$""", re.I)


def parse_length(text, units="m"):
    """Read a length typed by a person. In feet mode accepts 30' 6", 30'6, 30 6, 30.5 (feet), 6" or 6in.
    Returns metres, or raises ValueError."""
    t = str(text).strip()
    if not t:
        raise ValueError("empty")
    if units != "ft":
        return float(t.replace("m", "").strip())
    m = re.match(r"""^\s*(\d+(?:\.\d+)?)\s*(?:"|in|inch|inches)\s*$""", t, re.I)
    if m:
        return float(m.group(1)) * 0.0254
    m = _FTIN.match(t)
    if not m:
        raise ValueError("Write feet and inches like 30' 6\"")
    feet = float(m.group(1))
    inch = float(m.group(2) or 0)
    if inch >= 12:
        raise ValueError("Inches must be under 12")
    sign = -1 if feet < 0 else 1
    return round(sign * (abs(feet) * FT + inch * 0.0254), 4)
