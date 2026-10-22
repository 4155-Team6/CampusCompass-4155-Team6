"""
Service hours for Campus Compass: dining, recreation, and other facilities whose
hours are NOT door-access times. Door access lives in access_schedule_data.py.

SOURCES
- Dining: UNCC dining feed (JSON export supplied by the team, 2026-10-09). The
  feed gives one live week, Oct 4-10, 2026. DINING_HOURS is the weekly pattern
  read from that week. Some entries were flagged "special hours" that week
  (e.g. Social 704 Fri/Sat), so re-pull the feed before relying on it past the
  demo. It does not describe breaks or holidays.
- Recreation: https://urec.charlotte.edu/hours (fetched 2026-10-09).
- Prospector: 7:30am-4pm, supplied by the team (Jeremy) on 2026-10-09. The days
  were not stated; Mon-Fri is an ASSUMPTION. Food vendors inside Prospector
  stay open later (see DINING_HOURS), so this is not the vendors' hours.

- 2026-10-09 additions from screenshots the team supplied: Atkins, Popp Martin Student
  Union and Cone (Google AI overview, NOT the facilities' own pages: re-check),
  Barnhardt (cres.charlotte.edu, official), Jamil Niner Student Pantry
  (ninerpantry.charlotte.edu, official), and SoVi hall + market (Google listing; these
  REPLACE the dining-feed week for those two, which showed Saturday closed and the
  market closing 9:30pm).

CONVENTIONS (same as access_schedule_data.py)
- An end time at or before its start time means "ends the next morning" (Atkins
  closes at 02:00; the Union at 00:00 = midnight).
- Weekdays are Python numbers: Monday = 0 ... Sunday = 6. Times are 24-hour "HH:MM",
  America/New_York. A day mapped to [] is closed all day.
- A facility's weekly pattern is overridden on dates covered by a PERIODS entry.
  status "closed" = nobody in; "reservation_only" = no walk-ins; "open" = use `windows`.
"""

SOURCE_DINING = "UNCC dining feed JSON export, week of 2026-10-04"
SOURCE_UREC = "https://urec.charlotte.edu/hours"
SOURCE_RETRIEVED = "2026-10-09"

M_F = [0, 1, 2, 3, 4]

