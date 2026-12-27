"""Teams and squads for the matches shown in Krikbuzz Live."""
from __future__ import annotations


def _roles(names_roles: list[tuple[str, str]]) -> dict:
    return {name: role for name, role in names_roles}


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

TEAM_A["roles"] = _roles([
    ("Arjun Rathore", "Batter"),
    ("Vikram Sen", "Batter"),
    ("Rohan Kapoor", "Batter"),
    ("Dev Malhotra", "Wicketkeeper"),
    ("Kabir Nair", "All-rounder"),
    ("Ishaan Verma", "All-rounder"),
    ("Yash Thakur", "Bowler"),
    ("Aditya Bose", "Bowler"),
    ("Nikhil Rao", "Bowler"),
    ("Sameer Khan", "Bowler"),
    ("Karan Pillai", "Bowler"),
])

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

TEAM_B["roles"] = _roles([
    ("Sanjay Iyer", "Batter"),
    ("Karthik Menon", "Wicketkeeper"),
    ("Virat Deshmukh", "Batter"),
    ("Rahul Pillai", "Batter"),
    ("Ashwin Subramanian", "All-rounder"),
    ("Manav Joshi", "All-rounder"),
    ("Tejas Kulkarni", "Bowler"),
    ("Praveen Nambiar", "Bowler"),
    ("Mohit Sharma", "Bowler"),
    ("Harish Reddy", "Bowler"),
    ("Suresh Warrier", "Bowler"),
])

TEAM_C = {
    "name": "Delhi Dynamos",
    "short": "DEL",
    "players": [
        "Aarav Chauhan",
        "Neeraj Bhardwaj",
        "Siddharth Rana",
        "Kunal Oberoi",
        "Ritesh Yadav",
        "Aman Grover",
        "Piyush Bhatia",
        "Tarun Mehta",
        "Vishal Dagar",
        "Jatin Solanki",
        "Om Prakash",
    ],
    "bowlers": ["Piyush Bhatia", "Tarun Mehta", "Vishal Dagar", "Jatin Solanki", "Om Prakash"],
}

TEAM_C["roles"] = _roles([
    ("Aarav Chauhan", "Batter"),
    ("Neeraj Bhardwaj", "Wicketkeeper"),
    ("Siddharth Rana", "Batter"),
    ("Kunal Oberoi", "Batter"),
    ("Ritesh Yadav", "All-rounder"),
    ("Aman Grover", "All-rounder"),
    ("Piyush Bhatia", "Bowler"),
    ("Tarun Mehta", "Bowler"),
    ("Vishal Dagar", "Bowler"),
    ("Jatin Solanki", "Bowler"),
    ("Om Prakash", "Bowler"),
])

TEAM_D = {
    "name": "Kolkata Kings",
    "short": "KOL",
    "players": [
        "Sourav Banerjee",
        "Abhishek Ghosh",
        "Debashish Roy",
        "Rishav Chatterjee",
        "Aniket Das",
        "Sourabh Mondal",
        "Pritam Sarkar",
        "Rana Dutta",
        "Subhajit Pal",
        "Avik Sen",
        "Manoj Tiwary",
    ],
    "bowlers": ["Pritam Sarkar", "Rana Dutta", "Subhajit Pal", "Avik Sen", "Manoj Tiwary"],
}

TEAM_D["roles"] = _roles([
    ("Sourav Banerjee", "Batter"),
    ("Abhishek Ghosh", "Wicketkeeper"),
    ("Debashish Roy", "Batter"),
    ("Rishav Chatterjee", "Batter"),
    ("Aniket Das", "All-rounder"),
    ("Sourabh Mondal", "All-rounder"),
    ("Pritam Sarkar", "Bowler"),
    ("Rana Dutta", "Bowler"),
    ("Subhajit Pal", "Bowler"),
    ("Avik Sen", "Bowler"),
    ("Manoj Tiwary", "Bowler"),
])

TEAMS = {
    t["name"]: t for t in (TEAM_A, TEAM_B, TEAM_C, TEAM_D)
}
TEAM_LIST = [TEAM_A, TEAM_B, TEAM_C, TEAM_D]
ROLE_ORDER = ["Wicketkeeper", "Batter", "All-rounder", "Bowler"]
ROLE_TITLES = {
    "Wicketkeeper": "Wicket Keepers",
    "Batter": "Batters",
    "All-rounder": "All-rounders",
    "Bowler": "Bowlers",
}
VENUE = "Wankhede Stadium, Mumbai"
