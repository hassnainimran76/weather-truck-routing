"""
Weather risk rules from the assessment brief.

Levels (ordered): Low < Moderate < High < Severe < No Travel.

  Condition   Low          Moderate     High         Severe       No Travel
  Wind        <25 mph      25-34        35-44        45-54        >=55 mph
  Rain        <0.10 in/hr  0.10-0.25    0.25-0.50    0.50-1.00    >1.00
  Snow        <0.5 in/hr   0.5-1.0      1.0-2.0      2.0-3.0      >3.0

Load rules (applied on top of the wind level):
  >=55 mph                 -> No Travel for any load (already the table value)
  45-54 mph + >30,000 lb   -> No Travel
  35-44 mph + >40,000 lb   -> Severe

Boundaries shared by two bands (e.g. rain 0.25) go to the higher band, except where
the table uses a strict ">" for No Travel (rain >1.00, snow >3.0).
"""

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LEVEL_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"]


def wind_level(mph):
    if mph >= 55:
        return NO_TRAVEL
    if mph >= 45:
        return SEVERE
    if mph >= 35:
        return HIGH
    if mph >= 25:
        return MODERATE
    return LOW


def rain_level(in_hr):
    if in_hr > 1.00:
        return NO_TRAVEL
    if in_hr >= 0.50:
        return SEVERE
    if in_hr >= 0.25:
        return HIGH
    if in_hr >= 0.10:
        return MODERATE
    return LOW


def snow_level(in_hr):
    if in_hr > 3.0:
        return NO_TRAVEL
    if in_hr >= 2.0:
        return SEVERE
    if in_hr >= 1.0:
        return HIGH
    if in_hr >= 0.5:
        return MODERATE
    return LOW


def load_adjusted_wind_level(mph, load_lb):
    level = wind_level(mph)
    if 45 <= mph < 55 and load_lb > 30_000:
        return NO_TRAVEL
    if 35 <= mph < 45 and load_lb > 40_000:
        return SEVERE
    return level


def classify(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Return (level, driver) where driver names the condition that set the level."""
    parts = {
        "wind": load_adjusted_wind_level(wind_mph or 0.0, load_lb),
        "rain": rain_level(rain_in_hr or 0.0),
        "snow": snow_level(snow_in_hr or 0.0),
    }
    driver = max(parts, key=lambda k: parts[k])
    level = parts[driver]
    return level, (driver if level > LOW else None)
