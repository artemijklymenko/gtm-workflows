"""Invented company names, built from word lists. Any match with a real company is chance."""

FIRST_WORDS = [
    "Alder", "Ashgrove", "Bellwether", "Birchfield", "Brackenridge", "Brightwell", "Cairnholt", "Cobalt",
    "Copperfield", "Dunmore", "Eastvale", "Elmstead", "Eskdale", "Fallowmere", "Farrowdale", "Fernhill",
    "Garnet", "Glenmoor", "Greywater", "Halcyon", "Harbor", "Hazelwick", "Heronsgate", "Ironbridge",
    "Juniper", "Kestrel", "Kingsmead", "Larchmoor", "Linden", "Lockwood", "Marlow", "Maplecross",
    "Merrow", "Millbrook", "Northfold", "Oakhurst", "Orchard", "Otterburn", "Pendle", "Pinecrest",
    "Quillgate", "Raventhorpe", "Redwater", "Ridgeway", "Rowanbank", "Saltmarsh", "Sandford", "Silverlake",
    "Stonebrook", "Summerfield", "Tallow", "Thornbury", "Tidewell", "Umber", "Valewood", "Wexcombe",
    "Whitlock", "Willowmere", "Windrush", "Yarrow", "Zephyr", "Ambergate", "Blackthorn", "Clearwell",
    "Drummond", "Everley", "Foxhollow", "Gresham", "Hollin", "Inglenook", "Kelderby", "Lowmoor",
]

MIDDLE_WORDS = ["Line", "Point", "Gate", "Cross", "Bay", "Ridge", "Vale", "Works", "Reach", "Quay", "Yard", "Bridge"]

SUFFIXES = {
    "Logistics": ["Logistics", "Freight", "Haulage", "Transport", "Distribution", "Cargo", "Courier"],
    "Field Services": ["Field Services", "Technical Services", "Maintenance", "Installations", "Engineering Services"],
    "Retail": ["Retail", "Stores", "Market", "Grocers", "Home & Garden"],
    "Healthcare": ["Home Care", "Health Services", "Clinics", "Care Group", "Medical Transport"],
}

INDUSTRIES = {
    "Logistics": ["Freight and Transport", "Warehousing and Distribution", "Last-mile Delivery", "Courier Services"],
    "Field Services": ["HVAC and Building Services", "Electrical Contracting", "Facilities Maintenance",
                       "Telecom Installation", "Utilities Maintenance"],
    "Retail": ["Grocery Retail", "DIY and Home Improvement", "Fashion Retail", "Consumer Electronics Retail"],
    "Healthcare": ["Home Care", "Private Clinics", "Diagnostic Labs", "Medical Transport"],
}


def make_company_name(rng, vertical, taken):
    """Return a name not in `taken` (a dict used as an ordered set) and record it."""
    for _ in range(1000):
        words = [rng.choice(FIRST_WORDS)]
        if rng.random() < 0.5:
            words.append(rng.choice(MIDDLE_WORDS))
        words.append(rng.choice(SUFFIXES[vertical]))
        name = " ".join(words)
        if name not in taken:
            taken[name] = True
            return name
    raise RuntimeError("ran out of unique company names")
