from __future__ import annotations

from math import asin, cos, radians, sin, sqrt
from typing import Any


INTEREST_KEYWORDS: dict[str, set[str]] = {
    "culture": {"culture", "museum", "history", "temple", "shrines", "heritage", "art"},
    "food": {"food", "ramen", "sushi", "market", "street food", "dining", "culinary"},
    "anime": {"anime", "manga", "gaming", "otaku", "akihabara", "pokemon"},
    "nature": {"nature", "garden", "park", "lake", "mountain", "forest"},
    "nightlife": {"nightlife", "bar", "club", "late-night", "party"},
    "shopping": {"shopping", "mall", "boutique", "market", "district"},
    "romance": {"romance", "romantic", "sunset", "couple", "honeymoon"},
    "family": {"family", "kids", "theme park", "aquarium", "zoo"},
    "adventure": {"adventure", "hike", "trek", "ski", "rafting", "surf"},
    "wellness": {"spa", "onsen", "wellness", "retreat", "relaxation"},
}

BUDGET_COMPATIBILITY: dict[str, dict[str, float]] = {
    "budget": {"budget": 1.0, "comfort": 0.7, "luxury": 0.35},
    "comfort": {"budget": 0.7, "comfort": 1.0, "luxury": 0.8},
    "luxury": {"budget": 0.2, "comfort": 0.75, "luxury": 1.0},
}


