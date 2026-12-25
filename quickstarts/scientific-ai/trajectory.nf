nextflow.enable.types = true

include { SCIENTIFIC_AI_STAGE_V1 as GROMACS } from '../../skills/scientific-ai/runai-scientific-gateway/nextflow/v1/scientific_ai_stage_v1'

params {
    request: Path
    service_url: String
    submission_key: String
}

process MEASURE_TRAJECTORY {
    input:
    simulation: Path
    reader: Path

    stage:
    stageAs simulation, 'simulation'
    stageAs reader, 'trajectory.py'

    output:
    record(table: file('frames.csv'), report: file('report.html'))

    script:
    '''
    python3 trajectory.py
    '''
}

workflow {
    main:
    client = file("${projectDir}/../../skills/scientific-ai/runai-scientific-gateway/nextflow/v1/client.py")
    md = GROMACS(params.request, client, params.service_url, params.submission_key)
    measured = MEASURE_TRAJECTORY(md.scientific_outputs, file("${projectDir}/trajectory.py"))

    publish:
    report = measured.map { x -> x.report }
    table = measured.map { x -> x.table }
    simulation = md.scientific_outputs
    manifest = md.manifest
}

output {
    report { path 'trajectory' }
    table { path 'trajectory' }
    simulation { path 'trajectory/gromacs' }
    manifest { path 'trajectory/gromacs' }
}
