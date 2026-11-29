"""
Smart Coach & Berth Auto-Allocation Engine.

Features:
- Coach naming: SL -> S1-S4 (72), 3A -> B1-B3 (64), 2A -> A1-A2 (48), 1A -> H1 (24)
- Segment-aware occupancy avoidance
- Senior Citizen (age >= 60) automatic Lower-Berth priority
- Multi-passenger Family Bay Clustering (keeps groups in the same coach & bay when available)
"""

CLASS_CONFIG = {
    "SL": {
        "coach_prefix": "S",
        "num_coaches": 4,
        "berths_per_coach": 72,
        "bay_size": 8,
        "cycle": ["Lower", "Middle", "Upper", "Lower", "Middle", "Upper", "Side Lower", "Side Upper"],
    },
    "3A": {
        "coach_prefix": "B",
        "num_coaches": 3,
        "berths_per_coach": 64,
        "bay_size": 8,
        "cycle": ["Lower", "Middle", "Upper", "Lower", "Middle", "Upper", "Side Lower", "Side Upper"],
    },
    "2A": {
        "coach_prefix": "A",
        "num_coaches": 2,
        "berths_per_coach": 48,
        "bay_size": 6,
        "cycle": ["Lower", "Upper", "Lower", "Upper", "Side Lower", "Side Upper"],
    },
    "1A": {
        "coach_prefix": "H",
        "num_coaches": 1,
        "berths_per_coach": 24,
        "bay_size": 4,
        "cycle": ["Lower", "Upper", "Lower", "Upper"],
    },
}


def get_berth_type(seat_number: int, class_type: str) -> str:
    """Return the berth type (Lower, Middle, Upper, etc.) for a given seat number."""
    config = CLASS_CONFIG.get(class_type, CLASS_CONFIG["SL"])
    idx = (seat_number - 1) % config["bay_size"]
    return config["cycle"][idx]


def allocate_seats(
    class_type: str,
    num_passengers: int,
    booked_count: int = 0,
    occupied_seats: set | None = None,
    preferences: list | None = None,
    ages: list | None = None,
) -> list:
    """
    Smart auto-allocation with Senior Citizen Lower-berth priority and
    multi-passenger Family Bay Clustering.
    """
    config = CLASS_CONFIG.get(class_type, CLASS_CONFIG["SL"])
    occupied = set(occupied_seats) if occupied_seats else set()

    free_berths = []
    for c_idx in range(config["num_coaches"]):
        coach = f"{config['coach_prefix']}{c_idx + 1}"
        for seat_num in range(1, config["berths_per_coach"] + 1):
            if (coach, seat_num) not in occupied:
                bay_id = f"{coach}-{(seat_num - 1) // config['bay_size']}"
                free_berths.append({
                    "coach": coach,
                    "seat_number": seat_num,
                    "berth_type": get_berth_type(seat_num, class_type),
                    "bay_id": bay_id,
                })

    if occupied_seats is None and booked_count > 0:
        free_berths = free_berths[booked_count:]

    raw_prefs = preferences or ["No Preference"] * num_passengers
    pax_ages = ages or [30] * num_passengers

    # Effective preference: Senior citizens (60+) with No Preference auto-prioritize Lower
    effective_prefs = []
    for i in range(num_passengers):
        pref = raw_prefs[i] if i < len(raw_prefs) else "No Preference"
        age = pax_ages[i] if i < len(pax_ages) else 30
        if (not pref or pref == "No Preference") and age >= 60:
            effective_prefs.append("Lower")
        else:
            effective_prefs.append(pref or "No Preference")

    # Find best anchor bay with enough capacity for the whole group (Family Bay Clustering)
    bay_groups = {}
    for idx, b in enumerate(free_berths):
        bay_groups.setdefault(b["bay_id"], []).append(idx)

    preferred_bay = None
    if num_passengers > 1:
        for bay_id, indices in bay_groups.items():
            if len(indices) >= num_passengers:
                preferred_bay = bay_id
                break

    allocations = [None] * num_passengers
    used_indices = set()

    def _pick_berth(desired_type: str | None) -> int | None:
        # 1. Try inside clustered family bay first
        if preferred_bay:
            for idx in bay_groups.get(preferred_bay, []):
                if idx not in used_indices:
                    if desired_type is None or free_berths[idx]["berth_type"] == desired_type:
                        return idx
        # 2. Fallback to anywhere in coach inventory
        for idx, b in enumerate(free_berths):
            if idx not in used_indices:
                if desired_type is None or b["berth_type"] == desired_type:
                    return idx
        return None

    # Pass 1: Seniors & explicit Lower preference first
    order = sorted(
        range(num_passengers),
        key=lambda i: (0 if pax_ages[i] >= 60 else 1, 0 if effective_prefs[i] != "No Preference" else 1),
    )

    for i in order:
        pref = effective_prefs[i]
        if pref != "No Preference":
            chosen = _pick_berth(pref)
            if chosen is not None:
                allocations[i] = free_berths[chosen]
                used_indices.add(chosen)

    # Pass 2: Remaining passengers placed in clustered bay or earliest available
    for i in range(num_passengers):
        if allocations[i] is None:
            chosen = _pick_berth(None)
            if chosen is not None:
                allocations[i] = free_berths[chosen]
                used_indices.add(chosen)
            else:
                fallback_seat = ((booked_count + i) % config["berths_per_coach"]) + 1
                allocations[i] = {
                    "coach": f"{config['coach_prefix']}1",
                    "seat_number": fallback_seat,
                    "berth_type": get_berth_type(fallback_seat, class_type),
                }

    return [
        {"coach": a["coach"], "seat_number": a["seat_number"], "berth_type": a["berth_type"]}
        for a in allocations
    ]
