"""
Demo seed data for the team meeting.

Buildings and their coordinates are REAL, pulled directly from UNC Charlotte's
own ArcGIS map data (maps.charlotte.edu/prodgis/1/query, Academic Buildings —
Main Campus, captured 2026-09-16, objectids corrected against a second pull of
the same layer). Parking facilities and their rates/capacities are likewise
real, from the Visitor Parking layer (rate text) and PaTS's own facilities
data (coordinates, total_spaces) captured in the same session.

The resource list explicitly marks an initial block as invented/demo-only.
Those entries do not establish the personal observation required by the plan.
Vending and dining resources ARE real, sourced
from UNCC's own Vending/Dining layers. Users and tips are fully fake, clearly
labeled as test data.

This is meant to run against Group A's Phase 2 models. It is NOT a Django
management command itself — it's the data, consumed by
`resources/management/commands/seed_demo.py`.

Run:
    python manage.py seed_demo
"""

# ---------------------------------------------------------------------------
# Categories — fixed by the plan, not something to source. rank_tier drives
# the Near Me weighted scoring; icon_key drives the frontend icon.
# ---------------------------------------------------------------------------

CATEGORIES = [
    {"name": "Rest", "rank_tier": 1, "icon_key": "armchair"},
    {"name": "Food", "rank_tier": 2, "icon_key": "tools-kitchen-2"},
    {"name": "Quiet Study", "rank_tier": 3, "icon_key": "books"},
    {"name": "Parking Amenity", "rank_tier": 3, "icon_key": "parking-amenity"},
    {"name": "Charging", "rank_tier": 3, "icon_key": "plug"},
]

# ---------------------------------------------------------------------------
# Buildings — REAL data. Source: maps.charlotte.edu ArcGIS FeatureServer,
# Academic Buildings - Main Campus (layer 1) and the Student Services /
# Administrative layer pulled 2026-09-17. LATITUDE/LONGITUDE are UNCC's own
# centroid values, not estimated. arcgis_objectid values were corrected
# against a direct re-pull of layer 1 — some earlier values in this file were
# inferred and wrong; these are the confirmed OBJECTIDs.
# ---------------------------------------------------------------------------

