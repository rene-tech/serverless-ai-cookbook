---
name: runai-lammps
description: Run reviewed LAMMPS lattice and staged alanine simulations through the managed Scientific AI Run:ai API, MCP and Nextflow.
license: Apache-2.0
---

# LAMMPS on Scientific AI Run:ai

Use version `22Jul2025+shake988b963.r2` and verify the workflows available
under your account. Follow the [portable client procedure](../runai-scientific-gateway/references/client.md)
to configure the scientific HTTPS endpoint and your credentials.

| Workflow | Typed MCP tool | Scientific check |
|---|---|---|
| `synthetic-lj-fcc-256000-v1` | `lammps_synthetic_lj_fcc_256000_v1` | Check the requested final step and finite reduced-unit thermodynamics for the 256,000-particle lattice. |
| `staged-alanine-ff14sb-v1` | `lammps_staged_alanine_ff14sb_v1` | Check minimization and the three progress files at steps 50,000, 100,000 and 600,000. The fixed protocol produces 1 ns at 300 K and 1 bar after two 100 ps equilibration stages. |

Both workflows use a single GPU and a reviewed fixed archive. Obtain the
authorized fixture for the selected workflow from your deployment operator.
The schema gives the required object key, gzip archive size and SHA-256.
Use the fixture already in your bound bucket if its bytes match. Otherwise
upload the exact archive to your bucket using the portable client procedure.
Keep its bytes unchanged. The schema’s lattice example requests 123 steps.

## Discover and submit

Use the example returned by the authorized workflow schema. The command
below prepares both the REST body and the exact file selection for Nextflow.
Set `WORKFLOW` to either row in the table.

```bash
cd "${NEXTFLOW_WORKSPACE:?Use your own persistent workspace}"
WORKFLOW=synthetic-lj-fcc-256000-v1
curl -fsS -H "Authorization: Bearer ${SCIENTIFIC_AI_TOKEN:?Load your token securely}" \
  "${SCIENTIFIC_AI_URL:?Set the API URL}/v1/models/lammps?workflow=$WORKFLOW" > lammps-model.json
jq -e --arg name "$WORKFLOW" '
  .default_version as $version
  | .workflows[$name]
  | {runtime:"batch", request:(.example + {version:$version}),
     outputs:(.output_contract.native_declared_files | map("data/" + .))}
' lammps-model.json > lammps-stage.json
```

Submit `jq '.request' lammps-stage.json` to `POST /v1/runs` with a saved
`Idempotency-Key`, or call the typed MCP tool with the same version, inputs
and parameters plus `idempotency_key`. Choose one submission client and
keep the same key and request when reattaching. Poll the returned run ID via
the REST or MCP procedure and verify all artifact sizes and SHA-256 hashes.

## Run the same request with Nextflow

Use the [versioned DSL2 module and client](../runai-scientific-gateway/nextflow/v1).
Set `NEXTFLOW_STAGE` to its absolute local directory and choose one stable
`SUBMISSION_KEY` for the request. Keep the work directory and `.nextflow`
cache in the same persistent workspace you control.

```bash
nextflow run "${NEXTFLOW_STAGE:?Use the v1 module directory}/main.nf" \
  --request "$PWD/lammps-stage.json" --service_url "$SCIENTIFIC_AI_URL" \
  --submission_key "${SUBMISSION_KEY:?Use the saved key}" -work-dir "$PWD/work"
```

The module verifies four lattice files or eight staged alanine files using
the owner manifest and emits the run ID. Read the full manifest for additional
trajectory segments and logs. Repeat the command with `-resume` to reuse
completed outputs or reattach using the same submission key. To request
remote cancellation, run `python3 "$NEXTFLOW_STAGE/client.py" cancel RUN_ID_FILE`
with the `sciai-run-id.txt` written by that task in its work directory. Use
checkpoint continuation only where the deployment has qualified it.
