@echo off
rem Starts the scribe API on port 4011. Settings are read from .env in this folder (SCRIBE_API_KEY, HF_TOKEN, SCRIBE_HOST).
rem Default host: this PC only. For Tailscale: SCRIBE_HOST=<your tailscale IP> (from `tailscale ip`) in .env.
rem Use ONE worker: job state is in memory and the GPU is shared.
if exist "%~dp0.env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%~dp0.env") do set "%%A=%%B"
)
if "%SCRIBE_API_KEY%"=="" (
  echo Set SCRIBE_API_KEY first, in .env or for example: set SCRIBE_API_KEY=your-long-secret
  exit /b 1
)
if "%SCRIBE_HOST%"=="" set SCRIBE_HOST=127.0.0.1
cd /d "%~dp0"
uvicorn api:app --host %SCRIBE_HOST% --port 4011
