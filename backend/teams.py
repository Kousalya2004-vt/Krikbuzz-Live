"""Squads for the always-live demo match."""
from __future__ import annotations

TEAM_A = {
    "name": "Mumbai Mavericks",
    "short": "MUM",
    "players": [
        "Arjun Rathore",
        "Vikram Sen",
        "Rohan Kapoor",
        "Dev Malhotra",
        "Kabir Nair",
        "Ishaan Verma",
        "Yash Thakur",
        "Aditya Bose",
        "Nikhil Rao",
        "Sameer Khan",
        "Karan Pillai",
    ],
    "bowlers": ["Karan Pillai", "Nikhil Rao", "Sameer Khan", "Yash Thakur", "Aditya Bose"],
}

TEAM_B = {
    "name": "Chennai Chargers",
    "short": "CHE",
    "players": [
        "Sanjay Iyer",
        "Karthik Menon",
        "Virat Deshmukh",
        "Rahul Pillai",
        "Ashwin Subramanian",
        "Manav Joshi",
        "Tejas Kulkarni",
        "Praveen Nambiar",
        "Mohit Sharma",
        "Harish Reddy",
        "Suresh Warrier",
    ],
    "bowlers": ["Suresh Warrier", "Harish Reddy", "Mohit Sharma", "Praveen Nambiar", "Tejas Kulkarni"],
}

TEAMS = {TEAM_A["name"]: TEAM_A, TEAM_B["name"]: TEAM_B}
VENUE = "Wankhede Stadium, Mumbai"
