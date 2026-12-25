# Two Nextflow examples for Nebius Scientific AI

Both pipelines use the [versioned Nextflow module](../../skills/scientific-ai/runai-scientific-gateway/nextflow/v1). Nextflow checks the artifact manifests and runs the analysis on your own compute.

Use Nextflow 26.10.7, Python 3.10 or newer on the workers, and access to GROMACS and, for the migration check, LAMMPS. Set `SCIENTIFIC_AI_URL` to your HTTPS API origin without `/v1`. Mount the bearer token file wherever the tasks run and set `SCIENTIFIC_AI_TOKEN_FILE` to its absolute path. Use a fresh UUID as `SUBMISSION_KEY` for each new input. Preserve the key and work directory for retries. Never put credentials in parameters.

Run from a checkout of the revision linked in the Blueprint. The batch engines use automatic placement unless you specify a region in their request.

## Review a trajectory

Download `trajectory.json` from Blueprints, or use this request for the prepared example in your tenant's bucket.

```json
{"runtime":"batch","request":{"model":"gromacs","version":"2026.4","workflow":"production-md","parameters":{}},"outputs":["data/production.gro","data/production-merged.xtc"]}
```

```sh
nextflow run quickstarts/scientific-ai/trajectory.nf \
  --request "$PWD/trajectory.json" --service_url "$SCIENTIFIC_AI_URL" \
  --submission_key "$SUBMISSION_KEY"
```

GROMACS runs first using the supplied submission key. To reuse a previous GROMACS Blueprint run, use its unchanged request, account and key. Open `results/trajectory/report.html` for a plot of simulation box volume over time. Use `frames.csv` in the same folder for the step, time in ps and volume in nm³ per frame. The reader checks XTC headers, increasing frame times, nonzero periodic box volumes and agreement with the final GRO atom count. It does not decode atomic positions or establish equilibration.

## Check two engines after a migration

Run independent GROMACS and LAMMPS jobs in parallel. Use the `migration.json` download from Blueprints, or save this request for the prepared examples in your tenant's bucket.

```json
{
  "gromacs": {
    "runtime": "batch",
    "request": {"model": "gromacs", "version": "2026.4", "workflow": "production-md", "parameters": {}},
    "outputs": ["data/production.gro", "data/production-merged.xtc"]
  },
  "lammps": {
    "runtime": "batch",
    "request": {"model": "lammps", "version": "22Jul2025+shake988b963.r2", "workflow": "eam-copper-v1", "parameters": {"steps": 100}},
    "outputs": ["data/initial-reference.json", "data/thermo.json"]
  }
}
```

```sh
nextflow run quickstarts/scientific-ai/migration.nf \
  --request "$PWD/migration.json" --service_url "$SCIENTIFIC_AI_URL" \
  --submission_key "$SUBMISSION_KEY"
```

Read `results/migration/checks.json` to review both jobs. The workflow checks GROMACS frame headers, increasing times and atom counts. For the LAMMPS copper cell it verifies the requested step count, stable atom count and finite energy and temperature readings. Each engine simulates a different system. Compare each section with a prior run of the same system. Use the same GROMACS request and key to reuse a completed simulation when adding the copper check. Choose a new key if either input changes.

Each model's subdirectory contains the original outputs and a verified manifest with its run ID. Keep the workflow work directory while using linked results.

## Seqera Cloud

In Launchpad use this Git repository, the revision linked in the Blueprint and the corresponding `quickstarts/scientific-ai/*.nf` file as the main script. Set `request` to the JSON file in shared storage. Supply `service_url` and `submission_key` as pipeline parameters. Choose a compute environment with the prerequisites above. These examples were tested with the Nextflow CLI. Direct Launchpad execution remains unverified.
