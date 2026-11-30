from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Iterable

_FALLBACK_BRANDS = [
    "D.Super 12",
    "D.Super Kretek 12",
    "MLD Fresh Cola 16",
    "D.76 Apel 12",
    "D.76 Apel Royal 12",
    "Djarum 76 Aksara 12",
    "Black Matcha K12",
    "Black Matcha Siro 16",
    "Black Matcha Kuro 16",
    "Forte Fuji Apple 20",
    "Forte Hokkaido Melon 20",
    "LA Lights 16",
    "LA Ice 16",
    "LA Ice Purple Boost 16",
    "LA Ice Mangoboost 16",
    "LA Bold 16",
    "LA Bold 20",
]

_FALLBACK_VEHICLES = ["L 1234 ABC"]
_FALLBACK_SPGS = ["Nanda"]

_EVENT_KEYWORDS = (
    "event",
    "bazaar",
    "bazar",
    "pameran",
    "expo",
    "promosi",
    "promo",
    "special",
    "spesial",
    "gathering",
    "konser",
    "festival",
)


def _normalize_space(text: object) -> str:
    return " ".join(str(text or "").strip().split())


def is_event_team(team_name: str | None) -> bool:
    """Mendeteksi apakah nama tim merujuk pada tim event atau promosi khusus."""
    cleaned = _normalize_space(team_name).casefold()
    if not cleaned or cleaned in {"-", "nan", "none"}:
        return False
    tokens = set(re.findall(r"[a-z0-9]+", cleaned))
    return any(kw in cleaned or kw in tokens for kw in _EVENT_KEYWORDS)


def match_brands_by_team_name(
    team_name: str | None,
    available_brands: Iterable[str] | None = None,
) -> list[str]:
    """Mencocokkan merek rokok berdasarkan kata kunci pada nama tim."""
    brands = [
        _normalize_space(b)
        for b in (available_brands if available_brands is not None else _FALLBACK_BRANDS)
        if _normalize_space(b)
    ]
    if not brands:
        return []

    team_clean = _normalize_space(team_name).casefold()
    if not team_clean or team_clean in {"-", "nan", "none"}:
        return []

    direct = [
        b
        for b in brands
        if b.casefold() in team_clean or team_clean in b.casefold()
    ]
    if direct:
        return direct

    team_tokens = {
        tok
        for tok in re.findall(r"[a-z0-9]+", team_clean)
        if len(tok) >= 2 and tok not in {"team", "tim", "spg", "reguler", "regular", "event", "area"}
    }
    if not team_tokens:
        return []

    matched = []
    for brand in brands:
        brand_low = brand.casefold()
        brand_tokens = set(re.findall(r"[a-z0-9]+", brand_low))
        if team_tokens & brand_tokens:
            matched.append(brand)

    return matched


def resolve_team_allowed_brands(
    team_name: str | None = None,
    all_brands: Iterable[str] | None = None,
    team_brands_map: dict | None = None,
    team_names_map: dict | None = None,
    prefer_keyword_match: bool = True,
    *,
    available_brands: Iterable[str] | None = None,
) -> list[str]:
    """Menentukan daftar merek rokok yang diizinkan untuk tim tertentu."""
    source_brands = all_brands if all_brands is not None else available_brands
    brands = [
        _normalize_space(b)
        for b in (source_brands if source_brands is not None else _FALLBACK_BRANDS)
        if _normalize_space(b)
    ]
    if not brands:
        return []

    team_clean = _normalize_space(team_name)
    if not team_clean or team_clean.casefold() in {"-", "nan", "none"}:
        return brands

    names_map = team_names_map if isinstance(team_names_map, dict) else {}
    brands_map = team_brands_map if isinstance(team_brands_map, dict) else {}

    candidate_keys: list[str] = [team_clean]
    for slot_key, mapped_val in names_map.items():
        slot_str = _normalize_space(slot_key)
        val_str = _normalize_space(mapped_val)
        if val_str and val_str.casefold() == team_clean.casefold():
            candidate_keys.append(slot_str)
        if slot_str and slot_str.casefold() == team_clean.casefold():
            candidate_keys.append(val_str)

    brand_lookup = {b.casefold(): b for b in brands}

    for key in candidate_keys:
        if not key:
            continue
        raw_mapped = None
        if key in brands_map:
            raw_mapped = brands_map[key]
        else:
            for map_k, map_v in brands_map.items():
                if _normalize_space(map_k).casefold() == key.casefold():
                    raw_mapped = map_v
                    break

        if isinstance(raw_mapped, (list, tuple, set)) and raw_mapped:
            allowed: list[str] = []
            seen: set[str] = set()
            for item in raw_mapped:
                item_clean = _normalize_space(item)
                canonical = brand_lookup.get(item_clean.casefold(), item_clean)
                if canonical and canonical.casefold() not in seen:
                    seen.add(canonical.casefold())
                    allowed.append(canonical)
            if allowed:
                return allowed

    if prefer_keyword_match:
        matched = match_brands_by_team_name(team_clean, brands)
        if matched:
            return matched

    return brands


