# SPDX-License-Identifier: Apache-2.0
# Applies the Secret `groq`, the credential models/gpt-oss-20b's Model sends to Groq, on homelab's
# drome. The owner runs it in PowerShell: the key comes from the owner's user environment variable
# GROQ_API_KEY and goes to drome over ssh's standard input, so it is never written to a file,
# never on a command line and never printed. drome keeps a Secret's value write-only (FS-56).
#
#   powershell -File C:\Projects\drome\test\examples\secrets\groq.ps1

$key = [Environment]::GetEnvironmentVariable('GROQ_API_KEY', 'User')
if (-not $key) { Write-Error 'GROQ_API_KEY is not set in the user environment'; exit 1 }

$manifest = [ordered]@{
    apiVersion = 'drome/v0'
    kind       = 'Secret'
    metadata   = [ordered]@{ name = 'groq'; version = 1 }
    spec       = @{ value = $key }
} | ConvertTo-Json -Compress -Depth 4

$manifest | ssh -o BatchMode=yes homelab '~/drome-uc/bin/drome apply /dev/stdin'
exit $LASTEXITCODE
