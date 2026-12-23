"""A rough continent for a point, for the home page's continent filter.

Simple boxes, good enough to group places on a map; not a geography reference. Places
whose continent is stored (showcase rivers) use that instead.
"""

CONTINENTS = ("Africa", "Asia", "Europe", "North America", "South America", "Oceania", "Antarctica")


def continent_for(lat: float, lon: float) -> str:
    """Pure function. Longitude is wrapped to -180..180."""
    lon = (lon + 180) % 360 - 180
    if lat < -60:
        return "Antarctica"
    if lon < -25:  # the Americas (and Greenland, counted with North America)
        if lat < 12 and not (lat > 7 and lon < -77):
            return "South America"
        return "North America"
    if lon > 110 and lat < -10 or lon > 165 or (lon > 130 and lat < 0):
        return "Oceania"
    if lon < 60 and lat < 37 and not (lon > 35 and lat > 12):
        # Africa: south of the Mediterranean and west of the Red Sea / Arabia.
        if lon < 52 and not (lat > 30 and lon > 33):
            return "Africa"
    if lon < 60 and lat >= 36:
        # Europe up to the Urals; Turkey's Anatolia and the Caucasus count as Asia.
        if lon < 26 or (lat > 46 and lon < 60) or (lat > 41.5 and lon < 29):
            return "Europe"
    return "Asia"
