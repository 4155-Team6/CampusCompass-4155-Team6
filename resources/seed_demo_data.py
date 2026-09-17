"""
Demo seed data for the team meeting.

Buildings and their coordinates are REAL, pulled directly from UNC Charlotte's
own ArcGIS map data (maps.charlotte.edu/prodgis/1/query, Academic Buildings —
Main Campus, captured 2026-09-16). Parking facilities and their rates are
likewise real, from the Visitor Parking layer captured earlier in the same
session.

Resources (the specific rest spots, study nooks, vending machines) are
INVENTED and attached to these real buildings — this matches the plan's
"team-sourced, grows over time" approach for resource data. Users and tips are
fully fake, clearly labeled as test data.

This is meant to run against Group A's Phase 2 models once they exist. It is
NOT a Django management command yet — it's the data, shaped so it drops
straight into one once tasks 1-4 land. Ask Group A to wire this into
`resources/management/commands/seed_demo.py` (or similar) using
`Category.objects.get_or_create`, etc., following the pattern already used in
Phase 1.

Run idea, once the command exists:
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
    {"name": "Parking", "rank_tier": 3, "icon_key": "parking"},
    {"name": "Charging", "rank_tier": 3, "icon_key": "plug"},
]

# ---------------------------------------------------------------------------
# Buildings — REAL data. Source: maps.charlotte.edu ArcGIS FeatureServer,
# Academic Buildings - Main Campus (layer 1). LATITUDE/LONGITUDE below are
# UNCC's own centroid values for each building, not estimated.
# ---------------------------------------------------------------------------

BUILDINGS = [
    {
        "name": "Atkins",
        "campus_number": "0004",
        "latitude": 35.30580786,
        "longitude": -80.73218387,
        "building_type": "academic",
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
]

# ---------------------------------------------------------------------------
# Parking — REAL data. Rate text from the Visitor Parking layer
# (maps.charlotte.edu/prodgis/305/query). Coordinates and total_spaces from
# PaTS's own facilities endpoint, which publishes real capacity per deck
# (building-code, ADA space counts, and a named contact per facility). All
# five facilities below are confirmed from that same source.
#
# Data-use permission contact: PaTS — see team notes for the specific
# contact, not recorded here in application source.
# ---------------------------------------------------------------------------

RATE_TEXT = (
    "$5 first hour, $2 each additional hour, $15 max daily, "
    "$20 lost ticket fee, per visit. Rates subject to change."
)

PARKING_FACILITIES = [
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
]

# ---------------------------------------------------------------------------
# Resources — mix of REAL (vending, dining) and INVENTED (rest/quiet spots).
#
# Vending entries below are REAL: maps.charlotte.edu/prodgis (Vending layer),
# item counts are UNCC's own NOTES field verbatim. Dining entries are REAL:
# same source (Dining layer), named restaurants with their actual location
# within the building. Both matched to buildings above via BL_ID ==
# campus_number.
#
# Rest and Quiet Study entries have no equivalent public data source and are
# INVENTED, attached to real buildings — matches the plan's "team-sourced,
# grows over time" approach.
# ---------------------------------------------------------------------------

RESOURCES = [
    # --- Invented rest/quiet spots ---
    {
        "name": "2nd floor lounge",
        "building": "Woodward Hall",
        "floor": "2",
        "categories": ["Rest"],
        "description": "Couches near the east stairwell.",
    },
    {
        "name": "4th floor study nook",
        "building": "Woodward Hall",
        "floor": "4",
        "categories": ["Quiet Study"],
        "description": "Small enclosed room, seats about 4.",
    },
    {
        "name": "3rd floor silent zone",
        "building": "Atkins",
        "floor": "3",
        "categories": ["Quiet Study"],
    },
    {
        "name": "Halton Reading Room",
        "building": "Atkins",
        "floor": "1",
        "categories": ["Quiet Study", "Rest"],
    },
    {
        "name": "Lobby seating",
        "building": "Atkins",
        "floor": "1",
        "categories": ["Rest"],
    },
    {
        "name": "Charging bar, main lobby",
        "building": "Fretwell",
        "floor": "1",
        "categories": ["Charging"],
    },
    {
        "name": "Quiet corner near west entrance",
        "building": "Cameron Hall",
        "floor": "1",
        "categories": ["Quiet Study", "Rest"],
    },
    {
        "name": "Bench seating outside gym",
        "building": "Belk Gymnasium",
        "floor": None,
        "categories": ["Rest"],
    },
    {
        "name": "Belk Plaza benches",
        "building": None,
        "latitude": 35.3065,
        "longitude": -80.7332,
        "floor": None,
        "categories": ["Rest"],
        "description": "Outdoor seating between the library and the plaza.",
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
    # --- Real vending machines (BL_ID -> campus_number match) ---
    {
        "name": "Vending near elevators",
        "building": "Cameron Hall",  # BL_ID 0096 is on Cameron's addr block; if this
        # doesn't match Group A's numbering exactly, re-home by BL_ID 0096.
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
    # --- Real named restaurants (BL_ID -> campus_number match) ---
    {
        "name": "Starbucks (Atkins)",
        "building": "Atkins",
        "floor": "Ground",
        "categories": ["Food"],
        "description": "Ground Floor, room G26. Real UNCC dining location, BL_ID 0004.",
    },
    {
        "name": "Wild Blue",
        "building": None,  # BL_ID 0005 not among currently seeded buildings
        "latitude": 35.305444,
        "longitude": -80.73310910000001,
        "floor": "2",
        "categories": ["Food"],
        "description": "Real UNCC dining location, BL_ID 0005 (not yet a seeded building).",
    },
    {
        "name": "Subway",
        "building": None,
        "latitude": 35.30547667,
        "longitude": -80.7331085,
        "floor": "2",
        "categories": ["Food"],
        "description": "Real UNCC dining location, BL_ID 0005 (not yet a seeded building).",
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
        "name": "North Main Quad",
        "building": None,
        "latitude": 35.30525649,
        "longitude": -80.73092589,
        "floor": None,
        "categories": ["Rest"],
        "description": "Open quad. Real UNCC data, CAFM 2127.",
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
        "name": "Cauble Quad",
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
]

# ---------------------------------------------------------------------------
# Users — fully fake, clearly labeled. Never real student data.
# ---------------------------------------------------------------------------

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
        "resource": "2nd floor lounge",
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
]
