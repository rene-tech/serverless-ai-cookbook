"""Check each engine independently. The two examples simulate different systems."""
import json
import math
from pathlib import Path

from trajectory import measure


def check_copper(initial, final, steps):
    if initial["atoms"] <= 0 or initial["atoms"] != final["atoms"]:
        raise ValueError("LAMMPS atom counts disagree")
    if final["step"] - initial["step"] != steps:
        raise ValueError("LAMMPS did not complete the requested steps")
    if not all(math.isfinite(value) for value in (initial["potential_energy"], final["potential_energy"],
                                                 final["temperature"], final["total_energy"])):
        raise ValueError("Non-finite LAMMPS measurement")
    return {"atoms": final["atoms"], "completed_steps": steps, "temperature_K": final["temperature"],
            "initial_potential_eV": initial["potential_energy"], "final_potential_eV": final["potential_energy"]}


if __name__ == "__main__":
    examples = json.loads(Path("migration.json").read_bytes())
    md, cu = Path("gromacs/data"), Path("lammps/data")
    report = {
        "gromacs": measure(md / "production.gro", md / "production-merged.xtc"),
        "lammps": check_copper(json.loads((cu / "initial-reference.json").read_bytes()),
                               json.loads((cu / "thermo.json").read_bytes()),
                               examples["lammps"]["request"]["parameters"]["steps"]),
    }
    Path("checks.json").write_text(json.dumps(report, indent=2) + "\n")
