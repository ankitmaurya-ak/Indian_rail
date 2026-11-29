"""
Authentic 10-digit Indian Railway PNR Generator.
Format: Zone-prefix (2 digits) + 8-digit random serial.

Zone prefixes follow real IRCTC conventions:
  NR (Northern Railway) → 42-47
  ER (Eastern Railway)  → 60-65
  WR (Western Railway)  → 82-87
  SR (Southern Railway) → 40-41
  CR (Central Railway)  → 80-81
  SER (South Eastern)   → 62-63
  NER (North Eastern)   → 50-55
  SWR (South Western)   → 48-49
"""

import random

ZONE_PREFIXES = {
    "NR": list(range(42, 48)),
    "ER": list(range(60, 66)),
    "WR": list(range(82, 88)),
    "SR": list(range(40, 42)),
    "CR": list(range(80, 82)),
    "SER": list(range(62, 64)),
    "NER": list(range(50, 56)),
    "SWR": list(range(48, 50)),
    "NCR": list(range(44, 46)),
    "ECR": list(range(66, 68)),
    "WCR": list(range(88, 90)),
    "SCR": list(range(70, 72)),
}


def generate_pnr(zone: str = "NR") -> str:
    """Generate a realistic 10-digit PNR with the given zone prefix."""
    prefixes = ZONE_PREFIXES.get(zone, ZONE_PREFIXES["NR"])
    prefix = str(random.choice(prefixes))
    serial = "".join([str(random.randint(0, 9)) for _ in range(8)])
    return prefix + serial
