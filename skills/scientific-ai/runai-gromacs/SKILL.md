---
name: runai-gromacs
description: Run reviewed single-GPU GROMACS molecular-dynamics workflows through the managed Scientific AI Run:ai service. Use for prepared TPR execution or the explicit alanine preparation/equilibration/production workflow, native results and compatible checkpoint continuation.
license: Apache-2.0
---

# gromacs on Scientific AI Run:ai

Read [the Run:ai scientific gateway](../runai-scientific-gateway/SKILL.md) and
[portable client procedure](../runai-scientific-gateway/references/client.md).
Model ID: `gromacs`. Documented scientific version: `2026.4`; confirm
the live supported versions and workflow schema before submitting. This skill
targets the managed scientific API, not native Run:ai administration or the
other backend's scientific-batch artifact-manifest API.

## Prepare scientific inputs

| Workflow | Scientific archive members | Reviewed controls |
|---|---|---|
| `hecbiosim-20k` | `benchmark.tpr` containing the intended system and protocol | None supplied by the caller |
| `alanine-quickstart` | `system.gro`, `system.top` and referenced topology includes | Published `minimize.mdp`, `nvt.mdp`, `npt.mdp`, `production.mdp` |
| `production-md` | A prepared TPR named by `parameters.tpr` | Encoded duration, with reviewed segment, checkpoint and thread controls |
| `staged-production-md` | The published synthetic alanine archive | Six equilibration stages and one production stage |

Archive members stage directly below logical `data/`. Copy the complete published
template from the caller's bucket; keep its reviewed controls unchanged. A new
prepared TPR must encode the intended system, force field and protocol. The
`steps` control changes the finite benchmark length; inspect timestep and
continuation state before interpreting steps as a physical duration.

## Choose the scientific workflow

Choose `hecbiosim-20k` for a prepared TPR. Choose `alanine-quickstart` for
the explicit reviewed minimization → NVT → NPT → production example. It is not a
general script-upload interface. Multi-node MPI and arbitrary custom GROMACS
command graphs are outside this service's current reviewed workflow envelope.

Use MDPrecheck when requested for input assessment; a warning requires scientific
interpretation, not an automatic repair or changed force field. Preserve the
user's timestep, output cadence, precision and sampling protocol.

## Submit the selected workflow

For `production-md` and `staged-production-md`, confirm that model discovery
lists the selected workflow for your GROMACS V3 Preview grant.

The following REST bodies use the owner's published example inputs when
`inputs` is omitted. For caller data, add the exact archive reference from
the portable upload procedure. Named MCP tools take the same fields without
`model`/`workflow`, plus the saved `idempotency_key`. Preserve the key on retries.

### hecbiosim-20k

MCP tool: `gromacs_hecbiosim_20k`. Execution: GPU.

```json
{"model":"gromacs","workflow":"hecbiosim-20k","version":"2026.4","parameters":{}}
```

### alanine-quickstart

MCP tool: `gromacs_alanine_quickstart`. Execution: GPU.

```json
{"model":"gromacs","workflow":"alanine-quickstart","version":"2026.4","parameters":{}}
```

### production-md

MCP tool: `gromacs_production_md`. Execution: GPU.

Use `production-md` for a prepared TPR at its encoded duration. Pass the
exact input archive reference and the TPR member name when using your own files.
The result contains merged XTC,
final coordinates, a checkpoint and segment logs.

```json
{"model":"gromacs","workflow":"production-md","version":"2026.4","parameters":{}}
```

### staged-production-md

MCP tool: `gromacs_staged_production_md`. Execution: GPU.

The synthetic example chains six 500-step equilibration stages into 5,000
production steps. Use the published synthetic inputs in the bound bucket.

```json
{"model":"gromacs","workflow":"staged-production-md","version":"2026.4","parameters":{}}
```

## Nextflow

Use the [versioned Nextflow runner](../runai-scientific-gateway/nextflow/v1)
for an authorized workflow. In `gromacs-stage.json`, set `runtime` to `batch`
and `request` to the selected REST body. Set `outputs` to the filenames below,
each prefixed with `data/`. The client needs literal paths. Replace segment
placeholders from model discovery with the filenames you expect.

| Workflow | Required files for the example |
|---|---|
| `hecbiosim-20k` | `benchmark.gro`, `benchmark.part0001.log`, `benchmark.part0001.xtc`, `fs2-dynamics.cpt`, `measured.tpr` |
| `alanine-quickstart` | `canonical-production.xtc`, `fs2-production.cpt`, `minimize.gro`, `npt-energy.xvg`, `npt.gro`, `nvt-energy.xvg`, `nvt.gro`, `production-energy.xvg`, `production.gro`, `production.part0001.log` |
| `production-md` | `production.gro`, `production-merged.xtc`, `production.part0001.xtc`, `production.part0001.log`, `fs2-production.cpt` |
| `staged-production-md` | `sciai-production.gro`, `sciai-production-merged.xtc`, `fs2-production.cpt` |

From your own workspace, set `NEXTFLOW_STAGE` to the v1 runner directory.
Set the API URL and approved token as described in the
[gateway client guide](../runai-scientific-gateway/references/client.md).

```sh
nextflow run "$NEXTFLOW_STAGE/main.nf" --request "$PWD/gromacs-stage.json" \
  --service_url "$SCIENTIFIC_AI_URL" --submission_key "$SUBMISSION_KEY" -work-dir "$PWD/work"
```

Keep the launch directory, work directory, cache and stable submission key in
your own storage. The stage verifies file sizes and SHA-256 hashes and emits
the run ID. Save the session ID from `nextflow log`. Use the same request and
key and append `-resume "$SAVED_NEXTFLOW_SESSION_ID"` to resume that session.
To request an explicit stop, run
`python3 "$NEXTFLOW_STAGE/client.py" cancel RUN_ID_FILE` with the emitted run ID file.

## Interpret and retain results

Inspect native logs for actual completed integration steps, finite energies and
the selected ensemble. Check trajectory/energy files (`.xtc`/`.trr`, `.edr`),
coordinates (`.gro`) and native `.cpt` checkpoints as applicable. Report ns/day
only with the same atom count, timestep, physics and output cadence. A finite
quickstart does not demonstrate equilibration or convergence.

Resume the same owned run from a verified native checkpoint, preserving system,
version, original deadline and requested duration semantics. A different input
TPR or an already-finished checkpoint is not proof of interrupted continuation.

Poll the returned owned run, verify downloaded artifact sizes/SHA-256 and
retain scientific provenance in the owner's store. Report public errors and
partial results without secrets, signed links or private image/deployment IDs.
Skills do not grant licences, access to another owner or untested capabilities.