def build_destination_plan(
    candidates: list[dict[str, Any]],
    trip_context: dict[str, Any],
    vibe_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    vibe_profile = vibe_profile or {}
    if not candidates:
        return {
            "recommendations": [],
            "selected_cities": [],
            "route_order": [],
            "city_day_plan": [],
            "flight_hub_city": None,
            "flight_destination": trip_context.get("destination"),
            "routing_summary": "",
            "smart_suggestions": [],
            "smart_routing_hints": [],
            "max_cities": 0,
            "max_cities_reason": "No candidate cities were available.",
            "chat_response": "I couldn't find destination options yet. Try a broader region or different country.",
        }

    scored = [_score_city(city, trip_context, vibe_profile, candidates) for city in candidates]
    scored.sort(key=lambda city: (city["score"], city["interest_score"], city["airport_score"]), reverse=True)

    num_days = max(int(trip_context.get("num_days") or 0), 1)
    max_cities = _city_limit(num_days)
    selected = scored[:max_cities]
    selected_names = [city["name"] for city in selected]

    adjacency = _build_adjacency(selected)
    shortest = _floyd_warshall(adjacency)
    flight_hub = _choose_flight_hub(selected)
    route_order = _route_order(selected, shortest, flight_hub)
    allocation = _allocate_days(route_order, selected, num_days)
    day_plan = [city for city in route_order for _ in range(allocation.get(city, 0))]

    route_position = {city: idx for idx, city in enumerate(route_order)}
    recommendations = []
    for idx, city in enumerate(scored, start=1):
        city_name = city["name"]
        is_top_pick = city_name in selected_names
        recommended_days = allocation.get(city_name, 0)
        route_score = 1.0 - (route_position.get(city_name, len(route_order)) / max(len(route_order), 1))
        transfer_cost = 0.0
        if city_name in route_position and route_position[city_name] > 0:
            prev_city = route_order[route_position[city_name] - 1]
            prev_idx = selected_names.index(prev_city)
            city_idx = selected_names.index(city_name)
            transfer_cost = round(shortest[prev_idx][city_idx], 3)

        recommendations.append(
            {
                "index": idx,
                "city_name": city_name,
                "suitability_score": round(city["score"], 3),
                "is_top_pick": is_top_pick,
                "recommendation_reason": _recommendation_reason(city, is_top_pick),
                "tag": _city_tag(city, trip_context),
                "detailed_description": city.get("description", "") or f"{city_name} aligns well with the travel brief.",
                "tips": _city_tip(city),
                "recommended_days": recommended_days,
                "interest_score": round(city["interest_score"], 3),
                "route_score": round(route_score, 3),
                "airport_score": round(city["airport_score"], 3),
                "popularity_score": round(city["popularity_score"], 3),
                "estimated_transfer_cost": transfer_cost,
            }
        )

    routing_summary = _routing_summary(trip_context.get("source"), route_order)
    suggestions = _smart_suggestions(route_order, flight_hub, allocation)
    hints = [
        f"Top cities by score: {', '.join(selected_names)}",
        f"Recommended order: {' -> '.join(route_order)}" if route_order else "Recommended order unavailable",
        f"Use {flight_hub} as the entry flight hub." if flight_hub else "No airport hub identified.",
    ]
    chat_response = _destination_chat_response(route_order, allocation, flight_hub)

    return {
        "recommendations": recommendations,
        "selected_cities": route_order,
        "route_order": route_order,
        "city_day_plan": day_plan[:num_days],
        "flight_hub_city": flight_hub,
        "flight_destination": flight_hub or (route_order[0] if route_order else trip_context.get("destination")),
        "routing_summary": routing_summary,
        "smart_suggestions": suggestions,
        "smart_routing_hints": hints,
        "max_cities": max_cities,
        "max_cities_reason": f"{num_days} trip days support {max_cities} cities without over-packing the route.",
        "chat_response": chat_response,
    }


def _score_city(
    city: dict[str, Any],
    trip_context: dict[str, Any],
    vibe_profile: dict[str, Any],
    population: list[dict[str, Any]],
) -> dict[str, Any]:
    city_copy = dict(city)
    interest_score = _interest_score(city_copy, trip_context.get("interests", []), vibe_profile)
    popularity_score = _popularity_score(city_copy.get("popularity_rank"), population)
    airport_score = 1.0 if city_copy.get("has_airport") else 0.65
    budget_score = _budget_score(trip_context.get("budget_level"), city_copy.get("budget_level"))
    group_score = _group_score(city_copy, trip_context)
    occasion_score = _occasion_score(city_copy, trip_context)
    score = (
        interest_score * 0.45
        + popularity_score * 0.15
        + airport_score * 0.1
        + budget_score * 0.1
        + group_score * 0.1
        + occasion_score * 0.1
    )
    city_copy["interest_score"] = interest_score
    city_copy["popularity_score"] = popularity_score
    city_copy["airport_score"] = airport_score
    city_copy["score"] = score
    return city_copy


def _interest_score(city: dict[str, Any], interests: list[str], vibe_profile: dict[str, Any]) -> float:
    text_parts = [
        city.get("name", ""),
        city.get("description", ""),
        " ".join(city.get("key_highlights", [])),
        " ".join(city.get("themes", [])),
    ]
    city_text = " ".join(text_parts).lower()
    all_interests = list(dict.fromkeys((interests or []) + vibe_profile.get("interests", [])))
    if not all_interests:
        return 0.55

    scores = []
    for interest in all_interests:
        interest_tokens = INTEREST_KEYWORDS.get(interest.lower(), {interest.lower()})
        matches = sum(1 for token in interest_tokens if token in city_text)
        scores.append(min(matches / max(len(interest_tokens) / 2, 1), 1.0))

    return max(0.2, sum(scores) / len(scores))


def _budget_score(requested: str | None, city_budget: str | None) -> float:
    if not requested or not city_budget:
        return 0.7
    return BUDGET_COMPATIBILITY.get(requested, {}).get(city_budget, 0.6)


def _group_score(city: dict[str, Any], trip_context: dict[str, Any]) -> float:
    score = 0.6
    trip_type = (trip_context.get("trip_type") or "").lower()
    highlights = " ".join(city.get("key_highlights", [])).lower()
    description = city.get("description", "").lower()
    if trip_type == "family":
        if "family" in description or any(word in highlights for word in ("park", "aquarium", "museum")):
            score += 0.25
        if trip_context.get("kids"):
            score += 0.1
    if trip_type == "couple" and any(word in description for word in ("romantic", "garden", "sunset", "heritage")):
        score += 0.2
    if trip_context.get("elders"):
        score += 0.1 if city.get("has_airport") else -0.1
    return min(max(score, 0.2), 1.0)


def _occasion_score(city: dict[str, Any], trip_context: dict[str, Any]) -> float:
    occasion = (trip_context.get("occasion") or "").lower()
    description = city.get("description", "").lower()
    if not occasion:
        return 0.65
    if occasion in {"honeymoon", "anniversary"}:
        return 0.95 if any(word in description for word in ("romantic", "temple", "garden", "boutique")) else 0.7
    if occasion in {"vacation", "holiday"}:
        return 0.8
    return 0.65


def _popularity_score(rank: Any, population: list[dict[str, Any]]) -> float:
    try:
        numeric_rank = int(rank or len(population))
    except (TypeError, ValueError):
        numeric_rank = len(population)
    limit = max(len(population), numeric_rank, 1)
    return max(0.2, 1 - ((numeric_rank - 1) / limit))


def _city_limit(num_days: int) -> int:
    if num_days <= 4:
        return 1
    if num_days <= 7:
        return 2
    if num_days <= 10:
        return 3
    return 4


def _choose_flight_hub(selected: list[dict[str, Any]]) -> str | None:
    if not selected:
        return None
    ranked = sorted(
        selected,
        key=lambda city: (city.get("has_airport", False), city.get("score", 0.0), city.get("popularity_score", 0.0)),
        reverse=True,
    )
    return ranked[0]["name"]


def _build_adjacency(cities: list[dict[str, Any]]) -> list[list[float]]:
    size = len(cities)
    graph = [[0.0 if i == j else float("inf") for j in range(size)] for i in range(size)]
    for i, source in enumerate(cities):
        for j, target in enumerate(cities):
            if i == j:
                continue
            graph[i][j] = _transfer_cost(source, target)
    return graph


def _transfer_cost(source: dict[str, Any], target: dict[str, Any]) -> float:
    has_source_airport = bool(source.get("has_airport"))
    has_target_airport = bool(target.get("has_airport"))
    distance_cost = _distance_cost(source, target)
    if distance_cost is None:
        base = 2.5
    else:
        base = max(distance_cost / 550.0, 0.4)

    if has_source_airport and has_target_airport:
        multiplier = 0.9
    elif has_source_airport or has_target_airport:
        multiplier = 1.1
    else:
        multiplier = 1.8

    popularity_delta = abs((source.get("popularity_rank") or 5) - (target.get("popularity_rank") or 5)) * 0.05
    return round(base * multiplier + popularity_delta, 3)


def _distance_cost(source: dict[str, Any], target: dict[str, Any]) -> float | None:
    source_lat = source.get("latitude")
    source_lon = source.get("longitude")
    target_lat = target.get("latitude")
    target_lon = target.get("longitude")
    if None in (source_lat, source_lon, target_lat, target_lon):
        return None
    return _haversine(float(source_lat), float(source_lon), float(target_lat), float(target_lon))


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * radius_km * asin(sqrt(a))


def _floyd_warshall(graph: list[list[float]]) -> list[list[float]]:
    dist = [row[:] for row in graph]
    size = len(dist)
    for k in range(size):
        for i in range(size):
            for j in range(size):
                if dist[i][k] + dist[k][j] < dist[i][j]:
                    dist[i][j] = round(dist[i][k] + dist[k][j], 3)
    return dist


def _route_order(selected: list[dict[str, Any]], shortest: list[list[float]], flight_hub: str | None) -> list[str]:
    if not selected:
        return []
    name_to_idx = {city["name"]: idx for idx, city in enumerate(selected)}
    current = flight_hub if flight_hub in name_to_idx else selected[0]["name"]
    unvisited = set(name_to_idx)
    order = []
    while unvisited:
        order.append(current)
        unvisited.remove(current)
        if not unvisited:
            break
        current_idx = name_to_idx[current]
        current = min(
            unvisited,
            key=lambda name: (
                shortest[current_idx][name_to_idx[name]],
                -selected[name_to_idx[name]].get("score", 0.0),
            ),
        )
    return order


def _allocate_days(route_order: list[str], selected: list[dict[str, Any]], num_days: int) -> dict[str, int]:
    if not route_order:
        return {}
    city_map = {city["name"]: city for city in selected}
    allocation = {city: 1 for city in route_order[: min(num_days, len(route_order))]}
    remaining = num_days - sum(allocation.values())
    while remaining > 0:
        city = max(
            route_order,
            key=lambda name: (
                city_map[name].get("score", 0.0) - (allocation.get(name, 0) / max(city_map[name].get("ideal_nights", 1), 1)),
                city_map[name].get("interest_score", 0.0),
            ),
        )
        allocation[city] = allocation.get(city, 0) + 1
        remaining -= 1
    for city in route_order:
        allocation.setdefault(city, 0)
    return allocation


def _recommendation_reason(city: dict[str, Any], is_top_pick: bool) -> str:
    prefix = "AI TOP PICK — " if is_top_pick else ""
    reasons = []
    if city.get("interest_score", 0.0) >= 0.75:
        reasons.append("strong interest match")
    if city.get("has_airport"):
        reasons.append("easy flight access")
    if city.get("popularity_score", 0.0) >= 0.8:
        reasons.append("high-confidence classic choice")
    if not reasons:
        reasons.append("good overall fit")
    return prefix + ", ".join(reasons).capitalize() + "."


def _city_tag(city: dict[str, Any], trip_context: dict[str, Any]) -> str:
    if city.get("interest_score", 0.0) >= 0.8:
        return "Interest Match"
    if trip_context.get("occasion") in {"honeymoon", "anniversary"}:
        return "Romantic Pick"
    if city.get("has_airport"):
        return "Easy Entry Hub"
    return "Balanced Choice"


def _city_tip(city: dict[str, Any]) -> str:
    if city.get("has_airport"):
        return f"Use {city['name']} as a transfer-friendly stop to reduce backtracking."
    return f"Pair {city['name']} with a nearby airport city to simplify transfers."


def _routing_summary(source: str | None, route_order: list[str]) -> str:
    if not route_order:
        return ""
    if source:
        return f"Fly from {source} into {route_order[0]}, then continue via {' -> '.join(route_order[1:])}." if len(route_order) > 1 else f"Fly from {source} into {route_order[0]}."
    return "Recommended route: " + " -> ".join(route_order)


def _smart_suggestions(route_order: list[str], flight_hub: str | None, allocation: dict[str, int]) -> list[str]:
    suggestions: list[str] = []
    if flight_hub:
        suggestions.append(f"Fly into {flight_hub}")
    if route_order:
        suggestions.append(f"Start in {route_order[0]}")
    if len(route_order) > 1:
        suggestions.append(f"Then {route_order[1]}")
    if allocation:
        busiest = max(allocation, key=allocation.get)
        suggestions.append(f"More days in {busiest}")
    return list(dict.fromkeys(suggestions))[:4]


def _destination_chat_response(route_order: list[str], allocation: dict[str, int], flight_hub: str | None) -> str:
    if not route_order:
        return "I couldn't shape a route yet. Try broadening the destination or adding interests."
    parts = [f"I'd start with {route_order[0]}"]
    if len(route_order) > 1:
        parts.append("then move through " + " -> ".join(route_order[1:]))
    day_summary = ", ".join(f"{city} {days}d" for city, days in allocation.items() if days > 0)
    hub_summary = f" {flight_hub} is the best flight entry point." if flight_hub else ""
    return " ".join(parts) + f". The route fits your interests and trip length: {day_summary}.{hub_summary}"
