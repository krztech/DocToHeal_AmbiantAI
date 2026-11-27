# Build a zip of the code only (no .env, no patient data, no recordings, no voice prints, no models).
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$out = Join-Path $root '..\scribe_code.zip'
if (Test-Path $out) { Remove-Item $out }
$skip = '\\(\.env|api_data|voice_data|test_recordings|test_recordings_pinned|metrics|output|eval_audio|knowledge|__pycache__|\.venv|formulary)\\|\.env$|\.log$|\.webm$|\.wav$|\.mp3$|\.m4a$'
$files = Get-ChildItem $root -Recurse -File | Where-Object { $_.FullName -notmatch $skip -or $_.Name -eq '.env.example' }
Compress-Archive -Path $files.FullName -DestinationPath $out
'{0} files -> {1}' -f $files.Count, (Resolve-Path $out)
