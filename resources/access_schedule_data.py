"""
Building access schedules and calendar periods for Campus Compass (Phase 13).

SOURCES
- Building access: UNC Charlotte Safety and Security, "Building Access Schedule"
  (safetyandsecurity.charlotte.edu/building-access-schedules/, URL confirmed by the
  team 2026-10-09). Transcribed by hand from screenshots taken 2026-10-09.
- Calendar: UNC Charlotte Office of the Registrar, "Academic Year Fall 2026 -
  Summer 2027", printed 2026-10-09.

READ THIS FIRST
- This is DOOR ACCESS, not staffed service hours. Levels:
    open         anyone may enter
    id_required  49er ID (card or mobile) needed
    restricted   locked / authorised access only
- Only `open` and `id_required` windows are listed. Any time not covered by a
  window is `restricted`. That is how the source page defines "restricted".
- Days are Python weekday numbers: Monday = 0 ... Sunday = 6.
- Times are 24-hour local time (America/New_York), "HH:MM".
- Precedence on a given date: holiday > break > term. On a holiday every
  building is restricted (the page says so).
- Completeness: the screenshots overlap at every scroll boundary. The row that looks
  cut off after "Honeywell Innovation Hub" is that building's own weekend line, and
  the next row is "Housing and Residence Life", so no row appears to be missing.
  Two separate transcriptions of the 40 rows matched on every window.
- Price Counseling Center closes noon-1pm on weekdays (source note), kept in `note`.
"""

SOURCE_URL = "https://safetyandsecurity.charlotte.edu/building-access-schedules/"
SOURCE_RETRIEVED = "2026-10-09"
# TODO: this path names the 2025-2026 year; replace with the Fall 2026 - Summer 2027 page URL.
CALENDAR_SOURCE_URL = (
    "https://registrar.charlotte.edu/calendars-schedules/academic-year-fall-2025-spring-2026-2/"
)

WEEKDAYS = [0, 1, 2, 3, 4]
WEEKEND = [5, 6]
ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]


def win(days, start, end, level, note=""):
    return {"days": list(days), "start": start, "end": end, "level": level, "note": note}


# ---- Regular-term templates -------------------------------------------------
T_ACAD = [win(WEEKDAYS, "07:00", "19:30", "open"), win(WEEKDAYS, "19:30", "22:00", "id_required")]
T_ACAD_WKND_NONE = T_ACAD
T_ACAD_WKND_ID = T_ACAD + [win(WEEKEND, "07:00", "18:00", "id_required")]
T_ACAD_WKND_OPEN = T_ACAD + [win(WEEKEND, "07:00", "18:00", "open")]
T_OFFICE_8_17 = [win(WEEKDAYS, "08:00", "17:00", "open")]

# ---- Break-period templates -------------------------------------------------
B_DAILY_ID_7_18 = [win(ALL_DAYS, "07:00", "18:00", "id_required")]
B_WKDY_ID_7_18 = [win(WEEKDAYS, "07:00", "18:00", "id_required")]
B_WKDY_ID_8_17 = [win(WEEKDAYS, "08:00", "17:00", "id_required")]
B_WKDY_OPEN_8_17 = [win(WEEKDAYS, "08:00", "17:00", "open")]
B_OPEN_7_20 = [
    win(WEEKDAYS, "07:00", "20:00", "open"),
    win(WEEKDAYS, "20:00", "22:00", "id_required"),
    win(WEEKEND, "07:00", "18:00", "open"),
]

