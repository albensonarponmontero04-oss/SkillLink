from heap import MaxHeap


def build_skill_table(freelancers):
    table = {}
    for f in freelancers:
        table.setdefault(f["skill"].lower(), []).append(f)
    return table


def match_score(rating, price, budget):
    fit = 1.0 if price <= budget else budget / price
    return 100 * (0.6 * (rating / 5) + 0.4 * fit)


def find_top_matches(skill_table, skill, budget, k=3):
    heap = MaxHeap()
    for f in skill_table.get(skill.lower(), []):
        heap.insert(match_score(f["rating"], f["price"], budget), f)
    out = []
    while len(out) < k and len(heap):
        out.append(heap.extract_max())
    return out

def browse(listings, skill_table, query="", skill=None, max_price=None, min_rating=0.0):
    """Browse/filter freelancers. With a skill filter the hash table jumps straight to that
    skill's list (O(1)); results are ranked by rating using the same max-heap."""
    pool = skill_table.get(skill.lower(), []) if skill else listings
    heap = MaxHeap()
    q = (query or "").strip().lower()
    for f in pool:
        if q and q not in f["name"].lower():
            continue
        if max_price is not None and f["price"] > max_price:
            continue
        if f["rating"] < min_rating:
            continue
        heap.insert(f["rating"], f)
    out = []
    while len(heap):
        out.append(heap.extract_max()[1])
    return out