BUILDINGS = [
    {
        "name": "Atkins",
        "campus_number": "0004",
        "latitude": 35.30580786,
        "longitude": -80.73218387,
        "building_type": "academic",
        "hours": "Open to all: Mon–Thu 7am–10pm, Fri 7am–9pm, Sat 10am–9pm, Sun 11am–10pm. UNC Charlotte ID required after 10pm: Mon–Thu until 2am, Sun until midnight. Term hours; breaks differ.",
        "typical_open_time": "07:00",
        "typical_close_time": "22:00",
        "description": "Also known as the Library. Home to Atkins Library.",
        "arcgis_objectid": 87,
    },
    {
        "name": "Woodward Hall",
        "campus_number": "0056",
        "latitude": 35.30728395,
        "longitude": -80.73538119,
        "building_type": "academic",
        "arcgis_objectid": 119,
    },
    {
        "name": "Fretwell",
        "campus_number": "0045",
        "latitude": 35.3061396,
        "longitude": -80.72900503,
        "building_type": "academic",
        "arcgis_objectid": 94,
    },
    {
        "name": "Colvard",
        "campus_number": "0032",
        "latitude": 35.30487637,
        "longitude": -80.73174692,
        "building_type": "academic",
        "arcgis_objectid": 85,
    },
    {
        "name": "Cameron Hall",
        "campus_number": "0042",
        "latitude": 35.30767428,
        "longitude": -80.73120783,
        "building_type": "academic",
        "description": "Also referred to as CARC.",
        "arcgis_objectid": 83,
    },
    {
        "name": "Belk Gymnasium",
        "campus_number": "0017",
        "latitude": 35.3053805,
        "longitude": -80.73565558,
        "building_type": "athletic",
        "hours": "Weight room Mon–Fri 4pm–8pm, closed Sat–Sun. Courts Mon–Thu 4pm–10pm, Fri 4pm–8pm, Sat–Sun reservation only. Reservation only during breaks (urec.charlotte.edu/hours).",
        "typical_open_time": "16:00",
        "typical_close_time": "20:00",
        "arcgis_objectid": 101,
    },
    {
        "name": "Smith",
        "campus_number": "0012",
        "latitude": 35.30686752,
        "longitude": -80.73146949,
        "building_type": "academic",
        "arcgis_objectid": 97,
    },
    {
        "name": "McEniry",
        "campus_number": "0020",
        "latitude": 35.3071285,
        "longitude": -80.73022955,
        "building_type": "academic",
        "arcgis_objectid": 95,
    },
    {
        "name": "King",
        "campus_number": "0011",
        "latitude": 35.30508024,
        "longitude": -80.73255449,
        "building_type": "administrative",
        "arcgis_objectid": 122,
    },
    {
        "name": "Cato Hall",
        "campus_number": "0048",
        "latitude": 35.30545389,
        "longitude": -80.72872443,
        "building_type": "administrative",
        "description": "Also known as the Chancellor's Office.",
        "arcgis_objectid": 123,
    },
    {
        "name": "Reese",
        "campus_number": "0036",
        "latitude": 35.30466035,
        "longitude": -80.73252541,
        "building_type": "administrative",
        "arcgis_objectid": 124,
    },
    {
        "name": "Harris Alumni Center",
        "campus_number": "0064",
        "latitude": 35.3027431,
        "longitude": -80.73868053,
        "building_type": "administrative",
        "arcgis_objectid": 26,
    },
    {
        "name": "Waddell Center for Student Health & Wellbeing",
        "campus_number": "0065",
        "latitude": 35.31057489,
        "longitude": -80.7296493,
        "building_type": "student services",
        "arcgis_objectid": 52,
    },
    {
        "name": "Gage Undergraduate Admissions Center",
        "campus_number": "0095",
        "latitude": 35.30110272,
        "longitude": -80.73298949,
        "building_type": "administrative",
        "arcgis_objectid": 2373,
    },
    {
        "name": "Jamil Niner Student Pantry",
        "campus_number": "6001",
        "latitude": 35.30994731,
        "longitude": -80.72398409,
        "building_type": "student services",
        "hours": "Fall: Tue & Thu 11am–4pm appointments only, 4pm–4:45pm walk-ins; Wed 11am–3:30pm walk-ins. Closed other days (ninerpantry.charlotte.edu).",
        "arcgis_objectid": 3012,
    },
    {
        "name": "Popp Martin Student Union",
        "campus_number": "0069",
        "latitude": 35.3086188,
        "longitude": -80.73374546,
        "building_type": "student services",
        "hours": "Mon–Fri 7am–midnight; Sat–Sun 9am–midnight. Individual vendors keep their own hours.",
        "typical_open_time": "07:00",
        "arcgis_objectid": 103,
    },
    {
        "name": "Cone University Center",
        "campus_number": "0005",
        "latitude": 35.3051493,
        "longitude": -80.73319934,
        "building_type": "student services",
        "hours": "Mon–Fri 7am–11pm; Sat–Sun 12pm–11pm. Access moves to 49er ID later in the evening; breaks differ.",
        "typical_open_time": "07:00",
        "typical_close_time": "23:00",
        "arcgis_objectid": 30,
    },
    {
        "name": "Barnhardt Student Activity Center",
        "campus_number": "0046",
        "latitude": 35.30621087,
        "longitude": -80.73438147,
        "building_type": "student services",
        "hours": "Mon–Thu 7am–11pm; Fri 7am–9pm; Sat–Sun 12pm–9pm. Holidays and semester breaks differ (cres.charlotte.edu).",
        "typical_open_time": "07:00",
        "typical_close_time": "23:00",
        "arcgis_objectid": 111,
    },
    {
        "name": "University Recreation Center",
        "campus_number": "0096",
        "latitude": 35.30827738,
        "longitude": -80.73515314,
        "building_type": "student services",
        "hours": "Mon–Thu 6am–11pm; Fri 6am–9pm; Sat 9am–9pm; Sun 11am–11pm. Break and exam periods differ (urec.charlotte.edu/hours).",
        "arcgis_objectid": 2374,
    },
    {
        "name": "Prospector",
        "campus_number": "0034",
        "latitude": 35.30682218,
        "longitude": -80.73088127,
        "building_type": "student services",
        "hours": "7:30am–4pm (days not given by source; Mon–Fri assumed). Food vendors inside keep their own, often later, hours.",
        "typical_open_time": "07:30",
        "typical_close_time": "16:00",
        "description": "Campus bookstore.",
        "arcgis_objectid": 54,
    },
    {
        "name": "Housing & Residence Life",
        "campus_number": "0029",
        "latitude": 35.30213225,
        "longitude": -80.73360513,
        "building_type": "student services",
        "arcgis_objectid": 128,
    },
    {
        "name": "South Village Crossing",
        "campus_number": "0082",
        "latitude": 35.30281377,
        "longitude": -80.73481799,
        "building_type": "student services",
        "hours": "Building hours not published here. SoVi dining hall: Mon–Fri 7am–2:30pm & 5pm–8:30pm, Sat–Sun 10:30am–8:30pm.",
        "description": "Also known as SoVi.",
        "arcgis_objectid": 50,
    },
    {
        "name": "Kennedy",
        "campus_number": "0001",
        "latitude": 35.30598939,
        "longitude": -80.73093725,
        "building_type": "administrative",
        "arcgis_objectid": 121,
    },
    {
        "name": "Rowe",
        "campus_number": "0019",
        "latitude": 35.3044754,
        "longitude": -80.73072352,
        "building_type": "academic",
        "arcgis_objectid": 84,
    },
    {
        "name": "Robinson Hall",
        "campus_number": "0051",
        "latitude": 35.30381108,
        "longitude": -80.72993837,
        "building_type": "academic",
        "arcgis_objectid": 86,
    },
    {
        "name": "Storrs",
        "campus_number": "0041",
        "latitude": 35.30459394,
        "longitude": -80.72911431,
        "building_type": "academic",
        "arcgis_objectid": 88,
    },
    {
        "name": "Garinger",
        "campus_number": "0009",
        "latitude": 35.30504611,
        "longitude": -80.73005559,
        "building_type": "academic",
        "arcgis_objectid": 89,
    },
    {
        "name": "Denny",
        "campus_number": "0008",
        "latitude": 35.3054017,
        "longitude": -80.72982479,
        "building_type": "academic",
        "arcgis_objectid": 91,
    },
    {
        "name": "Macy",
        "campus_number": "0002",
        "latitude": 35.3056895,
        "longitude": -80.73040861,
        "building_type": "academic",
        "arcgis_objectid": 92,
    },
    {
        "name": "Friday",
        "campus_number": "0035",
        "latitude": 35.30632823,
        "longitude": -80.72998469,
        "building_type": "academic",
        "arcgis_objectid": 93,
    },
    {
        "name": "Barnard",
        "campus_number": "0016",
        "latitude": 35.30575878,
        "longitude": -80.73005246,
        "building_type": "academic",
        "arcgis_objectid": 99,
    },
    {
        "name": "College of Health and Human Services",
        "campus_number": "0063",
        "latitude": 35.30738864,
        "longitude": -80.73331468,
        "building_type": "academic",
        "arcgis_objectid": 112,
    },
    {
        "name": "Winningham",
        "campus_number": "0010",
        "latitude": 35.30511747,
        "longitude": -80.73041009,
        "building_type": "academic",
        "arcgis_objectid": 120,
    },
    {
        "name": "Johnson Band Center",
        "campus_number": "0087",
        "latitude": 35.3040621,
        "longitude": -80.72876082,
        "building_type": "academic",
        "arcgis_objectid": 139,
    },
    {
        "name": "Mebane Hall",
        "campus_number": "0052",
        "latitude": 35.30757076,
        "longitude": -80.73410058,
        "building_type": "academic",
        "description": "College of Education.",
        "arcgis_objectid": 118,
    },
    {
        "name": "Klein Hall",
        "campus_number": "0097",
        "latitude": 35.30856999,
        "longitude": -80.73003348,
        "building_type": "academic",
        "arcgis_objectid": 4612,
    },
    {
        "name": "EPIC",
        "campus_number": "0072",
        "latitude": 35.30894972,
        "longitude": -80.74170063,
        "building_type": "academic",
        "arcgis_objectid": 100,
    },
    {
        "name": "PORTAL",
        "campus_number": "0080",
        "latitude": 35.31166821,
        "longitude": -80.74300674,
        "building_type": "academic",
        "arcgis_objectid": 68,
    },
    {
        "name": "Grigg",
        "campus_number": "0058",
        "latitude": 35.31117454,
        "longitude": -80.74199889,
        "building_type": "academic",
        "arcgis_objectid": 113,
    },
    {
        "name": "Bioinformatics",
        "campus_number": "0068",
        "latitude": 35.31267572,
        "longitude": -80.74195999999999,
        "building_type": "academic",
        "arcgis_objectid": 114,
    },
    {
        "name": "Duke Centennial Hall",
        "campus_number": "0057",
        "latitude": 35.3119377,
        "longitude": -80.74118543,
        "building_type": "academic",
        "arcgis_objectid": 116,
    },
    {
        "name": "Kulwicki Motorsports Laboratory",
        "campus_number": "0062",
        "latitude": 35.31230779,
        "longitude": -80.74069144,
        "building_type": "academic",
        "arcgis_objectid": 117,
    },
    {
        "name": "Charlotte Teacher Early College",
        "campus_number": "3021",
        "latitude": 35.3081363,
        "longitude": -80.7259996,
        "building_type": "academic",
        "arcgis_objectid": 7492,
    },
    {
        "name": "Charlotte Engineering Early College",
        "campus_number": "0085",
        "latitude": 35.30887769,
        "longitude": -80.74404648,
        "building_type": "academic",
        "arcgis_objectid": 102,
    },
    # --- Added 2026-10-09 from PaTS building data (building-code -> campus_number,
    # latitude/longitude as published). Most are on the Safety & Security access page.
    {
        "name": "Honeywell Innovation Hub",
        "campus_number": "0038",
        "latitude": 35.30746664,
        "longitude": -80.73249687,
        "building_type": "academic",
        "description": "Formerly Burson Building.",
    },
    {
        "name": "Levine Hall",
        "campus_number": "0566",
        "latitude": 35.302893,
        "longitude": -80.732897,
        "building_type": "residence hall",
        "description": "Residence hall.",
    },
    {
        "name": "Hickory",
        "campus_number": "0536",
        "latitude": 35.30920278,
        "longitude": -80.72898107,
        "building_type": "residence hall",
        "description": "Residence hall (also called Hickory Hall).",
    },
    {
        "name": "Cedar",
        "campus_number": "0535",
        "latitude": 35.30956878,
        "longitude": -80.7289654,
        "building_type": "residence hall",
        "description": "Residence hall.",
    },
    {
        "name": "Sycamore",
        "campus_number": "0537",
        "latitude": 35.30883785,
        "longitude": -80.7289962,
        "building_type": "administrative",
    },
    {
        "name": "McMillan Greenhouse",
        "campus_number": "0037",
        "latitude": 35.30768465,
        "longitude": -80.72974828,
        "building_type": "academic",
    },
    {
        "name": "Price Counseling Center",
        "campus_number": "0091",
        "latitude": 35.310198,
        "longitude": -80.730044,
        "building_type": "student services",
    },
    {
        "name": "Memorial Hall",
        "campus_number": "0018",
        "latitude": 35.30378342,
        "longitude": -80.73584819,
        "building_type": "auxiliary",
    },
    {
        "name": "Auxiliary Services Building",
        "campus_number": "0039",
        "latitude": 35.30769743,
        "longitude": -80.73050774,
        "building_type": "auxiliary",
    },
    {
        "name": "BATT CAVE Research Center",
        "campus_number": "0075",
        "latitude": 35.312626,
        "longitude": -80.740254,
        "building_type": "academic",
    },
]

