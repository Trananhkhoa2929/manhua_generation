# =============================================================
# Build & Push Docker Images for RunPod Serverless
# =============================================================

param(
    [Parameter(Mandatory = $true)]
    [string]$DockerUser,

    [switch]$NoPush
)

$ErrorActionPreference = "Stop"
$WorkerDir = "$PSScriptRoot"

Write-Host ""
Write-Host "========================================"
Write-Host "  Decoupled Pipeline - Docker Build"
Write-Host "========================================"
Write-Host ""
Write-Host "Docker Hub User: $DockerUser"
Write-Host "Worker Dir:      $WorkerDir"
Write-Host ""

try {
    docker version | Out-Null
} catch {
    Write-Host "ERROR: Docker is not running. Start Docker Desktop first."
    exit 1
}

$images = @(
    @{
        Name = "pipeline-zimage-turbo"
        Dockerfile = "Dockerfile.zimage-turbo"
        Description = "Z-Image-Turbo (initial generation)"
    },
    @{
        Name = "pipeline-zimage"
        Dockerfile = "Dockerfile.zimage"
        Description = "Z-Image (final refinement)"
    },
    @{
        Name = "pipeline-qwen"
        Dockerfile = "Dockerfile.qwen"
        Description = "Qwen-Chat (prompt enhancer)"
    }
)

foreach ($img in $images) {
    $tag = "$DockerUser/$($img.Name):latest"
    Write-Host ""
    Write-Host ">>> Building: $($img.Description)"
    Write-Host "    Tag: $tag"
    Write-Host "    Dockerfile: $($img.Dockerfile)"
    Write-Host ""

    docker build -f "$WorkerDir\$($img.Dockerfile)" -t $tag $WorkerDir

    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: Build failed for $($img.Name)"
        exit 1
    }
    Write-Host "[OK] Built: $tag"

    if (-not $NoPush) {
        Write-Host ">>> Pushing: $tag"
        docker push $tag
        if ($LASTEXITCODE -ne 0) {
            Write-Host "ERROR: Push failed for $tag"
            exit 1
        }
        Write-Host "[OK] Pushed: $tag"
    }
}

Write-Host ""
Write-Host "========================================"
Write-Host "  All images processed successfully!"
Write-Host "========================================"
Write-Host ""
Write-Host "Next steps on RunPod Serverless:"
Write-Host "  1. Create endpoints using the images above."
Write-Host "  2. Mount your network volume to /runpod-volume"
Write-Host "  3. Use these image tags in your endpoints:"
Write-Host "     - $DockerUser/pipeline-zimage-turbo:latest"
Write-Host "     - $DockerUser/pipeline-zimage:latest"
Write-Host "     - $DockerUser/pipeline-qwen:latest"
Write-Host ""
Write-Host "  4. Copy the endpoint IDs into your .env file."