def sync_masters_from_schedule_upload(
    uploaded_team_names: list[str],
    uploaded_vehicles: dict | None = None,
    uploaded_spgs: list[str] | None = None,
    team_names_file: str = "master_nama_team.json",
    team_brands_file: str = "master_team_brand.json",
    vehicles_file: str = "master_plat_kendaraan.json",
    brands_file: str = "master_brand_rokok.json",
    spg_file: str = "master_nama_spg.json",
) -> tuple[bool, dict]:
    """Menyinkronkan data master tim, brand, kendaraan, dan SPG dari hasil upload jadwal."""
    try:
        def _load_json_local(path: str, default):
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    raw = f.read().strip()
                    if raw:
                        return json.loads(raw)
            return default

        def _save_json_local(path: str, payload) -> None:
            parent = Path(path).resolve().parent
            parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)

        existing_names = _load_json_local(team_names_file, {})
        if not isinstance(existing_names, dict):
            existing_names = {}
        existing_values_cf = {
            _normalize_space(v).casefold()
            for v in existing_names.values()
            if _normalize_space(v)
        }
        for idx, t_name in enumerate(uploaded_team_names or [], start=1):
            t_clean = _normalize_space(t_name)
            if t_clean and t_clean.casefold() not in existing_values_cf:
                slot = f"Team SPG {idx}"
                while slot in existing_names:
                    idx += 1
                    slot = f"Team SPG {idx}"
                existing_names[slot] = t_clean
                existing_values_cf.add(t_clean.casefold())
        _save_json_local(team_names_file, existing_names)

        existing_brands = _load_json_local(brands_file, _FALLBACK_BRANDS)
        if not isinstance(existing_brands, list) or not existing_brands:
            existing_brands = list(_FALLBACK_BRANDS)
        existing_team_brands = _load_json_local(team_brands_file, {})
        if not isinstance(existing_team_brands, dict):
            existing_team_brands = {}
        for t_name in uploaded_team_names or []:
            t_clean = _normalize_space(t_name)
            if t_clean and t_clean not in existing_team_brands:
                existing_team_brands[t_clean] = resolve_team_allowed_brands(
                    team_name=t_clean,
                    all_brands=existing_brands,
                    team_brands_map=existing_team_brands,
                    team_names_map=existing_names,
                    prefer_keyword_match=True,
                )
        _save_json_local(team_brands_file, existing_team_brands)

        existing_vehicles = _load_json_local(vehicles_file, _FALLBACK_VEHICLES)
        if isinstance(existing_vehicles, dict):
            existing_vehicles = list(existing_vehicles.values())
        if not isinstance(existing_vehicles, list):
            existing_vehicles = list(_FALLBACK_VEHICLES)
        seen_veh = {_normalize_space(v).casefold() for v in existing_vehicles if _normalize_space(v)}
        added_vehicles = []
        for _, veh in (uploaded_vehicles or {}).items():
            v_clean = _normalize_space(veh)
            if (
                v_clean
                and v_clean.casefold() not in {"-", "nan", "none"}
                and v_clean.casefold() not in seen_veh
            ):
                existing_vehicles.append(v_clean)
                seen_veh.add(v_clean.casefold())
                added_vehicles.append(v_clean)
        _save_json_local(vehicles_file, existing_vehicles)

        existing_spgs = _load_json_local(spg_file, _FALLBACK_SPGS)
        if not isinstance(existing_spgs, list):
            existing_spgs = list(_FALLBACK_SPGS)
        seen_spg = {_normalize_space(s).casefold() for s in existing_spgs if _normalize_space(s)}
        added_spgs = []
        for spg in uploaded_spgs or []:
            s_clean = _normalize_space(spg)
            if (
                s_clean
                and s_clean.casefold() not in {"-", "nan", "none"}
                and s_clean.casefold() not in seen_spg
            ):
                existing_spgs.append(s_clean)
                seen_spg.add(s_clean.casefold())
                added_spgs.append(s_clean)
        _save_json_local(spg_file, existing_spgs)

        return True, {"added_vehicles": added_vehicles, "added_spgs": added_spgs}
    except Exception as exc:
        return False, {"error": str(exc)}