# ---------------------------------------------------------------------------
# Parking — REAL data throughout. Rate text (visitor decks only) is from the
# Visitor Parking layer (maps.charlotte.edu/prodgis/305/query). Coordinates
# and total_spaces for every facility below are from PaTS's own facilities
# data (contact/manager fields intentionally omitted from this file — not
# needed for the app and not something to carry in source).
#
# rate_details is left blank ("") for every non-visitor facility: permit-based
# lots and decks (resident, commuter, F&S, disability, special, additional)
# use semester permits, not the per-visit hourly rate, and that pricing has
# not been sourced. Only the four visitor facilities below carry RATE_TEXT.
# ---------------------------------------------------------------------------

RATE_TEXT = (
    "$5 first hour, $2 each additional hour, $15 max daily, "
    "$20 lost ticket fee, per visit. Rates subject to change."
)

PARKING_FACILITIES = [
    # --- Decks (only visitor facilities carry sourced rate text) ---
    {
        "name": "Union Deck",
        "facility_type": "deck",
        "permit_type": "commuter_fs",
        "total_spaces": 1012,
        "occupied_spaces": 600,
        # Not RATE_TEXT: that's the per-visit visitor rate and doesn't apply
        # to a commuter/faculty-staff permit facility. Permit-based rate text
        # needs to be sourced separately (semester permit cost, not hourly).
        "rate_details": "",
        "latitude": 35.30917159,
        "longitude": -80.73517503,
    },
    {
        "name": "East Deck 1",
        "facility_type": "deck",
        "permit_type": "visitor",
        "total_spaces": 588,
        "occupied_spaces": 350,
        "rate_details": RATE_TEXT,
        "latitude": 35.304769038,
        "longitude": -80.72751539,
    },
    {
        "name": "East Deck 2",
        "facility_type": "deck",
        "permit_type": "visitor",
        "total_spaces": 539,
        "occupied_spaces": 300,
        "rate_details": RATE_TEXT,
        "latitude": 35.305365332,
        "longitude": -80.726865364,
    },
    {
        "name": "Snyder Deck (CRI Deck 1)",
        "facility_type": "deck",
        "permit_type": "visitor",
        "total_spaces": 1320,
        "occupied_spaces": 700,
        "rate_details": RATE_TEXT,
        "latitude": 35.309155,
        "longitude": -80.7434,
    },
    {
        "name": "South Village Deck",
        "facility_type": "deck",
        "permit_type": "visitor",
        "total_spaces": 1225,
        "occupied_spaces": 900,
        "rate_details": RATE_TEXT,
        "latitude": 35.300588,
        "longitude": -80.736159,
    },
    # --- Resident, F&S lots ---
    {
        "name": "Lot 16",
        "facility_type": "lot",
        "permit_type": "resident_fs",
        "total_spaces": 280,
        "occupied_spaces": 150,
        "rate_details": "",
        "latitude": 35.30859778,
        "longitude": -80.731365495,
    },
    {
        "name": "Lot 21",
        "facility_type": "lot",
        "permit_type": "resident_fs",
        "total_spaces": 139,
        "occupied_spaces": 80,
        "rate_details": "",
        "latitude": 35.311265095,
        "longitude": -80.731005877,
    },
    {
        "name": "Lot 20",
        "facility_type": "lot",
        "permit_type": "resident_fs",
        "total_spaces": 116,
        "occupied_spaces": 60,
        "rate_details": "",
        "latitude": 35.310262643,
        "longitude": -80.732569168,
    },
    {
        "name": "Lot 13",
        "facility_type": "lot",
        "permit_type": "resident_fs",
        "total_spaces": 146,
        "occupied_spaces": 90,
        "rate_details": "",
        "latitude": 35.310868969,
        "longitude": -80.727507047,
    },
    # --- Disability parking ---
    {
        "name": "Lot 16A",
        "facility_type": "lot",
        "permit_type": "disability",
        "total_spaces": 40,
        "occupied_spaces": 10,
        "rate_details": "",
        "latitude": 35.307758144,
        "longitude": -80.730077183,
    },
    # --- Special parking ---
    {
        "name": "Lot 6A",
        "facility_type": "lot",
        "permit_type": "special",
        "total_spaces": 111,
        "occupied_spaces": 50,
        "rate_details": "",
        "latitude": 35.308794272,
        "longitude": -80.724631696,
    },
    # --- Commuter decks and lots ---
    {
        "name": "East Deck 3",
        "facility_type": "deck",
        "permit_type": "commuter",
        "total_spaces": 803,
        "occupied_spaces": 500,
        "rate_details": "",
        "latitude": 35.305968655,
        "longitude": -80.726084988,
    },
    {
        "name": "Central Deck (West Deck)",
        "facility_type": "deck",
        "permit_type": "commuter",
        "total_spaces": 767,
        "occupied_spaces": 480,
        "rate_details": "",
        "latitude": 35.305462724,
        "longitude": -80.73655715,
    },
    {
        "name": "Lot 5",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 582,
        "occupied_spaces": 350,
        "rate_details": "",
        "latitude": 35.307320088,
        "longitude": -80.727063525,
    },
    {
        "name": "Lot 5A",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 251,
        "occupied_spaces": 140,
        "rate_details": "",
        "latitude": 35.307450883,
        "longitude": -80.725529427,
    },
    {
        "name": "Lot 4A",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 128,
        "occupied_spaces": 70,
        # PaTS's own data aliases this lot as "lot 5a" despite different
        # coordinates from the actual Lot 5A above — kept as its own real
        # entry under its real building-name rather than merged.
        "rate_details": "",
        "latitude": 35.306817994,
        "longitude": -80.725248335,
    },
    {
        "name": "Lot 7",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 125,
        "occupied_spaces": 60,
        "rate_details": "",
        "latitude": 35.304441813,
        "longitude": -80.73585448,
    },
    {
        "name": "Lot 7A",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 42,
        "occupied_spaces": 20,
        "rate_details": "",
        "latitude": 35.303927149,
        "longitude": -80.736421414,
    },
    {
        "name": "Lot 32 (Lot CRI 2)",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 133,
        "occupied_spaces": 70,
        "rate_details": "",
        "latitude": 35.310712091,
        "longitude": -80.74301019,
    },
    {
        "name": "Lot 23",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 180,
        "occupied_spaces": 90,
        "rate_details": "",
        "latitude": 35.309231952,
        "longitude": -80.740621233,
    },
    {
        "name": "Lot 26",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 114,
        "occupied_spaces": 60,
        "rate_details": "",
        "latitude": 35.312842037,
        "longitude": -80.731192642,
    },
    {
        "name": "Lot 12",
        "facility_type": "lot",
        "permit_type": "commuter",
        "total_spaces": 84,
        "occupied_spaces": 40,
        "rate_details": "",
        "latitude": 35.311484005,
        "longitude": -80.728793816,
    },
    # --- Additional parking lots ---
    {
        "name": "CARC Front Lot",
        "facility_type": "lot",
        "permit_type": "additional",
        "total_spaces": 5,
        "occupied_spaces": 2,
        "rate_details": "",
        "latitude": 35.307989681,
        "longitude": -80.731323573,
    },
    {
        "name": "Smith Rear Lot",
        "facility_type": "lot",
        "permit_type": "additional",
        "total_spaces": 3,
        "occupied_spaces": 1,
        "rate_details": "",
        "latitude": 35.307207194,
        "longitude": -80.731553081,
    },
    {
        "name": "Lot 4",
        "facility_type": "lot",
        "permit_type": "additional",
        "total_spaces": 37,
        "occupied_spaces": 15,
        # PaTS's own data aliases this lot as "east deck 2" despite being a
        # separate entry from the actual East Deck 2 above — kept as its own
        # real entry rather than merged.
        "rate_details": "",
        "latitude": 35.306607699,
        "longitude": -80.726012909,
    },
    {
        "name": "Lot 30",
        "facility_type": "lot",
        "permit_type": "additional",
        "total_spaces": 10,
        "occupied_spaces": 4,
        "rate_details": "",
        "latitude": 35.304482252,
        "longitude": -80.733130704,
    },
    {
        "name": "Chancellor's Lot",
        "facility_type": "lot",
        "permit_type": "additional",
        "total_spaces": 71,
        "occupied_spaces": 30,
        "rate_details": "",
        "latitude": 35.30048229,
        "longitude": -80.739560874,
    },
    {
        "name": "Alumni Lot",
        "facility_type": "lot",
        "permit_type": "additional",
        "total_spaces": 16,
        "occupied_spaces": 6,
        "rate_details": "",
        "latitude": 35.30289966,
        "longitude": -80.739228657,
    },
    {
        "name": "Wells Fargo Lot",
        "facility_type": "lot",
        "permit_type": "additional",
        "total_spaces": 13,
        "occupied_spaces": 5,
        "rate_details": "",
        "latitude": 35.306865161,
        "longitude": -80.740179543,
    },
]

