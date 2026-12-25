"""Measure XTC frame headers and check the atom count against the final GRO file."""
import csv
import math
import struct
from pathlib import Path


def volume_nm3(box):
    # Absolute scalar triple product of the three XTC box vectors in nm.
    a, b, c, d, e, f, g, h, i = box
    volume = abs(a * (e*i - f*h) - b * (d*i - f*g) + c * (d*h - e*g))
    if not math.isfinite(volume) or volume <= 0:
        raise ValueError("Expected a finite, nonzero periodic box")
    return volume


def measure(gro, xtc, rows=None):
    with gro.open() as coordinates:
        next(coordinates)
        atoms = int(next(coordinates))
        if atoms <= 0 or sum(1 for line in coordinates if line.strip()) != atoms + 1:
            raise ValueError("Unexpected GRO atom count or box record")

    # XTC uses XDR, with four-byte padding on the compressed coordinate block.
    header = struct.Struct(">iiif9fi")
    size = xtc.stat().st_size
    frames = 0
    with xtc.open("rb") as stream:
        while stream.tell() < size:
            magic, count, step, time, *box, positions = header.unpack(stream.read(header.size))
            if magic != 1995 or count != atoms or positions != atoms or not math.isfinite(time):
                raise ValueError("Invalid XTC header or atom counts disagree")
            if frames == 0:
                first = time
            elif time <= previous:
                raise ValueError("Frame times must increase")
            if rows is not None:
                rows.append((step, time, volume_nm3(box)))
            previous = time
            frames += 1
            if atoms <= 9:
                length = atoms * 12
            else:
                # Skip precision, coordinate bounds and compression index.
                length, = struct.unpack(">32xi", stream.read(36))
            if length <= 0 or stream.seek((length + 3) // 4 * 4, 1) > size:
                raise ValueError("Invalid or truncated XTC coordinate block")
    if not frames:
        raise ValueError("Empty trajectory")
    return {"atoms_per_frame": atoms, "frames": frames, "first_ps": first, "last_ps": previous,
            "span_ps": previous - first, "final_gro_atom_count_matches": True}


def write_report(stats, rows):
    with Path('frames.csv').open('w', newline='') as table:
        writer = csv.writer(table)
        writer.writerow(('step', 'time_ps', 'volume_nm3'))
        writer.writerows(rows)

    start, span = stats['first_ps'], stats['span_ps']
    volumes = [v for _, _, v in rows]
    low, high = min(volumes), max(volumes)
    points = []
    for _, time, value in rows:
        x = 86 + 602 * (time - start) / span if span else 387
        y = 225 - 200 * (value - low) / (high - low) if high != low else 125
        points.append(f'{x:.2f},{y:.2f}')
    level = (f'<text x="76" y="30">{high:.3f}</text><text x="76" y="230">{low:.3f}</text>'
             if high != low else f'<text x="76" y="130">{low:.3f}</text>')
    ticks = (f'<text x="86" y="257">{start:g}</text><text x="688" y="257">{start+span:g}</text>'
             if span else f'<text x="387" y="257">{start:g}</text>')
    Path('report.html').write_text(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>GROMACS trajectory report</title>
<style>body{{max-width:48rem;margin:5vh auto;padding:1rem;font:1rem/1.6 system-ui;color:#172241}}
svg{{width:100%;background:#f5f7fc;border-radius:1rem}}text{{font-size:14px;fill:#344674}}</style>
<h1>GROMACS trajectory report</h1>
<p>{stats['frames']} frames over {span:g} ps. All frames match the final GRO count of
{stats['atoms_per_frame']:,} atoms. Frame times increase throughout the trajectory.</p>
<h2>Simulation box volume (nm³)</h2>
<svg viewBox="0 0 740 300" role="img" aria-label="Box volume over time, {low:.3f} to {high:.3f} cubic nanometres">
<path d="M86 15V239H700" stroke="#b6c2d9" fill="none"/>
<g text-anchor="end">{level}</g>
<g text-anchor="middle">{ticks}<text x="387" y="284">Time (ps)</text></g>
<polyline stroke="#564af0" stroke-width="3" stroke-linecap="round" fill="none" points="{' '.join(points * 2 if len(points)==1 else points)}"/>
</svg>
<p>See <code>frames.csv</code> for the step, time and volume of every frame.
Volume comes from the three box vectors in each XTC frame header.
These checks do not establish equilibration or validate the atomic coordinates.</p></html>
""", encoding="utf-8")


if __name__ == "__main__":
    data = Path("simulation/data")
    rows = []
    stats = measure(data / "production.gro", data / "production-merged.xtc", rows)
    write_report(stats, rows)