# seed_name is the Building.name used in seed_demo_data.py; None = not seeded.
ACCESS_SCHEDULES = [
    {
        "page_name": "Auxiliary Services Building",
        "seed_name": "Auxiliary Services Building",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "Barnard",
        "seed_name": "Barnard",
        "term": T_ACAD_WKND_NONE,
        "break": B_WKDY_ID_7_18,
    },
    {
        "page_name": "BATT CAVE Research Center",
        "seed_name": "BATT CAVE Research Center",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "Bioinformatics Building",
        "seed_name": "Bioinformatics",
        "term": T_ACAD_WKND_NONE,
        "break": B_WKDY_ID_7_18,
    },
    {
        "page_name": "Cameron Hall",
        "seed_name": "Cameron Hall",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {
        "page_name": "Career Center",
        "seed_name": None,
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "College of Health and Human Services",
        "seed_name": "College of Health and Human Services",
        "term": T_ACAD_WKND_OPEN,
        "break": B_OPEN_7_20,
    },
    {
        "page_name": "Colvard",
        "seed_name": "Colvard",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {"page_name": "Denny", "seed_name": "Denny", "term": T_ACAD_WKND_ID, "break": B_DAILY_ID_7_18},
    {
        "page_name": "Duke Centennial Hall",
        "seed_name": "Duke Centennial Hall",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {"page_name": "EPIC", "seed_name": "EPIC", "term": T_ACAD_WKND_ID, "break": B_DAILY_ID_7_18},
    {
        "page_name": "Facilities Annex One (J-Building)",
        "seed_name": None,
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "Facilities Management and Police and Public Safety",
        "seed_name": None,
        "term": T_OFFICE_8_17,
        "break": B_WKDY_OPEN_8_17,
    },
    {
        "page_name": "Facilities Operations and Parking Services (FOPS)",
        "seed_name": None,
        "term": T_OFFICE_8_17,
        "break": B_WKDY_OPEN_8_17,
    },
    {
        "page_name": "Fretwell",
        "seed_name": "Fretwell",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {
        "page_name": "Friday",
        "seed_name": "Friday",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {
        "page_name": "Gage Undergraduate Admissions Center",
        "seed_name": "Gage Undergraduate Admissions Center",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_OPEN_8_17,
    },
    {
        "page_name": "Garinger",
        "seed_name": "Garinger",
        "term": T_ACAD_WKND_NONE,
        "break": B_WKDY_ID_7_18,
    },
    {"page_name": "Grigg", "seed_name": "Grigg", "term": T_ACAD_WKND_NONE, "break": B_WKDY_ID_7_18},
    {
        "page_name": "Harris Alumni Center",
        "seed_name": "Harris Alumni Center",
        "term": [win(WEEKDAYS, "08:30", "17:00", "open")],
        "break": [win(WEEKDAYS, "08:30", "17:00", "id_required")],
    },
    {
        "page_name": "Honeywell Innovation Hub (formerly Burson Building)",
        "seed_name": "Honeywell Innovation Hub",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
        "note": "Break table lists this building as 'Burson Building'.",
    },
    {
        "page_name": "Housing and Residence Life",
        "seed_name": "Housing & Residence Life",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "King Building",
        "seed_name": "King",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_OPEN_8_17,
    },
    {
        "page_name": "Klein Hall",
        "seed_name": "Klein Hall",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {
        "page_name": "Levine Hall",
        "seed_name": "Levine Hall",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {"page_name": "Macy", "seed_name": "Macy", "term": T_ACAD_WKND_NONE, "break": B_WKDY_ID_7_18},
    {
        "page_name": "McEniry",
        "seed_name": "McEniry",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {
        "page_name": "McMillan Greenhouse",
        "seed_name": "McMillan Greenhouse",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "Mebane Hall",
        "seed_name": "Mebane Hall",
        "term": T_ACAD_WKND_OPEN,
        "break": B_OPEN_7_20,
    },
    {
        "page_name": "Memorial Hall",
        "seed_name": "Memorial Hall",
        "term": [win(WEEKDAYS, "07:00", "19:00", "open")],
        "break": [win(WEEKDAYS, "07:00", "19:00", "id_required")],
    },
    {
        "page_name": "PORTAL",
        "seed_name": "PORTAL",
        "term": [win(WEEKDAYS, "07:00", "17:30", "open")],
        "break": [win(WEEKDAYS, "07:00", "17:30", "id_required")],
    },
    {
        "page_name": "Price Counseling Center",
        "seed_name": "Price Counseling Center",
        "term": [
            win([0, 1, 2, 3], "09:00", "17:00", "open", "closed noon to 1pm"),
            win([4], "09:00", "16:00", "open", "closed noon to 1pm"),
        ],
        "break": B_WKDY_ID_8_17,
        "note": "Term note: building closed each weekday noon to 1pm.",
    },
    {
        "page_name": "Reese Building",
        "seed_name": "Reese",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_OPEN_8_17,
    },
    {
        "page_name": "Rowe Arts Building",
        "seed_name": "Rowe",
        "term": [win(WEEKDAYS, "07:30", "21:00", "open")],
        "break": [win(WEEKDAYS, "07:30", "21:00", "open")],
    },
    {"page_name": "Smith", "seed_name": "Smith", "term": T_ACAD_WKND_ID, "break": B_DAILY_ID_7_18},
    {
        "page_name": "Storrs",
        "seed_name": "Storrs",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {
        "page_name": "Sycamore",
        "seed_name": "Sycamore",
        "term": T_OFFICE_8_17,
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "Waddell Center for Student Health & Wellbeing",
        "seed_name": "Waddell Center for Student Health & Wellbeing",
        "term": [win([0, 1, 2, 4], "08:00", "17:00", "open"), win([3], "09:00", "17:00", "open")],
        "break": B_WKDY_ID_8_17,
    },
    {
        "page_name": "Winningham",
        "seed_name": "Winningham",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
    {
        "page_name": "Woodward Hall",
        "seed_name": "Woodward Hall",
        "term": T_ACAD_WKND_ID,
        "break": B_DAILY_ID_7_18,
    },
]

# Seeded buildings with NO entry on the access page. Their hours must come from
# each facility's own page, with the URL recorded. Do not guess.
# Belk Gymnasium, University Recreation Center and Prospector now have hours in
# service_hours_data.py (UREC page / team-supplied). Hickory and Cedar (residence
# halls) were added to the seed 2026-10-09 and are not on the access page either.
SEEDED_NOT_ON_ACCESS_PAGE = [
    "Atkins",  # library: library's own hours
    "Belk Gymnasium",
    "Cato Hall",
    "Jamil Niner Student Pantry",
    "Popp Martin Student Union",
    "Cone University Center",
    "Barnhardt Student Activity Center",
    "University Recreation Center",
    "Prospector",
    "South Village Crossing",
    "Kennedy",
    "Robinson Hall",
    "Johnson Band Center",
    "Kulwicki Motorsports Laboratory",
    "Charlotte Teacher Early College",  # K-12 school, probably out of scope
    "Charlotte Engineering Early College",  # K-12 school, probably out of scope
    "Hickory",
    "Cedar",
]

# ---- Hours from the facilities themselves (Phase 13) -------------------------------------
# Seeded buildings with no entry on the access page (SEEDED_NOT_ON_ACCESS_PAGE) and what is
# known about each. Keyed by Building.name (the seed name, not the page's).
#   status       own_page      "published on the facility's own page": `note` holds the hours as
#                              the facility words them and `source_url` is that page
#                not_published "access schedule not published": nothing was found
#   note         text only (Building.facility_hours_note, 500 characters). Never turned into
#                door-access windows, so a close after midnight (Atkins 2 AM) is fine here.
#   door_access  {"term": [windows]} in the ACCESS_SCHEDULES format, loaded as ordinary door-access
#                windows. Only for buildings the team chose to treat as ordinary academic buildings.
#   verify       why this still needs a person before the demo. Printed by the seed; not stored.
# The loader sets status, source and note only while they are still unknown or empty, so an
# admin's edit is never overwritten.
UNCONFIRMED_ACADEMIC = "Unconfirmed: assumed to follow the academic-building schedule."
T_ASSUMED_ACADEMIC = [
    win(WEEKDAYS, "07:00", "19:30", "open", UNCONFIRMED_ACADEMIC),
    win(WEEKDAYS, "19:30", "22:00", "id_required", UNCONFIRMED_ACADEMIC),
]

FACILITY_HOURS = [
    {
        "seed_name": "University Recreation Center",
        "status": "own_page",
        "note": "Mon-Thu 6 AM-11 PM; Fri 6 AM-9 PM; Sat 9 AM-9 PM; Sun 11 AM-11 PM",
        "source_url": "https://urec.charlotte.edu/",
        "verify": "The /hours page the data was read from (2026-10-09) now returns 404; "
        "the link is the site's home page.",
    },
    {
        "seed_name": "Belk Gymnasium",
        "status": "own_page",
        "note": "Mon-Fri 7-11 AM; Sat 9 AM-9 PM; Sun 12-11 PM; "
        "weight room and aquatics have separate schedules",
        "source_url": "https://urec.charlotte.edu/",
        "verify": "Incomplete by design (separate schedules). Differs from the older "
        "Building.hours text (weight room Mon-Fri 4-8 PM). No source URL was given; "
        "the UREC home page is used.",
    },
    {
        "seed_name": "Barnhardt Student Activity Center",
        "status": "own_page",
        "note": "Mon-Thu 7 AM-11 PM; Fri 7 AM-9 PM; Sat-Sun 12-9 PM",
        "source_url": "https://sac.charlotte.edu/",
        "verify": "Earlier data cites cres.charlotte.edu for these hours; confirm which page is current.",
    },
    {
        "seed_name": "Cone University Center",
        "status": "own_page",
        "note": "Mon-Fri 7 AM-11 PM; Sat-Sun 12-11 PM, academic year",
        "source_url": "https://cone.charlotte.edu/",
        "verify": "Earlier data got these hours from a Google AI overview, not the facility's page.",
    },
    {
        "seed_name": "Atkins",
        "status": "own_page",
        "note": "Mon-Thu 7 AM-2 AM; Fri 7 AM-9 PM; Sat 10 AM-9 PM; Sun 11 AM-12 AM",
        "source_url": "https://library.charlotte.edu/visit-study/hours",
        "verify": "Earlier data got these hours from a Google AI overview; check the library's page.",
    },
    {
        "seed_name": "Popp Martin Student Union",
        "status": "own_page",
        "note": "Mon-Fri 7 AM-12 AM; Sat-Sun 9 AM-12 AM; may vary on holidays and breaks",
        "source_url": "",
        "verify": "No source URL was given. Earlier data got these hours from a Google AI overview.",
    },
    {
        "seed_name": "Jamil Niner Student Pantry",
        "status": "own_page",
        "note": "Tue and Thu 11 AM-4 PM by appointment, 4-4:45 PM walk-ins; "
        "Wed 11 AM-3:30 PM walk-ins",
        "source_url": "https://ninerpantry.charlotte.edu/",
        "verify": "The task text said 'appointments after 4 PM'; the pantry's own page as recorded "
        "in service_hours_data.py says appointments until 4 PM and walk-ins 4-4:45 PM, "
        "which is what is loaded.",
    },
    {
        "seed_name": "Cato Hall",
        "status": "own_page",
        "note": "Mon-Fri 8 AM-5 PM (office hours); closed weekends",
        "source_url": "",
        "verify": "No source URL was given.",
    },
    {
        "seed_name": "Johnson Band Center",
        "status": "own_page",
        "note": "Mon-Fri 7 AM-7:30 PM (general academic building hours; unconfirmed)",
        "source_url": "",
        "verify": "Unconfirmed and no source URL: these are general academic-building hours.",
    },
    {
        "seed_name": "Robinson Hall",
        "status": "not_published",
        "door_access": {"term": T_ASSUMED_ACADEMIC},
        "verify": "Not on the access page. Weekday academic-building windows are an assumption "
        "(each window's note says so).",
    },
    {
        "seed_name": "Kennedy",
        "status": "not_published",
        "door_access": {"term": T_ASSUMED_ACADEMIC},
        "verify": "Not on the access page. Weekday academic-building windows are an assumption "
        "(each window's note says so).",
    },
    {"seed_name": "Hickory", "status": "not_published"},
    {"seed_name": "Cedar", "status": "not_published"},
    {"seed_name": "Charlotte Engineering Early College", "status": "not_published"},
    {"seed_name": "Charlotte Teacher Early College", "status": "not_published"},
    {"seed_name": "Kulwicki Motorsports Laboratory", "status": "not_published"},
    {"seed_name": "Prospector", "status": "not_published"},
    {"seed_name": "South Village Crossing", "status": "not_published"},
]

# ---- Calendar periods (Registrar, Academic Year Fall 2026 - Summer 2027) ----
# kind: "holiday" = Registrar says "University Closed" -> every building restricted
#       "break"   = multi-day no-classes period; the BREAK schedule applies
# `confirmed_for_access` False means the Registrar names the dates but the access
# page does not say whether it applies its "break periods" table to them. Admins
# can edit these in the Django admin (CalendarPeriod).
CALENDAR_PERIODS = [
    {
        "name": "Labor Day",
        "kind": "holiday",
        "start": "2026-09-07",
        "end": "2026-09-07",
        "source": "Registrar: Labor Day - University Closed",
        "confirmed_for_access": True,
    },
    {
        "name": "Student Recess (fall break)",
        "kind": "break",
        "start": "2026-10-12",
        "end": "2026-10-13",
        "source": "Registrar: Student Recess - No Classes",
        "confirmed_for_access": False,
    },
    {
        "name": "Thanksgiving Break (no classes)",
        "kind": "break",
        "start": "2026-11-25",
        "end": "2026-11-28",
        "source": "Registrar: Thanksgiving Break - No Classes (Nov 25-28)",
        "confirmed_for_access": False,
    },
    {
        "name": "Thanksgiving Break (University Closed)",
        "kind": "holiday",
        "start": "2026-11-26",
        "end": "2026-11-27",
        "source": "Registrar: Thanksgiving Break - University Closed",
        "confirmed_for_access": True,
    },
    {
        "name": "Winter Break (University Closed)",
        "kind": "holiday",
        "start": "2026-12-24",
        "end": "2026-12-26",
        "source": "Registrar: Winter Break - University Closed",
        "confirmed_for_access": True,
    },
    {
        "name": "Winter Break (University Closed)",
        "kind": "holiday",
        "start": "2026-12-28",
        "end": "2026-12-31",
        "source": "Registrar: Winter Break - University Closed",
        "confirmed_for_access": True,
    },
    {
        "name": "New Year's Day (observed)",
        "kind": "holiday",
        "start": "2027-01-01",
        "end": "2027-01-01",
        "source": "Registrar: New Year's Day Observed - University Closed",
        "confirmed_for_access": True,
    },
    {
        "name": "Martin Luther King Jr. Day",
        "kind": "holiday",
        "start": "2027-01-18",
        "end": "2027-01-18",
        "source": "Registrar: Dr. Martin Luther King Jr. Day - University Closed",
        "confirmed_for_access": True,
    },
    {
        "name": "Spring Recess",
        "kind": "break",
        "start": "2027-03-08",
        "end": "2027-03-13",
        "source": "Registrar: Student Spring Recess - No Classes",
        "confirmed_for_access": False,
    },
    {
        "name": "July 4th Holiday (observed)",
        "kind": "holiday",
        "start": "2027-07-05",
        "end": "2027-07-05",
        "source": "Registrar: July 4th Holiday Observed - University Closed",
        "confirmed_for_access": True,
    },
]
# Dec 27, 2026 is a Sunday and is not listed by the Registrar; treat as term
# weekend unless an admin adds it.


def schedule_for(date_kind):
    """date_kind is 'term' or 'break'. Returns {seed_name: windows} for seeded buildings."""
    return {r["seed_name"]: r[date_kind] for r in ACCESS_SCHEDULES if r["seed_name"]}


if __name__ == "__main__":
    # Imported here, not at module level, so this file has no hard dependency
    # on seed_demo_data.py for its normal use (schedule_for() at import time).
    from resources.seed_demo_data import BUILDINGS

    mapped = [r["seed_name"] for r in ACCESS_SCHEDULES if r["seed_name"]]
    accounted_for = set(mapped) | set(SEEDED_NOT_ON_ACCESS_PAGE)
    unaccounted = sorted(b["name"] for b in BUILDINGS if b["name"] not in accounted_for)

    print("page rows:", len(ACCESS_SCHEDULES))
    print("seeded buildings covered:", len(mapped))
    print("seeded buildings not on the page:", len(SEEDED_NOT_ON_ACCESS_PAGE))
    print("total accounted for:", len(mapped) + len(SEEDED_NOT_ON_ACCESS_PAGE))
    if unaccounted:
        raise SystemExit(
            "seeded buildings with no access-schedule entry and no "
            "SEEDED_NOT_ON_ACCESS_PAGE note: " + ", ".join(unaccounted)
        )
