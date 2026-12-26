"""Step 1: turn the raw NYC 311 export into a small training file.

Raw data: 111,069 real service requests from October 2013 (NYC Open Data, "311 Service
Requests"), as published in https://github.com/jvns/pandas-cookbook

    python -m ml.prepare_data path/to/311-service-requests.csv
"""

import sys

import pandas as pd

OUTPUT = "ml/data/complaints.csv.gz"

# Which 311 complaint types belong to which of our categories. Types that are not city
# problems (tax questions, licence requests, taxi complaints...) are left out.
MAPPING = {
    "roads": [
        "Street Condition", "Highway Condition", "Sidewalk Condition", "Curb Condition",
        "Bridge Condition", "Tunnel Condition",
    ],
    "streetlights": ["Street Light Condition"],
    "traffic": [
        "Traffic Signal Condition", "Street Sign - Damaged", "Street Sign - Missing",
        "Street Sign - Dangling", "Highway Sign - Damaged",
    ],
    "sanitation": [
        "Dirty Conditions", "Sanitation Condition", "Missed Collection (All Materials)",
        "Litter Basket / Request", "Sweeping/Missed-Inadequate", "Vacant Lot",
        "Overflowing Litter Baskets", "Other Enforcement", "Recycling Enforcement",
    ],
    "water": ["Water System", "Water Conservation", "Water Quality", "Drinking Water"],
    "sewer": ["Sewer", "Standing Water", "Indoor Sewage"],
    "noise": [
        "Noise", "Noise - Commercial", "Noise - Street/Sidewalk", "Noise - Vehicle",
        "Noise - Park", "Noise - Helicopter", "Noise - House of Worship",
        "Collection Truck Noise",
    ],
    "housing": [
        "HEATING", "GENERAL CONSTRUCTION", "PLUMBING", "PAINT - PLASTER", "NONCONST", "ELECTRIC",
        "Building/Use", "General Construction/Plumbing", "APPLIANCE", "Construction", "Elevator",
        "Non-Residential Heat", "Boilers", "Electrical", "CONSTRUCTION", "Plumbing",
        "STRUCTURAL", "School Maintenance", "Mold", "Scaffold Safety", "Cranes and Derricks",
    ],
    "parking": [
        "Blocked Driveway", "Illegal Parking", "Derelict Vehicle", "Derelict Vehicles",
        "Derelict Bicycle",
    ],
    "parks": [
        "Damaged Tree", "Overgrown Tree/Branches", "Root/Sewer/Sidewalk Condition", "Dead Tree",
        "Maintenance or Facility", "Illegal Tree Damage", "Violation of Park Rules",
        "Animal in a Park", "Plant", "Poison Ivy",
    ],
    "health": [
        "Rodent", "Food Establishment", "Food Poisoning", "Unsanitary Animal Pvt Property",
        "Smoking", "Unsanitary Pigeon Condition", "Harboring Bees/Wasps", "Public Toilet",
        "Illegal Animal Kept as Pet", "Unsanitary Animal Facility", "Beach/Pool/Sauna Complaint",
    ],
    "environment": [
        "Air Quality", "Hazardous Materials", "Lead", "Industrial Waste", "Asbestos",
        "Indoor Air Quality",
    ],
    "safety": [
        "Homeless Encampment", "Vending", "Graffiti", "Animal Abuse", "Drinking",
        "Unleashed Dog", "Bike/Roller/Skate Chronic", "Urinating in Public", "Disorderly Youth",
        "Panhandling", "Illegal Fireworks", "Homeless Person Assistance", "Traffic",
    ],
}  # fmt: skip


def main(source: str) -> None:
    columns = {
        "Created Date": "created_at",
        "Closed Date": "closed_at",
        "Complaint Type": "complaint_type",
        "Descriptor": "descriptor",
        "Location Type": "location_type",
        "Incident Address": "address",
        "Borough": "borough",
        "Latitude": "latitude",
        "Longitude": "longitude",
    }
    raw = pd.read_csv(source, usecols=list(columns), low_memory=False).rename(columns=columns)

    category_of = {t: category for category, types in MAPPING.items() for t in types}
    raw["category"] = raw["complaint_type"].map(category_of)
    data = raw[raw["category"].notna() & (raw["borough"] != "Unspecified")].copy()

    for column in ("created_at", "closed_at"):
        data[column] = pd.to_datetime(data[column], format="%m/%d/%Y %I:%M:%S %p")
    data["descriptor"] = data["descriptor"].fillna("")
    data["borough"] = data["borough"].str.title()
    data = data.drop_duplicates().sort_values("created_at")
    # Five decimals is about one metre, which is enough for us.
    data[["latitude", "longitude"]] = data[["latitude", "longitude"]].round(5)
    data.to_csv(OUTPUT, index=False)
    print(f"{len(raw):,} raw rows -> {len(data):,} usable rows")
    print(data["category"].value_counts().to_string())


if __name__ == "__main__":
    main(sys.argv[1])
