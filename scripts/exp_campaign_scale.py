"""Add the two campaigns of the scalability study: C20scatter and C30scatter.

C20scatter has 20 parcels of 16-36 ha scattered over about 24 x 24 km and is
planned for one working day, like C15scatter. C30scatter has 30 parcels of
9-25 ha over about 30 x 30 km. Thirty fields cannot be serviced in one day
under any plan (the setup time alone is 30 x 15 min), so the harness plans
C30scatter over a two-day horizon by doubling the working-day limits
(exp_run.TWO_DAY_ROLES).

The layouts are drawn from a seeded generator with a minimum distance between
field centres, so they are deterministic. Shapes cycle through the five
templates of exp_campaigns.SHAPES at field-specific rotations.

Additive and idempotent: only touches the two campaigns and their fields, and
updates scripts/exp_manifest.json in place.

Run: venv39/Scripts/python.exe scripts/exp_campaign_scale.py
"""

import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "swarmown.settings")
import django

django.setup()

from django.contrib.auth.models import User  # noqa: E402

from mainapp.models import Campaign, CampaignField, Field  # noqa: E402
from scripts.exp_campaigns import (  # noqa: E402
    EXP_USER,
    GRID_STEP,
    HOURLY_PRICE,
    KM_PER_DEG_LAT,
    KM_PER_DEG_LON,
    LAT0,
    LON0,
    MANIFEST_PATH,
    START_PRICE,
    TRUCK_SPEED,
    _fp,
    get_fleet,
    make_field,
)

SHAPE_CYCLE = ["quad", "trap", "pent", "tri", "ell"]

# role -> (number of fields, side of the square region in km, areas in ha, seed)
SPECS = {
    "C20scatter": (20, 24.0, [25, 25, 16, 36, 25], 2020),
    "C30scatter": (30, 30.0, [16, 16, 9, 25, 16], 3030),
}
MIN_CENTRE_DISTANCE_KM = 2.5


def layout(n, side_km, areas, seed):
    rng = random.Random(seed)
    centres = []
    while len(centres) < n:
        x, y = rng.uniform(0, side_km), rng.uniform(0, side_km)
        if all((x - cx) ** 2 + (y - cy) ** 2 >= MIN_CENTRE_DISTANCE_KM**2 for cx, cy in centres):
            centres.append((x, y))
    prefix = f"c{n}"
    return [
        _fp(
            f"{prefix}-{i:02d}",
            LAT0 + y / KM_PER_DEG_LAT,
            LON0 + x / KM_PER_DEG_LON,
            SHAPE_CYCLE[i % 5],
            areas[i % len(areas)],
            (i * 37) % 360,
        )
        for i, (x, y) in enumerate(centres)
    ]


def main():
    user, _ = User.objects.get_or_create(username=EXP_USER)
    drones = get_fleet()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for role, (n, side_km, areas, seed) in SPECS.items():
        Campaign.objects.filter(owner=user, name=f"EXP:{role}").delete()
        Field.objects.filter(owner=user, name__startswith=f"EXP:c{n}-").delete()
        specs = layout(n, side_km, areas, seed)
        campaign = Campaign.objects.create(
            owner=user,
            name=f"EXP:{role}",
            grid_step=GRID_STEP,
            start_price=START_PRICE,
            hourly_price=HOURLY_PRICE,
            truck_speed_kmh=TRUCK_SPEED,
        )
        campaign.drones.add(*drones)
        for order, spec in enumerate(specs):
            field = make_field(user, spec)
            CampaignField.objects.create(campaign=campaign, field=field, default_order=order)
        manifest[role] = campaign.id
        total = sum(areas[i % len(areas)] for i in range(n))
        print(f"[{campaign.id}] EXP:{role}: {n} fields, {total} ha in total, region {side_km:.0f} x {side_km:.0f} km")
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
