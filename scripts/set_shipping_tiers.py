"""Write the owner's approved delivery rates.

Three tiers, all 27 governorates, free over 1,500 EGP, 2 to 5 working days.
Approved by the owner on 8 December 2026. Run once per database:

    python scripts/set_shipping_tiers.py

It only writes the shipping settings; it touches no order, product or customer.
"""
from decimal import Decimal

from app.database import SessionLocal
from app.services import shipping_service

TIERS = [
    {"fee": 75, "governorates": ["Cairo", "Giza"]},
    {"fee": 85, "governorates": [
        "Alexandria", "Beheira", "Dakahlia", "Gharbia", "Monufia", "Kafr El Sheikh",
        "Damietta", "Sharqia", "Qalyubia", "Ismailia", "Port Said", "Suez",
    ]},
    {"fee": 110, "governorates": [
        "Aswan", "Assiut", "Luxor", "Red Sea", "Beni Suef", "Fayoum", "Qena",
        "Sohag", "Minya", "Matrouh", "North Sinai", "South Sinai", "New Valley",
    ]},
]


def main() -> None:
    db = SessionLocal()
    try:
        terms = shipping_service.save_terms(db, {
            "rates": TIERS,
            "free_over": Decimal("1500"),
            "days_min": 2,
            "days_max": 5,
        })
        covered = sorted(terms["fees"])
        print(f"configured={terms['configured']} governorates={len(covered)}")
        for name, fee in sorted(terms["fees"].items(), key=lambda row: (row[1], row[0])):
            print(f"  {fee:>6}  {name}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
