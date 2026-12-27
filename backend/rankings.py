"""Sample ICC-style player and team rankings.

The rows mirror the shape of the ICC ranking tables (rank, name, country,
points, trend) and are stored locally so the app works without a network
call. Points are sample values for the demo.
"""
from __future__ import annotations

CATEGORIES = ("batting", "bowling", "allrounder", "teams")
FORMATS = {
    "men": ("test", "odi", "t20"),
    "women": ("odi", "t20"),
}

# (name, country, points, trend) -- trend is "up", "down" or "same".
_DATA: dict[str, dict[str, dict[str, list[tuple]]]] = {
    "men": {
        "test": {
            "batting": [
                ("Joe Root", "England", 875, "up"),
                ("Harry Brook", "England", 816, "down"),
                ("Travis Head", "Australia", 803, "up"),
                ("Temba Bavuma", "South Africa", 802, "down"),
                ("Steven Smith", "Australia", 774, "down"),
                ("Rishabh Pant", "India", 735, "same"),
                ("Kane Williamson", "New Zealand", 721, "down"),
                ("Yashasvi Jaiswal", "India", 718, "up"),
                ("Dimuth Karunaratne", "Sri Lanka", 695, "down"),
                ("Daryl Mitchell", "New Zealand", 680, "up"),
            ],
            "bowling": [
                ("Jasprit Bumrah", "India", 904, "up"),
                ("Josh Hazlewood", "Australia", 859, "up"),
                ("Marco Jansen", "South Africa", 851, "up"),
                ("Pat Cummins", "Australia", 842, "down"),
                ("Kagiso Rabada", "South Africa", 830, "down"),
                ("Matt Henry", "New Zealand", 807, "same"),
                ("Ravindra Jadeja", "India", 780, "up"),
                ("Prabath Jayasuriya", "Sri Lanka", 768, "up"),
                ("Tim Southee", "New Zealand", 745, "down"),
                ("Shaheen Afridi", "Pakistan", 730, "up"),
            ],
            "allrounder": [
                ("Ravindra Jadeja", "India", 455, "up"),
                ("Jason Holder", "West Indies", 412, "down"),
                ("Ben Stokes", "England", 398, "up"),
                ("Marco Jansen", "South Africa", 385, "up"),
                ("Chris Woakes", "England", 352, "same"),
                ("Shakib Al Hasan", "Bangladesh", 340, "down"),
                ("Ravichandran Ashwin", "India", 335, "up"),
                ("Mitchell Starc", "Australia", 320, "down"),
                ("Kyle Mayers", "West Indies", 305, "up"),
                ("Axar Patel", "India", 298, "up"),
            ],
            "teams": [
                ("Australia", "Australia", 124, "up"),
                ("India", "India", 117, "down"),
                ("England", "England", 112, "up"),
                ("South Africa", "South Africa", 111, "up"),
                ("New Zealand", "New Zealand", 102, "down"),
                ("Sri Lanka", "Sri Lanka", 97, "same"),
                ("Pakistan", "Pakistan", 92, "down"),
                ("West Indies", "West Indies", 85, "up"),
                ("Bangladesh", "Bangladesh", 78, "down"),
                ("Afghanistan", "Afghanistan", 71, "same"),
            ],
        },
        "odi": {
            "batting": [
                ("Shubman Gill", "India", 796, "up"),
                ("Babar Azam", "Pakistan", 769, "down"),
                ("Rohit Sharma", "India", 762, "up"),
                ("Virat Kohli", "India", 750, "same"),
                ("Heinrich Klaasen", "South Africa", 735, "up"),
                ("Daryl Mitchell", "New Zealand", 721, "down"),
                ("Kane Williamson", "New Zealand", 710, "down"),
                ("Shai Hope", "West Indies", 698, "up"),
                ("KL Rahul", "India", 690, "same"),
                ("Rachin Ravindra", "New Zealand", 685, "up"),
            ],
            "bowling": [
                ("Rashid Khan", "Afghanistan", 726, "up"),
                ("Jasprit Bumrah", "India", 708, "same"),
                ("Shaheen Afridi", "Pakistan", 692, "up"),
                ("Kuldeep Yadav", "India", 685, "down"),
                ("Mitchell Starc", "Australia", 673, "down"),
                ("Josh Hazlewood", "Australia", 665, "up"),
                ("Adil Rashid", "England", 658, "up"),
                ("Keshav Maharaj", "South Africa", 650, "same"),
                ("Trent Boult", "New Zealand", 642, "down"),
                ("Mohammed Siraj", "India", 635, "up"),
            ],
            "allrounder": [
                ("Ravindra Jadeja", "India", 430, "up"),
                ("Mohammad Nabi", "Afghanistan", 405, "down"),
                ("Sikandar Raza", "Zimbabwe", 390, "up"),
                ("Rachin Ravindra", "New Zealand", 378, "up"),
                ("Mitchell Santner", "New Zealand", 365, "same"),
                ("Ben Stokes", "England", 352, "down"),
                ("Marco Jansen", "South Africa", 345, "up"),
                ("Shakib Al Hasan", "Bangladesh", 330, "down"),
                ("Chris Woakes", "England", 318, "same"),
                ("Glenn Phillips", "New Zealand", 305, "up"),
            ],
            "teams": [
                ("India", "India", 122, "up"),
                ("Australia", "Australia", 118, "down"),
                ("South Africa", "South Africa", 112, "up"),
                ("New Zealand", "New Zealand", 108, "up"),
                ("Pakistan", "Pakistan", 105, "down"),
                ("Sri Lanka", "Sri Lanka", 98, "up"),
                ("England", "England", 95, "down"),
                ("Afghanistan", "Afghanistan", 92, "same"),
                ("Bangladesh", "Bangladesh", 88, "down"),
                ("West Indies", "West Indies", 80, "up"),
            ],
        },
        "t20": {
            "batting": [
                ("Suryakumar Yadav", "India", 861, "up"),
                ("Phil Salt", "England", 802, "up"),
                ("Travis Head", "Australia", 795, "down"),
                ("Abhishek Sharma", "India", 788, "up"),
                ("Babar Azam", "Pakistan", 764, "down"),
                ("Tilak Varma", "India", 755, "up"),
                ("Heinrich Klaasen", "South Africa", 748, "down"),
                ("Nicholas Pooran", "West Indies", 740, "up"),
                ("Jos Buttler", "England", 732, "same"),
                ("Mitchell Marsh", "Australia", 725, "down"),
            ],
            "bowling": [
                ("Adil Rashid", "England", 742, "up"),
                ("Wanindu Hasaranga", "Sri Lanka", 728, "down"),
                ("Rashid Khan", "Afghanistan", 715, "up"),
                ("Jasprit Bumrah", "India", 708, "same"),
                ("Arshdeep Singh", "India", 695, "up"),
                ("Shaheen Afridi", "Pakistan", 682, "down"),
                ("Josh Hazlewood", "Australia", 670, "up"),
                ("Maheesh Theekshana", "Sri Lanka", 660, "same"),
                ("Kuldeep Yadav", "India", 652, "up"),
                ("Adam Zampa", "Australia", 645, "down"),
            ],
            "allrounder": [
                ("Wanindu Hasaranga", "Sri Lanka", 420, "up"),
                ("Hardik Pandya", "India", 402, "down"),
                ("Mohammad Nabi", "Afghanistan", 388, "up"),
                ("Sikandar Raza", "Zimbabwe", 375, "up"),
                ("Marcus Stoinis", "Australia", 362, "same"),
                ("Liam Livingstone", "England", 350, "down"),
                ("Mitchell Santner", "New Zealand", 342, "up"),
                ("Shakib Al Hasan", "Bangladesh", 332, "down"),
                ("Dipendra Singh Airee", "Nepal", 325, "up"),
                ("Roston Chase", "West Indies", 312, "same"),
            ],
            "teams": [
                ("India", "India", 268, "up"),
                ("Australia", "Australia", 258, "down"),
                ("England", "England", 252, "up"),
                ("New Zealand", "New Zealand", 245, "same"),
                ("South Africa", "South Africa", 240, "up"),
                ("West Indies", "West Indies", 235, "down"),
                ("Pakistan", "Pakistan", 230, "up"),
                ("Sri Lanka", "Sri Lanka", 222, "down"),
                ("Afghanistan", "Afghanistan", 215, "up"),
                ("Bangladesh", "Bangladesh", 205, "down"),
            ],
        },
    },
    "women": {
        "odi": {
            "batting": [
                ("Smriti Mandhana", "India", 761, "up"),
                ("Laura Wolvaardt", "South Africa", 747, "down"),
                ("Phoebe Litchfield", "Australia", 742, "up"),
                ("Hayley Matthews", "West Indies", 710, "down"),
                ("Maddy Green", "New Zealand", 709, "up"),
                ("Ellyse Perry", "Australia", 695, "same"),
                ("Shafali Verma", "India", 682, "up"),
                ("Nat Sciver-Brunt", "England", 675, "down"),
                ("Beth Mooney", "Australia", 665, "up"),
                ("Harmanpreet Kaur", "India", 658, "down"),
            ],
            "bowling": [
                ("Shabnim Ismail", "South Africa", 748, "up"),
                ("Megan Schutt", "Australia", 735, "down"),
                ("Renuka Singh", "India", 722, "up"),
                ("Sadia Iqbal", "Pakistan", 712, "up"),
                ("Sophie Ecclestone", "England", 705, "same"),
                ("Deepti Sharma", "India", 695, "up"),
                ("Ashleigh Gardner", "Australia", 685, "down"),
                ("Ayabonga Khaka", "South Africa", 672, "up"),
                ("Amelia Kerr", "New Zealand", 665, "down"),
                ("Nashra Sandhu", "Pakistan", 652, "up"),
            ],
            "allrounder": [
                ("Hayley Matthews", "West Indies", 425, "up"),
                ("Ashleigh Gardner", "Australia", 410, "down"),
                ("Deepti Sharma", "India", 398, "up"),
                ("Amelia Kerr", "New Zealand", 385, "up"),
                ("Nat Sciver-Brunt", "England", 372, "same"),
                ("Ellyse Perry", "Australia", 360, "down"),
                ("Marizanne Kapp", "South Africa", 348, "up"),
                ("Sophie Devine", "New Zealand", 335, "down"),
                ("Chamari Athapaththu", "Sri Lanka", 322, "up"),
                ("Alana King", "Australia", 310, "same"),
            ],
            "teams": [
                ("Australia", "Australia", 132, "up"),
                ("India", "India", 122, "down"),
                ("England", "England", 118, "up"),
                ("South Africa", "South Africa", 112, "same"),
                ("New Zealand", "New Zealand", 104, "down"),
                ("West Indies", "West Indies", 98, "up"),
                ("Sri Lanka", "Sri Lanka", 92, "down"),
                ("Pakistan", "Pakistan", 88, "up"),
                ("Bangladesh", "Bangladesh", 80, "same"),
                ("Ireland", "Ireland", 72, "down"),
            ],
        },
        "t20": {
            "batting": [
                ("Beth Mooney", "Australia", 798, "up"),
                ("Smriti Mandhana", "India", 765, "down"),
                ("Shafali Verma", "India", 752, "up"),
                ("Tahlia McGrath", "Australia", 741, "same"),
                ("Harmanpreet Kaur", "India", 730, "down"),
                ("Laura Wolvaardt", "South Africa", 718, "up"),
                ("Nat Sciver-Brunt", "England", 708, "down"),
                ("Hayley Matthews", "West Indies", 698, "up"),
                ("Suzie Bates", "New Zealand", 685, "down"),
                ("Jemimah Rodrigues", "India", 672, "up"),
            ],
            "bowling": [
                ("Sophie Ecclestone", "England", 768, "up"),
                ("Deepti Sharma", "India", 742, "up"),
                ("Megan Schutt", "Australia", 728, "down"),
                ("Renuka Singh", "India", 715, "same"),
                ("Sadia Iqbal", "Pakistan", 705, "up"),
                ("Ashleigh Gardner", "Australia", 695, "down"),
                ("Sarah Glenn", "England", 682, "up"),
                ("Amelia Kerr", "New Zealand", 672, "down"),
                ("Nonkululeko Mlaba", "South Africa", 660, "up"),
                ("Alana King", "Australia", 650, "same"),
            ],
            "allrounder": [
                ("Ashleigh Gardner", "Australia", 432, "up"),
                ("Hayley Matthews", "West Indies", 418, "down"),
                ("Deepti Sharma", "India", 405, "up"),
                ("Amelia Kerr", "New Zealand", 392, "up"),
                ("Nat Sciver-Brunt", "England", 378, "same"),
                ("Sophie Devine", "New Zealand", 362, "down"),
                ("Ellyse Perry", "Australia", 350, "up"),
                ("Marizanne Kapp", "South Africa", 338, "down"),
                ("Chamari Athapaththu", "Sri Lanka", 325, "same"),
                ("Annabel Sutherland", "Australia", 312, "up"),
            ],
            "teams": [
                ("Australia", "Australia", 285, "up"),
                ("India", "India", 272, "down"),
                ("England", "England", 265, "up"),
                ("New Zealand", "New Zealand", 248, "same"),
                ("South Africa", "South Africa", 242, "up"),
                ("West Indies", "West Indies", 232, "down"),
                ("Sri Lanka", "Sri Lanka", 220, "up"),
                ("Pakistan", "Pakistan", 212, "down"),
                ("Bangladesh", "Bangladesh", 198, "up"),
                ("Ireland", "Ireland", 185, "down"),
            ],
        },
    },
}


def _table(rows: list[tuple]) -> list[dict]:
    return [
        {"rank": i + 1, "name": name, "country": country, "points": points, "trend": trend}
        for i, (name, country, points, trend) in enumerate(rows)
    ]


def rankings_payload() -> dict:
    boards = {}
    for gender, formats in _DATA.items():
        boards[gender] = {
            fmt: {cat: _table(rows) for cat, rows in cats.items()}
            for fmt, cats in formats.items()
        }
    return {
        "source": "ICC style sample rankings",
        "categories": list(CATEGORIES),
        "formats": {g: list(f) for g, f in FORMATS.items()},
        "boards": boards,
    }
