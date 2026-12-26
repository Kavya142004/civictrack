"""The complaint categories used by the application.

``severity`` (1 to 5) says how dangerous this type of problem usually is. It is a
design decision made by us, not something learned from data.
"""

CATEGORIES = {
    "roads": {"name": "Roads and sidewalks", "severity": 3, "sla_hours": 120},
    "streetlights": {"name": "Street lighting", "severity": 3, "sla_hours": 96},
    "traffic": {"name": "Traffic signals and signs", "severity": 5, "sla_hours": 24},
    "sanitation": {"name": "Garbage and cleaning", "severity": 2, "sla_hours": 72},
    "water": {"name": "Water supply", "severity": 4, "sla_hours": 48},
    "sewer": {"name": "Sewers and drainage", "severity": 4, "sla_hours": 48},
    "noise": {"name": "Noise", "severity": 1, "sla_hours": 24},
    "housing": {"name": "Housing and buildings", "severity": 3, "sla_hours": 168},
    "parking": {"name": "Parking and abandoned vehicles", "severity": 2, "sla_hours": 24},
    "parks": {"name": "Trees and parks", "severity": 3, "sla_hours": 168},
    "health": {"name": "Pests and public health", "severity": 4, "sla_hours": 72},
    "environment": {"name": "Air and hazardous waste", "severity": 5, "sla_hours": 48},
    "safety": {"name": "Public order", "severity": 3, "sla_hours": 24},
}