# --- Dining: weekly pattern per resource name (names match seed_demo_data.RESOURCES)
DINING_HOURS = {
    "SoVi": {
        0: [("07:00", "14:30"), ("17:00", "20:30")],
        1: [("07:00", "14:30"), ("17:00", "20:30")],
        2: [("07:00", "14:30"), ("17:00", "20:30")],
        3: [("07:00", "14:30"), ("17:00", "20:30")],
        4: [("07:00", "14:30"), ("17:00", "20:30")],
        5: [("10:30", "20:30")],
        6: [("10:30", "20:30")],
    },
    "Social 704": {
        0: [("07:30", "23:00")],
        1: [("07:30", "23:00")],
        2: [("07:30", "23:00")],
        3: [("07:30", "23:00")],
        4: [("07:30", "20:30")],
        5: [("10:00", "18:30")],
        6: [("10:00", "14:00"), ("17:00", "20:30")],
    },
    "Chick-fil-A": {
        0: [("08:30", "19:30")],
        1: [("08:30", "19:30")],
        2: [("08:30", "19:30")],
        3: [("08:30", "19:30")],
        4: [("08:30", "17:00")],
        5: [],
        6: [],
    },
    "Thoughtful Cup": {
        0: [("07:30", "18:00")],
        1: [("07:30", "18:00")],
        2: [("07:30", "18:00")],
        3: [("07:30", "18:00")],
        4: [("07:30", "15:00")],
        5: [],
        6: [],
    },
    "Starbucks (Atkins)": {
        0: [("07:30", "19:00")],
        1: [("07:30", "19:00")],
        2: [("07:30", "19:00")],
        3: [("07:30", "19:00")],
        4: [("07:30", "15:00")],
        5: [],
        6: [("12:30", "17:00")],
    },
    "Aurum Café featuring Auntie Anne's": {
        0: [("10:30", "16:30")],
        1: [("10:30", "16:30")],
        2: [("10:30", "16:30")],
        3: [("10:30", "16:30")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "The Halal Shack": {
        0: [("10:30", "16:00")],
        1: [("10:30", "16:00")],
        2: [("10:30", "16:00")],
        3: [("10:30", "16:00")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "Wild Blue": {
        0: [("10:30", "16:30")],
        1: [("10:30", "16:30")],
        2: [("10:30", "16:30")],
        3: [("10:30", "16:30")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "Social 704 Express": {
        0: [("11:00", "22:00")],
        1: [("11:00", "22:00")],
        2: [("11:00", "22:00")],
        3: [("11:00", "22:00")],
        4: [("11:00", "20:00")],
        5: [],
        6: [],
    },
    "Burger 704": {
        0: [("10:30", "14:30")],
        1: [("10:30", "14:30")],
        2: [("10:30", "14:30")],
        3: [("10:30", "14:30")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "SoVi Market + Bakery": {
        0: [("11:00", "21:00")],
        1: [("11:00", "21:00")],
        2: [("11:00", "21:00")],
        3: [("11:00", "21:00")],
        4: [("11:00", "21:00")],
        5: [("12:00", "20:30")],
        6: [("12:00", "20:30")],
    },
    "Panda Express": {
        0: [("10:30", "18:00")],
        1: [("10:30", "18:00")],
        2: [("10:30", "18:00")],
        3: [("10:30", "18:00")],
        4: [("10:30", "16:00")],
        5: [],
        6: [],
    },
    "Subway": {
        0: [("10:30", "16:30")],
        1: [("10:30", "16:30")],
        2: [("10:30", "16:30")],
        3: [("10:30", "16:30")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "Main Street Market at Cone": {
        0: [("10:30", "16:30")],
        1: [("10:30", "16:30")],
        2: [("10:30", "16:30")],
        3: [("10:30", "16:30")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "The Bistro at Social 704": {
        0: [("11:00", "14:00")],
        1: [("11:00", "14:00")],
        2: [("11:00", "14:00")],
        3: [("11:00", "14:00")],
        4: [("11:00", "14:00")],
        5: [],
        6: [],
    },
    "Qdoba": {
        0: [("10:30", "18:00")],
        1: [("10:30", "18:00")],
        2: [("10:30", "18:00")],
        3: [("10:30", "18:00")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "Charlotte Greens": {
        0: [("16:30", "22:30")],
        1: [("16:30", "22:30")],
        2: [("16:30", "22:30")],
        3: [("16:30", "22:30")],
        4: [],
        5: [],
        6: [("16:30", "22:30")],
    },
    "Market at Prospector": {
        0: [("10:30", "16:00")],
        1: [("10:30", "16:00")],
        2: [("10:30", "16:00")],
        3: [("10:30", "16:00")],
        4: [("10:30", "14:30")],
        5: [],
        6: [],
    },
    "The Oasis Cafe": {
        0: [("08:30", "19:00")],
        1: [("08:30", "19:00")],
        2: [("08:30", "19:00")],
        3: [("08:30", "19:00")],
        4: [("08:30", "14:30")],
        5: [],
        6: [],
    },
    "Starbucks (Student Union)": {
        0: [("07:00", "19:00")],
        1: [("07:00", "19:00")],
        2: [("07:00", "19:00")],
        3: [("07:00", "19:00")],
        4: [("07:00", "15:00")],
        5: [],
        6: [("09:30", "15:00")],
    },
    "Bojangles": {
        0: [("08:30", "19:00")],
        1: [("08:30", "19:00")],
        2: [("08:30", "19:00")],
        3: [("08:30", "19:00")],
        4: [("08:30", "15:00")],
        5: [("09:30", "15:00")],
        6: [("10:00", "16:00")],
    },
    "Shake Smart": {
        0: [("09:00", "16:00")],
        1: [("09:00", "16:00")],
        2: [("09:00", "16:00")],
        3: [("09:00", "16:00")],
        4: [("09:00", "15:00")],
        5: [],
        6: [],
    },
    "Half Moon Empanadas": {
        0: [("09:00", "18:00")],
        1: [("09:00", "18:00")],
        2: [("09:00", "18:00")],
        3: [("09:00", "18:00")],
        4: [("09:00", "15:00")],
        5: [],
        6: [],
    },
    "Wendy's": {
        0: [("11:00", "23:00")],
        1: [("11:00", "23:00")],
        2: [("11:00", "23:00")],
        3: [("11:00", "23:00")],
        4: [("11:00", "20:00")],
        5: [("12:00", "18:00")],
        6: [("15:00", "23:00")],
    },
    "Market at the Student Union": {
        0: [("07:00", "23:00")],
        1: [("07:00", "23:00")],
        2: [("07:00", "23:00")],
        3: [("07:00", "23:00")],
        4: [("07:00", "20:00")],
        5: [("09:30", "18:30")],
        6: [("09:30", "23:00")],
    },
}

# --- Non-dining facilities: weekly pattern ----------------------------------
# Keys match seed_demo_data.BUILDINGS names.
FACILITY_HOURS = {
    "University Recreation Center": {  # urec.charlotte.edu/hours, "General Fall Hours"
        0: [("06:00", "23:00")],
        1: [("06:00", "23:00")],
        2: [("06:00", "23:00")],
        3: [("06:00", "23:00")],
        4: [("06:00", "21:00")],
        5: [("09:00", "21:00")],
        6: [("11:00", "23:00")],
    },
    # Belk Weight Room (the walk-in space). Courts are Mon-Thu 4-10pm, Fri 4-8pm,
    # Sat-Sun reservation only: see BELK_COURTS.
    "Belk Gymnasium": {
        0: [("16:00", "20:00")],
        1: [("16:00", "20:00")],
        2: [("16:00", "20:00")],
        3: [("16:00", "20:00")],
        4: [("16:00", "20:00")],
        5: [],
        6: [],
    },
    # ASSUMPTION: Mon-Fri. The source only said "7:30am-4pm".
    "Prospector": {
        0: [("07:30", "16:00")],
        1: [("07:30", "16:00")],
        2: [("07:30", "16:00")],
        3: [("07:30", "16:00")],
        4: [("07:30", "16:00")],
        5: [],
        6: [],
    },
    # Atkins "community access" (anyone). Source: Google AI overview citing the library
    # (not the library's own page; re-check). Term time; breaks differ.
    "Atkins": {
        0: [("07:00", "22:00")],
        1: [("07:00", "22:00")],
        2: [("07:00", "22:00")],
        3: [("07:00", "22:00")],
        4: [("07:00", "21:00")],
        5: [("10:00", "21:00")],
        6: [("11:00", "22:00")],
    },
    # Union building hours. Source: Google AI overview; close "00:00" = midnight.
    "Popp Martin Student Union": {
        0: [("07:00", "00:00")],
        1: [("07:00", "00:00")],
        2: [("07:00", "00:00")],
        3: [("07:00", "00:00")],
        4: [("07:00", "00:00")],
        5: [("09:00", "00:00")],
        6: [("09:00", "00:00")],
    },
    # Cone. Source: Google AI overview. Says access moves to 49er ID later in the
    # evening and that hours change in holidays/breaks.
    "Cone University Center": {
        0: [("07:00", "23:00")],
        1: [("07:00", "23:00")],
        2: [("07:00", "23:00")],
        3: [("07:00", "23:00")],
        4: [("07:00", "23:00")],
        5: [("12:00", "23:00")],
        6: [("12:00", "23:00")],
    },
    # Barnhardt SAC. Source: cres.charlotte.edu (official). "Subject to change
    # without notice and do not reflect hours during holidays or semester breaks."
    "Barnhardt Student Activity Center": {
        0: [("07:00", "23:00")],
        1: [("07:00", "23:00")],
        2: [("07:00", "23:00")],
        3: [("07:00", "23:00")],
        4: [("07:00", "21:00")],
        5: [("12:00", "21:00")],
        6: [("12:00", "21:00")],
    },
    # Niner Pantry WALK-IN windows, fall schedule. Source: ninerpantry.charlotte.edu.
    # Tue/Thu 11am-4pm is appointment-only (PANTRY_APPOINTMENTS).
    "Jamil Niner Student Pantry": {
        0: [],
        1: [("16:00", "16:45")],
        2: [("11:00", "15:30")],
        3: [("16:00", "16:45")],
        4: [],
        5: [],
        6: [],
    },
}

# Atkins: ID-ONLY hours that follow the community hours (a valid UNC Charlotte ID is
# required for late-night and overnight access, "typically starting at 10pm").
FACILITY_ID_HOURS = {
    "Atkins": {
        0: [("22:00", "02:00")],
        1: [("22:00", "02:00")],
        2: [("22:00", "02:00")],
        3: [("22:00", "02:00")],
        4: [],
        5: [],
        6: [("22:00", "00:00")],
    },
}

# Niner Pantry appointment-only windows.
PANTRY_APPOINTMENTS = {1: [("11:00", "16:00")], 3: [("11:00", "16:00")]}

BELK_COURTS = {
    0: [("16:00", "22:00")],
    1: [("16:00", "22:00")],
    2: [("16:00", "22:00")],
    3: [("16:00", "22:00")],
    4: [("16:00", "20:00")],
    5: "reservation_only",
    6: "reservation_only",
}

# --- UREC dated overrides ----------------------------------------------------
# UREC Center rows. Per the page, every OTHER UREC facility (Belk included) is
# reservation-only for the whole span of each period below, so BELK follows
# `span` with status reservation_only. Each entry: name, start, end (inclusive),
# `days`: list of (start, end, windows-or-None). None = closed.
UREC_PERIODS = [
    {
        "name": "Fall Break",
        "start": "2026-10-12",
        "end": "2026-10-13",
        "days": [("2026-10-12", "2026-10-13", [("06:00", "18:00")])],
    },
    {
        "name": "Thanksgiving",
        "start": "2026-11-24",
        "end": "2026-11-28",
        "days": [
            ("2026-11-24", "2026-11-24", [("06:00", "18:00")]),
            ("2026-11-25", "2026-11-25", [("06:00", "14:00")]),
            ("2026-11-26", "2026-11-28", None),
        ],
    },
    {
        "name": "Fall Exams & Commencement",
        "start": "2026-12-03",
        "end": "2026-12-11",
        "days": [
            ("2026-12-03", "2026-12-04", [("06:00", "21:00")]),
            ("2026-12-05", "2026-12-05", [("09:00", "21:00")]),
            ("2026-12-06", "2026-12-06", [("11:00", "21:00")]),
            ("2026-12-07", "2026-12-10", [("09:00", "21:00")]),
            ("2026-12-11", "2026-12-11", None),
        ],
    },
    {
        "name": "Winter Deep Clean",
        "start": "2026-12-12",
        "end": "2027-01-08",
        "days": [
            ("2026-12-12", "2027-01-03", None),
            ("2027-01-04", "2027-01-04", [("09:00", "21:00")]),
            ("2027-01-05", "2027-01-08", [("06:00", "21:00")]),
        ],
    },
    {
        "name": "MLK Weekend",
        "start": "2027-01-16",
        "end": "2027-01-18",
        "days": [
            ("2027-01-16", "2027-01-16", [("09:00", "18:00")]),
            ("2027-01-17", "2027-01-17", [("11:00", "18:00")]),
            ("2027-01-18", "2027-01-18", [("11:00", "23:00")]),
        ],
    },
    {
        "name": "Spring Recess",
        "start": "2027-03-05",
        "end": "2027-03-14",
        "days": [
            ("2027-03-05", "2027-03-05", [("06:00", "21:00")]),
            ("2027-03-06", "2027-03-06", [("09:00", "18:00")]),
            ("2027-03-07", "2027-03-07", None),
            ("2027-03-08", "2027-03-11", [("06:00", "20:00")]),
            ("2027-03-12", "2027-03-12", [("06:00", "18:00")]),
            ("2027-03-13", "2027-03-13", [("09:00", "18:00")]),
            ("2027-03-14", "2027-03-14", [("11:00", "23:00")]),
        ],
    },
    {
        "name": "Spring Refresh",
        "start": "2027-04-09",
        "end": "2027-04-11",
        "days": [
            ("2027-04-09", "2027-04-09", [("06:00", "18:00")]),
            ("2027-04-10", "2027-04-10", [("09:00", "18:00")]),
            ("2027-04-11", "2027-04-11", [("11:00", "23:00")]),
        ],
    },
    {
        "name": "Reading Day & Exam Week",
        "start": "2027-04-29",
        "end": "2027-05-07",
        "days": [
            ("2027-04-29", "2027-04-30", [("06:00", "21:00")]),
            ("2027-05-01", "2027-05-01", [("09:00", "21:00")]),
            ("2027-05-02", "2027-05-02", [("11:00", "21:00")]),
            ("2027-05-03", "2027-05-06", [("06:00", "21:00")]),
            ("2027-05-07", "2027-05-07", None),
        ],
    },
    {
        "name": "Commencement & Interim Week",
        "start": "2027-05-08",
        "end": "2027-05-21",
        "days": [
            ("2027-05-08", "2027-05-14", None),
            ("2027-05-15", "2027-05-16", [("12:00", "17:00")]),
            ("2027-05-17", "2027-05-20", [("06:00", "21:00")]),
            ("2027-05-21", "2027-05-21", [("06:00", "18:00")]),
        ],
    },
    {
        "name": "Independence Day Weekend",
        "start": "2027-07-03",
        "end": "2027-07-05",
        "days": [("2027-07-03", "2027-07-05", None)],
    },
]
# NOT included: the page's "Memorial Day Weekend" block. Its heading ("May 30 -
# Apr. 1") and its dates look like copy errors, so confirm with UREC before using.
# Pools (indoor/outdoor, Roy Fielding Aquatic Center) and outdoor fields are on the
# same page and are not modelled here.


def _in(d, a, b):
    return a <= d <= b


def windows_for(facility, day):
    """Windows [(start, end), ...] a facility is walk-in open on `day` (a datetime.date).
    Returns [] if closed. `facility` is a FACILITY_HOURS key or a DINING_HOURS key."""
    iso = day.isoformat()
    if facility in ("University Recreation Center", "Belk Gymnasium"):
        for p in UREC_PERIODS:
            if _in(iso, p["start"], p["end"]):
                if facility == "Belk Gymnasium":
                    return []  # reservation only for the whole period
                for a, b, w in p["days"]:
                    if _in(iso, a, b):
                        return list(w or [])
                return []
    table = FACILITY_HOURS.get(facility) or DINING_HOURS.get(facility)
    return list(table[day.weekday()]) if table else []


def is_reservation_only(facility, day):
    """True on a day Belk Gymnasium is reservation-only: weekends, and the whole of each UREC
    period (fall break, Thanksgiving...). Every other facility is just closed when it has no
    walk-in windows."""
    if facility != "Belk Gymnasium":
        return False
    iso = day.isoformat()
    if any(_in(iso, p["start"], p["end"]) for p in UREC_PERIODS):
        return True
    return day.weekday() >= 5


if __name__ == "__main__":
    import datetime as dt

    d = dt.date
    assert windows_for("Belk Gymnasium", d(2026, 10, 9)) == [("16:00", "20:00")]
    assert windows_for("Belk Gymnasium", d(2026, 10, 10)) == []  # Saturday
    assert windows_for("Belk Gymnasium", d(2026, 10, 12)) == []  # fall break
    assert windows_for("University Recreation Center", d(2026, 10, 12)) == [("06:00", "18:00")]
    assert windows_for("University Recreation Center", d(2026, 11, 26)) == []
    assert windows_for("University Recreation Center", d(2026, 10, 7)) == [("06:00", "23:00")]
    assert windows_for("Prospector", d(2026, 10, 8)) == [("07:30", "16:00")]
    assert windows_for("Social 704", d(2026, 10, 10)) == [("10:00", "18:30")]
    assert windows_for("Charlotte Greens", d(2026, 10, 9)) == []
    assert windows_for("Atkins", d(2026, 10, 7)) == [("07:00", "22:00")]
    assert windows_for("Barnhardt Student Activity Center", d(2026, 10, 10)) == [("12:00", "21:00")]
    assert windows_for("Jamil Niner Student Pantry", d(2026, 10, 7)) == [("11:00", "15:30")]
    assert windows_for("Jamil Niner Student Pantry", d(2026, 10, 9)) == []
    assert windows_for("SoVi", d(2026, 10, 10)) == [("10:30", "20:30")]
    print(
        "dining resources:",
        len(DINING_HOURS),
        "| UREC periods:",
        len(UREC_PERIODS),
        "| checks passed",
    )
