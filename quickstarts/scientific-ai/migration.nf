nextflow.enable.types = true

include { SCIENTIFIC_AI_STAGE_V1 as GROMACS; SCIENTIFIC_AI_STAGE_V1 as LAMMPS } from '../../skills/scientific-ai/runai-scientific-gateway/nextflow/v1/scientific_ai_stage_v1'

params {
    request: Path
    service_url: String
    submission_key: String
}

process PREPARE_CHECKS {
    input:
    examples: Path

    stage:
    stageAs examples, 'migration.json'

    output:
    record(gromacs: file('gromacs.json'), lammps: file('lammps.json'))

    script:
    '''
    python3 - <<'PY'
    import json
    from pathlib import Path

    examples = json.loads(Path('migration.json').read_bytes())
    for model in ('gromacs', 'lammps'):
        if examples[model]['request']['model'] != model:
            raise ValueError('Expected a request for ' + model)
        Path(model + '.json').write_text(json.dumps(examples[model]))
    PY
    '''
}

process CHECK_RESULTS {
    input:
    tuple(gro: Path, copper: Path)
    examples: Path
    reader: Path
    checks: Path

    stage:
    stageAs gro, 'gromacs'
    stageAs copper, 'lammps'
    stageAs examples, 'migration.json'
    stageAs reader, 'trajectory.py'
    stageAs checks, 'check.py'

    output:
    file('checks.json')

    script:
    '''
    python3 -B check.py
    '''
}

workflow {
    main:
    client = file("${projectDir}/../../skills/scientific-ai/runai-scientific-gateway/nextflow/v1/client.py")
    jobs = PREPARE_CHECKS(params.request)
    md = GROMACS(jobs.map { x -> x.gromacs }, client, params.service_url, params.submission_key)
    cu = LAMMPS(jobs.map { x -> x.lammps }, client, params.service_url, "${params.submission_key}:copper")
    report = CHECK_RESULTS(md.scientific_outputs.combine(cu.scientific_outputs), params.request,
                           file("${projectDir}/trajectory.py"), file("${projectDir}/check.py"))

    publish:
    checks = report
    trajectory = md.scientific_outputs
    copper = cu.scientific_outputs
    gromacs_manifest = md.manifest
    lammps_manifest = cu.manifest
}

output {
    checks { path 'migration' }
    trajectory { path 'migration/gromacs' }
    copper { path 'migration/lammps' }
    gromacs_manifest { path 'migration/gromacs' }
    lammps_manifest { path 'migration/lammps' }
}
