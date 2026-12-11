---
name: runai-phenoage
description: Run the Levine 2018 phenotypic-age calculation on synthetic or otherwise approved research data through Scientific AI.
license: Apache-2.0
---

# PhenoAge

## Predict age

Discover the authorized `phenoage` model and its `predict-age` workflow. Select
`levine-2018-supplement-rounded-v1` to use the published Supplement 1 formula.
Each request takes 1–512 samples with unique `sample_id` values. Supply age
and all nine biomarkers in the units named in the schema. Use raw CRP in mg/dL.
The workflow accepts inline JSON and returns a computed age in years for each
input, in input order. Use the result for research.

Use the configured Scientific AI origin and a bearer token from your secret
store. Send `POST /v1/inference/phenoage/predict-age` with `Prefer: respond-async`
and a stable `Idempotency-Key`, or call `phenoage_predict_age` over MCP with
`respond_async` and `idempotency_key`. A synthetic example request is

```json
{"version":"levine-2018-supplement-rounded-v1","parameters":{"samples":[{"sample_id":"synthetic-001","age_years":50,"albumin_g_l":45,"creatinine_umol_l":80,"glucose_mmol_l":5,"c_reactive_protein_mg_dl":0.1,"lymphocyte_percent":30,"mean_cell_volume_fl":90,"red_cell_distribution_width_percent":13,"alkaline_phosphatase_u_l":70,"white_blood_cell_count_10e3_per_ul":6}]}}
```

Read the accepted run ID from `run.run_id` in REST or
`structuredContent.run.run_id` in MCP. A synchronous call also returns `result`
on success. Poll `GET /v1/runs/{run_id}` or `md_run_status` for `phase` and
the original `expires_at`. The v1 serving configuration allows up to 600
seconds for the serving request within a 900-second run window. Queueing and a
cold worker can add wait time. Keep the same request and key when recovering
a lost acknowledgement.

On `SUCCEEDED`, get the owner's manifest from `GET /v1/runs/{run_id}/artifacts`
or `md_run_artifacts`. Fetch `data/result.json` with the manifest's download URL
using a separate unauthenticated client. Keep the URL private. Compare the
file's byte count and SHA-256 with the manifest before using it. The synthetic
example yields `predictions[0].sample_id` of `synthetic-001` and
`predictions[0].phenotypic_age_years` of approximately `41.9079224338`.

### Errors and cancellation

- HTTP 422 `INVALID_MODEL_PARAMETERS` identifies the invalid field. Correct
  it before submitting changed input under a new key.
- HTTP 409 `REQUEST_CONFLICT` on submit can mean the key already belongs to
  different input. Reuse the original request or choose a new key for the
  changed request.
- HTTP 403 `PERMISSION_DENIED` can indicate a missing model grant or an
  ineligible explicit region. Choose an authorized placement or use automatic
  placement. MCP returns structured tool errors for the same conditions.
- A schema-valid request can reach `FAILED` with `PHENOAGE_NONFINITE_RESULT`
  and no result file. Check biomarker units and extreme values before retrying.
- Stop a `QUEUED` run using `POST /v1/runs/{run_id}/cancel` or `md_run_cancel`.
  Poll the same ID for `CANCELLED`. Once serving has started, the cancel call
  returns HTTP 409 or its MCP equivalent and the original run continues.

### Run the Nextflow example

Use [the versioned synthetic request](https://github.com/rene-tech/serverless-ai-cookbook/tree/main/skills/scientific-ai/runai-phenoage/nextflow/v1)
from the Scientific AI cookbook. Set `SCIAI_SKILLS` to the installed bundle's
skills root and `SUBMISSION_KEY` to a stable key for this stage. Export
`SCIENTIFIC_AI_URL` with the authorized HTTPS origin. Load the owner credential via
`SCIENTIFIC_AI_TOKEN` or an owner-private `SCIENTIFIC_AI_TOKEN_FILE`. From a
persistent owner-controlled launch directory, run Nextflow 26.10.7:

```sh
nextflow run "$SCIAI_SKILLS/runai-scientific-gateway/nextflow/v1/main.nf" \
  -work-dir "$PWD/work" \
  --request "$SCIAI_SKILLS/runai-phenoage/nextflow/v1/predict-age.json" \
  --service_url "$SCIENTIFIC_AI_URL" --submission_key "$SUBMISSION_KEY"
```

The sample uses inline input and the stage emits `run_id`, `manifest` and
`scientific_outputs` with checksum-verified output. Keep the launch directory,
cache and work on the owner's storage. Resume the same Nextflow session with
`-resume <session-id>`, the same request and the same submission key. The
published module retries temporary failures with that key and exits nonzero
on terminal failure. For an explicit queued stop, set `TASK_DIR` to the task
directory containing `sciai-run-id.txt` and run
`python3 "$SCIAI_SKILLS/runai-scientific-gateway/nextflow/v1/client.py" cancel "$TASK_DIR/sciai-run-id.txt"`
with the same authorized origin and credentials, then verify the remote phase.

[Levine et al. 2018](https://www.aging-us.com/article/101414/text)
