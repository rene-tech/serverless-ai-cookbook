nextflow.enable.types = true

process SCIENTIFIC_AI_SUBMIT_V1 {
    cache 'deep'
    errorStrategy { task.exitStatus == 75 ? 'retry' : 'terminate' }
    maxRetries 2

    input:
    request_json: Path
    client: Path
    service_url: String
    submission_key: String

    stage:
    stageAs request_json, 'request.json'
    stageAs client, 'sciai_client.py'
    env 'SCIENTIFIC_AI_URL', service_url
    env 'SCIENTIFIC_AI_SUBMISSION_KEY', submission_key

    output:
    tuple(
        file('request.json', includeInputs: true),
        file('sciai_client.py', includeInputs: true),
        file('sciai-run-id.txt'),
        file('verified-manifest.json'),
        file('outputs', type: 'dir'),
    )

    script:
    '''
    python3 sciai_client.py run request.json
    '''
}

process SCIENTIFIC_AI_VERIFY_OUTPUTS_V1 {
    cache false

    input:
    tuple(request_json: Path, client: Path, submitted_run_id: Path,
          submitted_manifest: Path, submitted_outputs: Path)

    stage:
    stageAs request_json, 'request.json'
    stageAs client, 'sciai_client.py'
    stageAs submitted_run_id, 'sciai-run-id.txt'
    stageAs submitted_manifest, 'verified-manifest.json'
    stageAs submitted_outputs, 'outputs'

    output:
    run_id: Path = file('sciai-run-id.txt', includeInputs: true)
    manifest: Path = file('verified-manifest.json', includeInputs: true)
    scientific_outputs: Path = file('outputs', type: 'dir', includeInputs: true)

    script:
    '''
    python3 sciai_client.py verify request.json
    '''
}

workflow SCIENTIFIC_AI_STAGE_V1 {
    take:
    request_json
    client
    service_url
    submission_key

    main:
    submitted = SCIENTIFIC_AI_SUBMIT_V1(request_json, client, service_url, submission_key)
    verified = SCIENTIFIC_AI_VERIFY_OUTPUTS_V1(submitted)

    emit:
    run_id = verified.run_id
    manifest = verified.manifest
    scientific_outputs = verified.scientific_outputs
}