# ---------------------------------------------------------------------------
# Resources — mix of REAL (vending, dining) and INVENTED (rest/quiet spots).
#
# Vending entries are REAL: maps.charlotte.edu/prodgis (Vending layer), item
# counts are UNCC's own NOTES field verbatim. Dining entries are REAL: same
# source (Dining layer), named restaurants with their actual location within
# the building. Both matched to buildings above via BL_ID == campus_number.
#
# Rest and Quiet Study entries have no equivalent public data source and are
# INVENTED, attached to real buildings; they do not establish personal observation.
#
# Resource names are unique across the whole list on purpose: the seed
# command's get_or_create keys on name alone, so two resources sharing a name
# (even in different buildings) would collide and only the first would ever
# be created. Building name is folded into the resource name wherever a
# generic label ("lobby seating", "2nd floor lounge") would otherwise repeat.
# ---------------------------------------------------------------------------

RESOURCES = [
    # --- Invented rest/quiet spots ---
    {
        "name": "Woodward Hall — 2nd floor lounge",
        "building": "Woodward Hall",
        "floor": "2",
        "categories": ["Rest"],
        "description": "Demo-only placeholder; not personally verified. Couches near the east stairwell.",
    },
    {
        "name": "4th floor study nook",
        "building": "Woodward Hall",
        "floor": "4",
        "categories": ["Quiet Study"],
        "description": "Demo-only placeholder; not personally verified. Small enclosed room, seats about 4.",
    },
    {
        "name": "3rd floor silent zone",
        "building": "Atkins",
        "floor": "3",
        "categories": ["Quiet Study"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Halton Reading Room",
        "building": "Atkins",
        "floor": "1",
        "categories": ["Quiet Study", "Rest"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Atkins — lobby seating",
        "building": "Atkins",
        "floor": "1",
        "categories": ["Rest"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Charging bar, main lobby",
        "building": "Fretwell",
        "floor": "1",
        "categories": ["Charging"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Quiet corner near west entrance",
        "building": "Cameron Hall",
        "floor": "1",
        "categories": ["Quiet Study", "Rest"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Bench seating outside gym",
        "building": "Belk Gymnasium",
        "floor": None,
        "categories": ["Rest"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "CHHS rings",
        "building": None,
        "latitude": 35.3065,
        "longitude": -80.7332,
        "floor": None,
        "categories": ["Rest"],
        "description": "Demo-only placeholder; not personally verified. Hammocks in the natural area.",
    },
    # Demo-only / invented placeholders; not personally verified.
    {
        "name": "McEniry demo quiet study area",
        "building": "McEniry",
        "floor": "1",
        "categories": ["Quiet Study"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "McEniry demo charging spot",
        "building": "McEniry",
        "floor": "1",
        "categories": ["Charging"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Smith demo rest area",
        "building": "Smith",
        "floor": "1",
        "categories": ["Rest"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Colvard demo quiet study area",
        "building": "Colvard",
        "floor": "1",
        "categories": ["Quiet Study"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Belk Gymnasium demo charging spot",
        "building": "Belk Gymnasium",
        "floor": "1",
        "categories": ["Charging"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "King Building — reserved ADA parking",
        "building": "King",
        "floor": None,
        "categories": ["Parking Amenity"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    {
        "name": "Cato Hall — bike racks",
        "building": "Cato Hall",
        "floor": None,
        "categories": ["Parking Amenity"],
        "description": "Demo-only placeholder; not personally verified.",
    },
    # --- Real vending machines (BL_ID -> campus_number match) ---
    {
        "name": "Vending near elevators",
        # Recorded BL_ID 0096 matches this building's campus_number.
        "building": "University Recreation Center",
        "floor": "1",
        "categories": ["Food"],
        "description": "2 Beverage, 1 Snack, 1 Vengo. (real UNCC data, BL_ID 0096)",
    },
    {
        "name": "Vending, Room 109",
        "building": "Colvard",  # BL_ID 0032 matches Colvard's campus_number above
        "floor": "1",
        "categories": ["Food"],
        "description": "3 Beverage, 1 Snack. (real UNCC data, BL_ID 0032)",
    },
    {
        "name": "Vending, Room 2006",
        "building": "Colvard",
        "floor": "2",
        "categories": ["Food"],
        "description": "1 Beverage, 1 Snack. (real UNCC data, BL_ID 0032)",
    },
    {
        "name": "Vending, Room G09",
        "building": "Atkins",  # BL_ID 0004 matches Atkins
        "floor": "Ground",
        "categories": ["Food"],
        "description": "1 Beverage, 2 Snack/Food, 1 Coffee. (real UNCC data, BL_ID 0004)",
    },
    {
        "name": "Vending, Room 117",
        "building": "Atkins",
        "floor": "1",
        "categories": ["Food"],
        "description": "1 Beverage, 1 Snack. (real UNCC data, BL_ID 0004)",
    },
    {
        "name": "Vending, Room 300A",
        "building": "Smith",  # BL_ID 0012 matches Smith
        "floor": "3",
        "categories": ["Food"],
        "description": "2 Beverage, 1 Snack. (real UNCC data, BL_ID 0012)",
    },
    {
        "name": "Vending, Room 128",
        "building": "Fretwell",  # BL_ID 0045 matches Fretwell
        "floor": "1",
        "categories": ["Food"],
        "description": "1 Beverage, 1 Snack. (real UNCC data, BL_ID 0045)",
    },
    {
        "name": "Vending, Room 118",
        "building": "Fretwell",
        "floor": "1",
        "categories": ["Food"],
        "description": "1 Beverage, 1 Snack. (real UNCC data, BL_ID 0045)",
    },
    {
        "name": "Vending, Room 112",
        "building": "Woodward Hall",  # BL_ID 0056 matches Woodward Hall
        "floor": "1",
        "categories": ["Food"],
        "description": "2 Beverage, 2 Snack. (real UNCC data, BL_ID 0056)",
    },
    # --- Real named restaurants. Source: UNCC dining feed (JSON export). `hours` is
    # a display string built from the snapshot week Oct 4-10, 2026 (retrieved
    # 2026-10-09); structured hours are in service_hours_data.DINING_HOURS.
    # Feed entries NOT seeded: Market at Dubois (Center City, no building seeded),
    # Late Night Niners Delivery (no location), Auntie Anne's Cart (no building).
    {
        "name": "Starbucks (Atkins)",
        "building": "Atkins",
        "floor": "Ground",
        "categories": ["Food"],
        "hours": "Mon–Thu 7:30am–7pm; Fri 7:30am–3pm; Sun 12:30pm–5pm; Closed Sat",
        "description": "Ground Floor, room G26. Real UNCC dining location, BL_ID 0004.",
    },
    {
        "name": "Wild Blue",
        "building": "Cone University Center",
        "latitude": 35.305444,
        "longitude": -80.73310910000001,
        "floor": "2",
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–4:30pm; Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Wild Blue Sushi. Real UNCC dining location, BL_ID 0005.",
    },
    {
        "name": "Subway",
        "building": "Cone University Center",
        "latitude": 35.30547667,
        "longitude": -80.7331085,
        "floor": "2",
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–4:30pm; Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Real UNCC dining location, BL_ID 0005.",
    },
    {
        "name": "Main Street Market at Cone",
        "building": "Cone University Center",
        "floor": "2",
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–4:30pm; Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Real UNCC dining location (Cone Mainstreet Market).",
    },
    {
        "name": "Chick-fil-A",
        "building": "Prospector",
        "floor": "Lower",
        "categories": ["Food"],
        "hours": "Mon–Thu 8:30am–7:30pm; Fri 8:30am–5pm; Closed Sat–Sun",
        "description": "Lower Prospector. Real UNCC dining location.",
    },
    {
        "name": "The Halal Shack",
        "building": "Prospector",
        "floor": "Upper",
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–4pm; Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Upper Prospector. Real UNCC dining location.",
    },
    {
        "name": "Burger 704",
        "building": "Prospector",
        "floor": "Lower",
        "categories": ["Food"],
        "hours": "Mon–Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Lower Prospector. Real UNCC dining location.",
    },
    {
        "name": "Panda Express",
        "building": "Prospector",
        "floor": "Upper",
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–6pm; Fri 10:30am–4pm; Closed Sat–Sun",
        "description": "Upper Prospector. Real UNCC dining location. (Earlier seed had this in Cone; the Oct 2026 dining feed lists Upper Prospector.)",
    },
    {
        "name": "Qdoba",
        "building": "Prospector",
        "floor": "Upper",
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–6pm; Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Upper Prospector. Real UNCC dining location.",
    },
    {
        "name": "Market at Prospector",
        "building": "Prospector",
        "floor": "Lower",
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–4pm; Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Lower Prospector. Real UNCC dining location.",
    },
    {
        "name": "The Oasis Cafe",
        "building": "Prospector",
        "floor": "Upper",
        "categories": ["Food"],
        "hours": "Mon–Thu 8:30am–7pm; Fri 8:30am–2:30pm; Closed Sat–Sun",
        "description": "Upper Prospector. Real UNCC dining location.",
    },
    {
        "name": "Social 704",
        "building": "Popp Martin Student Union",
        "floor": "2",
        "categories": ["Food"],
        "hours": "Mon–Thu 7:30am–11pm; Fri 7:30am–8:30pm; Sat 10am–6:30pm; Sun 10am–2pm, 5pm–8:30pm",
        "description": "All-you-can-eat dining hall, Union 240. Real UNCC dining location.",
    },
    {
        "name": "Social 704 Express",
        "building": "Popp Martin Student Union",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Thu 11am–10pm; Fri 11am–8pm; Closed Sat–Sun",
        "description": "Takeout only. Real UNCC dining location.",
    },
    {
        "name": "The Bistro at Social 704",
        "building": "Popp Martin Student Union",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Fri 11am–2pm; Closed Sat–Sun",
        "description": "Real UNCC dining location.",
    },
    {
        "name": "Starbucks (Student Union)",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Food"],
        "hours": "Mon–Thu 7am–7pm; Fri 7am–3pm; Sun 9:30am–3pm; Closed Sat",
        "description": "First floor, Union 110. Real UNCC dining location.",
    },
    {
        "name": "Bojangles",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Food"],
        "hours": "Mon–Thu 8:30am–7pm; Fri 8:30am–3pm; Sat 9:30am–3pm; Sun 10am–4pm",
        "description": "Union Square Food Court. Real UNCC dining location.",
    },
    {
        "name": "Shake Smart",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Food"],
        "hours": "Mon–Thu 9am–4pm; Fri 9am–3pm; Closed Sat–Sun",
        "description": "Union Square Food Court. Real UNCC dining location.",
    },
    {
        "name": "Half Moon Empanadas",
        "building": "Popp Martin Student Union",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Thu 9am–6pm; Fri 9am–3pm; Closed Sat–Sun",
        "description": "Real UNCC dining location.",
    },
    {
        "name": "Wendy's",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Food"],
        "hours": "Mon–Thu 11am–11pm; Fri 11am–8pm; Sat 12pm–6pm; Sun 3pm–11pm",
        "description": "Union Square Food Court. Real UNCC dining location.",
    },
    {
        "name": "Market at the Student Union",
        "building": "Popp Martin Student Union",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Thu 7am–11pm; Fri 7am–8pm; Sat 9:30am–6:30pm; Sun 9:30am–11pm",
        "description": "Powered by Amazon Just Walk Out. Real UNCC dining location. May be the same place as 'Market on Craver' below; confirm.",
    },
    {
        "name": "SoVi",
        "building": "South Village Crossing",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Fri 7am–2:30pm, 5pm–8:30pm; Sat–Sun 10:30am–8:30pm",
        "description": "All-you-can-eat dining hall. Real UNCC dining location.",
    },
    {
        "name": "SoVi Market + Bakery",
        "building": "South Village Crossing",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Fri 11am–9pm; Sat–Sun 12pm–8:30pm",
        "description": "Real UNCC dining location.",
    },
    {
        "name": "Charlotte Greens",
        "building": "South Village Crossing",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Thu 4:30pm–10:30pm; Sun 4:30pm–10:30pm; Closed Fri–Sat",
        "description": "Real UNCC dining location.",
    },
    {
        "name": "Thoughtful Cup",
        "building": "Fretwell",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Thu 7:30am–6pm; Fri 7:30am–3pm; Closed Sat–Sun",
        "description": "Real UNCC dining location.",
    },
    {
        "name": "Aurum Café featuring Auntie Anne's",
        "building": "Klein Hall",
        "floor": None,
        "categories": ["Food"],
        "hours": "Mon–Thu 10:30am–4:30pm; Fri 10:30am–2:30pm; Closed Sat–Sun",
        "description": "Real UNCC dining location.",
    },
    # Not in the Oct 2026 dining feed: confirm still open before the demo.
    {
        "name": "Erbert & Gerbert's",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Food"],
        "description": "Market on Craver. Real UNCC dining location. NOT in the Oct 2026 dining feed; confirm still open.",
    },
    {
        "name": "Market on Craver",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Food"],
        "description": "Grab-and-go market on the first floor. Real UNCC dining location. Not in the Oct 2026 dining feed (possibly now 'Market at the Student Union'); confirm.",
    },
    # --- Real outdoor common areas (quads, gardens) — standalone, no building ---
    {
        "name": "West Main Quad",
        "building": None,
        "latitude": 35.30541262,
        "longitude": -80.73433186,
        "floor": None,
        "categories": ["Rest"],
        "description": "Open quad. Real UNCC data, CAFM 2130.",
    },
    {
        "name": "East Main Quad",
        "building": None,
        "latitude": 35.30545431,
        "longitude": -80.72921715,
        "floor": None,
        "categories": ["Rest"],
        "description": "Open quad. Real UNCC data, CAFM 2129.",
    },
    {
        "name": "Belk Plaza",
        "building": None,
        "latitude": 35.30525649,
        "longitude": -80.73092589,
        "floor": None,
        "categories": ["Rest"],
        "description": "Open plaza. Real UNCC data, CAFM 2127.",
    },
    {
        "name": "Arts Quad",
        "building": None,
        "latitude": 35.30453283,
        "longitude": -80.72994263,
        "floor": None,
        "categories": ["Rest"],
        "description": "Open quad. Real UNCC data, CAFM 2128.",
    },
    {
        "name": "North Main Quad",
        "building": None,
        "latitude": 35.3074286,
        "longitude": -80.7337183,
        "floor": None,
        "categories": ["Rest"],
        "description": "Open quad. Real UNCC data, CAFM 2146.",
    },
    {
        "name": "Van Landingham Glen",
        "building": None,
        "latitude": 35.30702349,
        "longitude": -80.72813466,
        "floor": None,
        "categories": ["Rest"],
        "description": "Garden. Real UNCC data, CAFM 2101.",
    },
    {
        "name": "Susie Harwood Garden",
        "building": None,
        "latitude": 35.30834769,
        "longitude": -80.72863618,
        "floor": None,
        "categories": ["Rest"],
        "description": "Garden. Real UNCC data, CAFM 2126.",
    },
    {
        "name": "Popp Martin — 1st floor lounge",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Rest"],
        "description": "Open seating near the entrance.",
    },
    {
        "name": "Game room",
        "building": "Popp Martin Student Union",
        "floor": "1",
        "categories": ["Rest"],
    },
    {
        "name": "2nd floor study area",
        "building": "Cone University Center",
        "floor": "2",
        "categories": ["Quiet Study"],
    },
    {
        "name": "Charging station, main floor",
        "building": "Barnhardt Student Activity Center",
        "floor": "1",
        "categories": ["Charging"],
    },
    {
        "name": "University Rec Center — lobby seating",
        "building": "University Recreation Center",
        "floor": "1",
        "categories": ["Rest"],
    },
    {
        "name": "Study tables, 2nd floor",
        "building": "Housing & Residence Life",
        "floor": "2",
        "categories": ["Quiet Study"],
    },
    {
        "name": "Waiting area",
        "building": "King",
        "floor": "1",
        "categories": ["Rest"],
    },
    {
        "name": "Reese — 2nd floor lounge",
        "building": "Reese",
        "floor": "2",
        "categories": ["Rest"],
    },
    {
        "name": "Charging bar",
        "building": "Waddell Center for Student Health & Wellbeing",
        "floor": "1",
        "categories": ["Charging"],
    },
    {
        "name": "Barnard — 1st floor lounge",
        "building": "Barnard",
        "floor": "1",
        "categories": ["Rest"],
    },
    {
        "name": "Quiet study room",
        "building": "Robinson Hall",
        "floor": "1",
        "categories": ["Quiet Study"],
    },
    {
        "name": "Vending machines",
        "building": "Denny",
        "floor": "1",
        "categories": ["Food"],
    },
]

# ---------------------------------------------------------------------------
# Users — fully fake, clearly labeled. Never real student data.
# ---------------------------------------------------------------------------

# Shared by seed_demo and the student login page. Chosen so Django's
# password validators accept it and so it is not similar to test-0001 /
# Jordan / Testuser. Fictional demo accounts only — never a real password.
TEST_ACCOUNT_PASSWORD = "CampusCompass9!"

TEST_USERS = [
    {
        "username": "test-0001",
        "first_name": "Jordan",
        "last_name": "Testuser",
        "student_id": "800000001",
    },
    {
        "username": "test-0002",
        "first_name": "Alex",
        "last_name": "Testuser",
        "student_id": "800000002",
    },
    {
        "username": "test-0003",
        "first_name": "Sam",
        "last_name": "Testuser",
        "student_id": "800000003",
    },
]

# ---------------------------------------------------------------------------
# Tips — fake, illustrating the availability signal that feeds Near Me.
# ---------------------------------------------------------------------------

SAMPLE_TIPS = [
    {
        "resource": "Woodward Hall — 2nd floor lounge",
        "user": "test-0001",
        "text": "Usually empty after 2pm.",
        "availability_signal": "empty",
    },
    {
        "resource": "3rd floor silent zone",
        "user": "test-0002",
        "text": "Packed during finals week.",
        "availability_signal": "full",
    },
    {
        "resource": "4th floor study nook",
        "user": "test-0003",
        "text": "A few seats left around 10am, fills up by noon.",
        "availability_signal": "moderate",
    },
    {
        "resource": "Halton Reading Room",
        "user": "test-0001",
        "text": "Quiet all morning, gets loud once classes let out.",
        "availability_signal": "moderate",
    },
    {
        "resource": "Atkins — lobby seating",
        "user": "test-0002",
        "text": "Almost always has open seats, even during midterms.",
        "availability_signal": "empty",
    },
    {
        "resource": "Charging bar, main lobby",
        "user": "test-0003",
        "text": "Only 2 outlets free right now, rest are taken.",
        "availability_signal": "moderate",
    },
    {
        "resource": "Bench seating outside gym",
        "user": "test-0001",
        "text": "Great spot between classes, rarely crowded.",
        "availability_signal": "empty",
    },
    {
        "resource": "Belk Plaza",
        "user": "test-0002",
        "text": "Every bench taken on sunny days around lunchtime.",
        "availability_signal": "full",
    },
    {
        "resource": "Popp Martin — 1st floor lounge",
        "user": "test-0003",
        "text": "Pretty open on weekday mornings.",
        "availability_signal": "empty",
    },
    {
        "resource": "Game room",
        "user": "test-0001",
        "text": "Always busy after 4pm, hard to get a seat.",
        "availability_signal": "full",
    },
    {
        "resource": "Study tables, 2nd floor",
        "user": "test-0002",
        "text": "Half the tables open most of the day.",
        "availability_signal": "moderate",
    },
    {
        "resource": "Barnard — 1st floor lounge",
        "user": "test-0003",
        "text": "Nobody really uses this one, always free.",
        "availability_signal": "empty",
    },
]

# ---------------------------------------------------------------------------
# Clubs — fake, illustrating registration, approval, and roles. The first
# member listed with role "President" is who seed_demo registers the club
# as (Club.submitted_by), matching register_club's real rules.
#
# "description" and "contact" are not yet fields on the Club model, so
# seed_demo doesn't write them anywhere — kept here so they're ready to use
# once/if the model grows them, rather than losing this data now.
# ---------------------------------------------------------------------------

CLUBS = [
    {
        "name": "Charlotte Robotics Club",
        "description": "Builds and competes with student-designed robots; open to all majors.",
        "contact": "robotics-club-demo@example.edu",
        "status": "approved",
        "members": [
            {"user": "test-0001", "role": "President"},
            {"user": "test-0002", "role": "Treasurer"},
            {"user": "test-0003", "role": "Member"},
        ],
    },
    {
        "name": "Charlotte Hiking Society",
        "description": "Weekend hikes and outdoor trips around the Charlotte area.",
        "contact": "hiking-society-demo@example.edu",
        "status": "approved",
        "members": [
            {"user": "test-0002", "role": "President"},
            {"user": "test-0003", "role": "Vice President"},
        ],
    },
    {
        "name": "Culinary Creators Club",
        "description": "Cooking demos, recipe swaps, and a monthly potluck.",
        "contact": "culinary-club-demo@example.edu",
        "status": "pending",
        "members": [
            {"user": "test-0003", "role": "President"},
        ],
    },
    {
        "name": "Debate & Discourse Society",
        "description": "Weekly debates on current topics, open format.",
        "contact": "debate-society-demo@example.edu",
        "status": "approved",
        "members": [
            {"user": "test-0001", "role": "President"},
            {"user": "test-0003", "role": "Officer"},
            {"user": "test-0002", "role": "Member"},
        ],
    },
    {
        "name": "Sustainability Action Group",
        "description": "Campus sustainability projects and awareness events.",
        "contact": "sustainability-group-demo@example.edu",
        "status": "pending",
        "members": [
            {"user": "test-0002", "role": "President"},
        ],
    },
    # Three approved, one-member clubs so a signed-in viewer who isn't in
    # any of them (test-0001 isn't — sign in as that account) sees the
    # non-member club page view.
    {
        "name": "Charlotte Film Society",
        "description": "Weekly screenings and discussion.",
        "contact": "film-society-demo@example.edu",
        "status": "approved",
        "members": [
            {"user": "test-0002", "role": "President"},
        ],
    },
    {
        "name": "Niner Chess Collective",
        "description": "Casual games and tournaments.",
        "contact": "chess-demo@example.edu",
        "status": "approved",
        "members": [
            {"user": "test-0003", "role": "President"},
        ],
    },
    {
        "name": "Campus Gardening Club",
        "description": "Tending the community garden plots.",
        "contact": "gardening-demo@example.edu",
        "status": "approved",
        "members": [
            {"user": "test-0002", "role": "President"},
        ],
    },
]

# ---------------------------------------------------------------------------
# Events — fake, illustrating a club's posted events. "club" must match a
# CLUBS entry's name exactly. "start_offset_days" is relative to whenever
# seed_demo runs (negative is in the past), so the demo always has a mix of
# upcoming and past events regardless of when it's seeded; seed_demo anchors
# it to a fixed hour on that day so re-running within the same day is a
# no-op. "duration_hours" combines with start_offset_days to produce
# start_time/end_time. created_by is whichever member has role "President"
# in that club's CLUBS entry, same as the club's own submitted_by.
# ---------------------------------------------------------------------------

EVENTS = [
    {
        "club": "Charlotte Robotics Club",
        "title": "Intro to Arduino Workshop",
        "event_type": "study",
        "description": "Hands-on workshop for beginners, no experience needed.",
        "building": "EPIC",
        "location_detail": "Room 2100",
        "start_offset_days": 2,
        "duration_hours": 2,
        "capacity": 25,
        "waitlist_cap": 10,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Charlotte Robotics Club",
        "title": "Robotics Officer Planning Meeting",
        "event_type": "career",
        "description": "Officers-only meeting to plan next semester's build schedule.",
        "building": "EPIC",
        "location_detail": "Room 2104",
        "start_offset_days": 1,
        "duration_hours": 1,
        "capacity": None,
        "waitlist_cap": 0,
        "members_only": True,
        "status": "active",
    },
    {
        "club": "Charlotte Hiking Society",
        "title": "Crowders Mountain Day Hike",
        "event_type": "outdoors",
        "description": "Carpool leaves from campus at 8am, moderate difficulty trail.",
        "building": None,
        "location_detail": "Meet at Student Union circle",
        "start_offset_days": 6,
        "duration_hours": 6,
        "capacity": 15,
        "waitlist_cap": 5,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Charlotte Hiking Society",
        "title": "Gear Swap & Info Session",
        "event_type": "social",
        "description": "Bring gear you don't need, take what you do. Open to all.",
        "building": "Popp Martin Student Union",
        "location_detail": "Lobby",
        "start_offset_days": -5,
        "duration_hours": 2,
        "capacity": None,
        "waitlist_cap": 0,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Culinary Creators Club",
        "title": "Monthly Potluck",
        "event_type": "food",
        "description": "Bring a dish, any cuisine welcome.",
        "building": "Cone University Center",
        "location_detail": "Multipurpose Room",
        "start_offset_days": 4,
        "duration_hours": 2,
        "capacity": 40,
        "waitlist_cap": 15,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Debate & Discourse Society",
        "title": "Weekly Debate Night",
        "event_type": "study",
        "description": "This week's topic: campus parking policy. Open floor after.",
        "building": "Fretwell",
        "location_detail": "Room 128",
        "start_offset_days": 1,
        "duration_hours": 1,
        "capacity": 30,
        "waitlist_cap": 10,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Debate & Discourse Society",
        "title": "Regional Tournament Watch Party",
        "event_type": "social",
        "description": "Live-streaming the regional finals with snacks.",
        "building": "Fretwell",
        "location_detail": "Room 118",
        "start_offset_days": 12,
        "duration_hours": 3,
        "capacity": 20,
        "waitlist_cap": 0,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Sustainability Action Group",
        "title": "Campus Cleanup Day",
        "event_type": "outdoors",
        "description": "Gloves and bags provided, meet at the quad.",
        "building": None,
        "location_detail": "West Main Quad",
        "start_offset_days": 3,
        "duration_hours": 3,
        "capacity": None,
        "waitlist_cap": 0,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Sustainability Action Group",
        "title": "Composting 101",
        "event_type": "study",
        "description": "Learn how campus composting works and how to start your own.",
        "building": "Colvard",
        "location_detail": "Room 109",
        "start_offset_days": -10,
        "duration_hours": 1,
        "capacity": 20,
        "waitlist_cap": 5,
        "members_only": False,
        "status": "active",
    },
    {
        "club": "Culinary Creators Club",
        "title": "Knife Skills Class",
        "event_type": "food",
        "description": "Cancelled — instructor unavailable, will reschedule.",
        "building": "Cone University Center",
        "location_detail": "Kitchen Lab",
        "start_offset_days": 7,
        "duration_hours": 2,
        "capacity": 12,
        "waitlist_cap": 0,
        "members_only": False,
        "status": "cancelled",
    },
]

# ---------------------------------------------------------------------------
# Club-less study sessions (Phase 14). Times are offsets from now so one
# session is always in progress. Keyed on title (club is always None).
# ---------------------------------------------------------------------------

STUDY_SESSIONS = [
    {
        "title": "ITSC 2214 midterm group",
        "created_by": "test-0001",
        "building": "Atkins",
        "location_detail": "2nd floor group rooms",
        "course_tag": "ITSC 2214",
        "meeting_mode": "in_person",
        "visibility": "open",
        "start_offset_hours": -1,
        "duration_hours": 3,
        "capacity": 8,
        "waitlist_cap": 3,
        "description": "Open study group. Bring notes and questions.",
    },
    {
        "title": "Friends-only calc review",
        "created_by": "test-0001",
        "building": "Fretwell",
        "location_detail": "Room 118",
        "course_tag": "MATH 1242",
        "meeting_mode": "in_person",
        "visibility": "friends_only",
        "start_offset_hours": 4,
        "duration_hours": 2,
        "capacity": 6,
        "waitlist_cap": 2,
        "description": "Friends of Jordan only.",
    },
]

SAMPLE_FRIENDSHIPS = [
    {"requester": "test-0001", "addressee": "test-0002", "status": "accepted"},
    {"requester": "test-0003", "addressee": "test-0001", "status": "pending"},
]

SAMPLE_SESSION_REGISTRATIONS = [
    {"user": "test-0002", "title": "ITSC 2214 midterm group"},
]

# ---------------------------------------------------------------------------
# Event registrations — fake, so /events/mine/ has something to show for
# each demo account out of the box. "club"+"title" must match an EVENTS
# entry exactly, and that entry must be "active" — seed_demo runs these
# through events.register_for_event (not a raw create), so a cancelled or
# past event here would raise the same way it would for a real student.
# ---------------------------------------------------------------------------

SAMPLE_EVENT_REGISTRATIONS = [
    {
        "user": "test-0001",
        "club": "Charlotte Robotics Club",
        "title": "Intro to Arduino Workshop",
    },
    {
        "user": "test-0002",
        "club": "Debate & Discourse Society",
        "title": "Weekly Debate Night",
    },
    {
        "user": "test-0003",
        "club": "Sustainability Action Group",
        "title": "Campus Cleanup Day",
    },
]

# ---------------------------------------------------------------------------
# Notifications — fake, so the bell (/notifications/) has something to show
# without needing to trigger every real notify() path by hand (club
# approval, removal, a tip, a report resolving). "hours_ago" backdates
# created_at so they land in a believable newest-first order; seed_demo
# recomputes it every run the same way EVENTS' start_offset_days does.
# "type" matches resources/clubs.py's notify() calls where one exists
# (club_removed, president_nominated); the rest use the plan's other listed
# types (07-pwa-and-phase6-plan.md line 931) even though nothing calls
# notify() for them yet (report resolution, tip confirmation).
# ---------------------------------------------------------------------------

SAMPLE_NOTIFICATIONS = [
    {
        "user": "test-0001",
        "type": "club_approved",
        "hours_ago": 2,
        "message": "Charlotte Robotics Club was approved.",
    },
    {
        "user": "test-0001",
        "type": "report",
        "hours_ago": 20,
        "message": "Your report on Atkins — lobby seating was resolved.",
    },
    {
        "user": "test-0001",
        "type": "president_nominated",
        "hours_ago": 50,
        "message": "You were named President of Debate & Discourse Society.",
    },
    {
        "user": "test-0002",
        "type": "club_approved",
        "hours_ago": 5,
        "message": "Your request to join Charlotte Hiking Society was approved.",
    },
    {
        "user": "test-0002",
        "type": "tip",
        "hours_ago": 30,
        "message": "Your tip on Belk Plaza was added.",
    },
    {
        "user": "test-0003",
        "type": "club",
        "hours_ago": 8,
        "message": "Culinary Creators Club is awaiting admin approval.",
    },
    {
        "user": "test-0003",
        "type": "report",
        "hours_ago": 96,
        "message": "Your report on Lot 5 was dismissed.",
    },
]
