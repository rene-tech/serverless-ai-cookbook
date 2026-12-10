---
name: runai-lammps
description: Run reviewed LAMMPS molecular dynamics through the managed Scientific AI Run:ai API, MCP and Nextflow. Use for the inert lattice benchmark, native Kokkos/CUDA execution, thermo output and restart continuation.
license: Apache-2.0
---

# LAMMPS on Scientific AI Run:ai

Use version `22Jul2025+shake988b963.r2` and confirm the workflow is available
under your account. Follow the [portable client procedure](../runai-scientific-gateway/references/client.md)
to configure the scientific HTTPS endpoint and your credentials.

## Prepare the inert lattice benchmark

The worked request uses `synthetic-lj-fcc-256000-v1`, a single-GPU simulation
of a 256,000-particle Lennard-Jones lattice. It runs 50,000 steps with one
thread and a 300-second checkpoint interval. Use a deployment that advertises
this workflow and the exact archive in the command below.

Obtain an authorized inert archive from your deployment operator. The schema
returns the required object name, key, size and SHA-256. Verify the object
already in your owner bucket, or use the portable client procedure to upload
and verify the exact archive at that key before submission. The tested placement
was `h100` in `eu-north1`. Set `LAMMPS_GPU` and `LAMMPS_REGION` to a placement
granted by your deployment.

```bash
cd "${NEXTFLOW_WORKSPACE:?Set your persistent owner workspace}"
WORKFLOW=synthetic-lj-fcc-256000-v1
curl -fsS -H "Authorization: Bearer ${SCIENTIFIC_AI_TOKEN:?Load your token securely}" \
  "${SCIENTIFIC_AI_URL:?Set the API URL}/v1/models/lammps?workflow=$WORKFLOW" > lammps-model.json
jq -e --arg workflow "$WORKFLOW" \
  --arg region "${LAMMPS_REGION:?Set an authorized region}" --arg gpu "${LAMMPS_GPU:?Set an authorized GPU}" '
  .default_version as $version
  | .workflows[$workflow] as $spec
  | select($version == "22Jul2025+shake988b963.r2"
      and ($spec.example.inputs | length) == 1
      and $spec.example.inputs[0].name == "input.tar.gz"
      and $spec.example.inputs[0].size_bytes == 1049384
      and $spec.example.inputs[0].sha256 == "8d323285beb617c4986ea6f6083a3b87929e6944b08763ec53eb133008531a84")
  | {runtime:"batch",
     request:($spec.example + {model:"lammps", workflow:$workflow, version:$version,
       region:$region, gpu:$gpu, parameters:{steps:50000, threads:1, checkpoint_seconds:300}}),
     outputs:($spec.output_contract.native_declared_files | map("data/" + .))}
  | select((.outputs | sort) == ["data/final-state.dump", "data/final.restart",
                                "data/synthetic-progress.txt", "data/thermo.json"])
' lammps-model.json > lammps-stage.json
```

Use `jq '.request' lammps-stage.json` as the body for `POST /v1/runs`, or pass
its fields to the typed MCP tool `lammps_synthetic_lj_fcc_256000_v1` with
`idempotency_key` in place of the REST `Idempotency-Key` header. The MCP
arguments omit the model and workflow names. Save the request and submission
key in your workspace.

## Run the same request with Nextflow

Use Nextflow 26.10.7 and the [versioned DSL2 module and client](../runai-scientific-gateway/nextflow/v1).
Keep the work directory, `.nextflow` cache and saved request in the same
persistent owner workspace. Use one stable `SUBMISSION_KEY` for the request.

```bash
nextflow run "${NEXTFLOW_STAGE:?Use the v1 module directory}/main.nf" \
  --request "$PWD/lammps-stage.json" --service_url "$SCIENTIFIC_AI_URL" \
  --submission_key "${SUBMISSION_KEY:?Use the saved key}" -work-dir "$PWD/work"
```

The module checks the four named output sizes and SHA-256 hashes against the
owner manifest, then emits the Scientific AI run ID. Check the final timestep
and finite reduced-unit thermodynamics. Use the full owner manifest to find
additional trajectory segments and logs.

Run `nextflow log` in the same workspace to find the original Nextflow session
ID. Repeat the command with `-resume "$NEXTFLOW_SESSION"`, using that session
ID, unchanged request and same key. For an explicit remote stop, run
`python3 "$NEXTFLOW_STAGE/client.py" cancel RUN_ID_FILE` with the `sciai-run-id.txt`
from that task's work directory.

## Other reviewed LAMMPS workflow

If your account exposes `staged-alanine-ff14sb-v1`, obtain the authorized
archive from its owner. Set `WORKFLOW=staged-alanine-ff14sb-v1` in the
[versioned request example](https://github.com/rene-tech/serverless-ai-cookbook/blob/aca4503696d08cf23dee03bf4d9bf27927429ad4/skills/scientific-ai/runai-lammps/SKILL.md#discover-and-submit).
Verify the object key, byte count and SHA-256 against the authenticated
workflow schema for your owner bucket.

Use the generated `lammps-stage.json` with the v1 Nextflow module above, or
submit the discovered typed fields to `lammps_staged_alanine_ff14sb_v1`.
The Nextflow module checks all eight declared files against the owner manifest.
Use checkpoint continuation where the deployment has qualified it.
