<#
  Shared ISCC (Inno Setup compiler) helper. Dot-source this file, do not run it.

  Why this exists
  ---------------
  Inno Setup writes the setup EXE early in a compile, then stamps its resources
  (version info / manifest) as the very last step through
  BeginUpdateResource / EndUpdateResource.  If anything holds a handle to that
  EXE at that moment, the compile aborts with:

      Resource update error: EndUpdateResource failed, try excluding the
      Output folder from your antivirus software (110)

  110 is ERROR_OPEN_FAILED: the EXE could not be reopened for writing.  The
  usual holder is antivirus real-time scanning of the freshly written EXE
  (Windows Defender included), a sync/backup agent, an Explorer preview or
  thumbnail handler, or a still-running instance of the previous setup.

  By then the .bin payload slices are already complete, so the failure is
  almost always transient and a retry after the lock clears succeeds.  Losing a
  5-20 minute compile to a sub-second antivirus scan is not acceptable, hence
  Invoke-IsccCompile.
#>

function Wait-OutputFileUnlocked {
  <#
    Waits until Path can be opened for read/write with no sharing, i.e. until
    no other process holds a handle to it. Returns $true when the file is free
    (or does not exist) and $false when the timeout expired first.
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Path,
    [int]$TimeoutSeconds = 30
  )

  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $true }

  $deadline = (Get-Date).AddSeconds([Math]::Max(0, $TimeoutSeconds))
  while ($true) {
    try {
      $stream = [System.IO.File]::Open(
        $Path,
        [System.IO.FileMode]::Open,
        [System.IO.FileAccess]::ReadWrite,
        [System.IO.FileShare]::None)
      $stream.Dispose()
      return $true
    } catch {
      if ((Get-Date) -ge $deadline) { return $false }
      Start-Sleep -Milliseconds 500
    }
  }
}

function Test-DefenderExclusion {
  <#
    Returns $true when Path is covered by a Windows Defender exclusion,
    $false when Defender is queryable and Path is not covered, and $null when
    the state cannot be determined (Defender disabled, policy managed, or the
    ConfigDefender module unavailable).
  #>
  param([Parameter(Mandatory = $true)][string]$Path)

  try {
    if (-not (Get-Command -Name 'Get-MpPreference' -ErrorAction Stop)) { return $null }
    $exclusions = @((Get-MpPreference -ErrorAction Stop).ExclusionPath)
  } catch {
    return $null
  }

  $normalized = [System.IO.Path]::GetFullPath($Path).TrimEnd('\') + '\'
  foreach ($entry in $exclusions) {
    if ([string]::IsNullOrWhiteSpace($entry)) { continue }
    try {
      $expanded = [Environment]::ExpandEnvironmentVariables([string]$entry)
      $candidate = [System.IO.Path]::GetFullPath($expanded).TrimEnd('\') + '\'
    } catch {
      continue
    }
    if ($normalized.StartsWith($candidate, [System.StringComparison]::OrdinalIgnoreCase)) {
      return $true
    }
  }
  return $false
}

function Get-IsccLockGuidance {
  param(
    [string]$OutputExe,
    [string]$ResumeHint
  )

  $lines = @(
    'Windows reported error 110 (ERROR_OPEN_FAILED): the setup EXE could not be opened',
    'for the final version-info/manifest write. The payload itself was already',
    'written, so nothing else about the build is wrong.',
    '',
    'Typical holders of that file handle: Windows Defender (or another antivirus)',
    'scanning the freshly written EXE, a sync/backup agent, Explorer preview, or a',
    'previous setup instance that is still running.',
    '',
    'Exclude the output folders from Windows Defender (elevated PowerShell), then',
    'retry - this removes the usual cause instead of racing it:'
  )
  if ($OutputExe) {
    $dir = Split-Path -Parent $OutputExe
    $lines += ("    Add-MpPreference -ExclusionPath '{0}'" -f $dir)
    $lines += ("    Add-MpPreference -ExclusionPath '{0}'" -f (Split-Path -Parent $dir))
  }
  if ($ResumeHint) {
    $lines += ''
    $lines += 'Then rebuild just that stack:'
    $lines += ("    {0}" -f $ResumeHint)
  }
  return ($lines -join [Environment]::NewLine)
}

function Invoke-IsccRaw {
  <#
    Runs ISCC once and returns @{ ExitCode; Lines; Captured }.

    Output is echoed live. Lines is only populated when this host is allowed to
    capture native output; restricted hosts (sandboxes that block the .NET
    stdout pipe) fall back to a plain invocation with inherited stdio, in which
    case Captured is $false and the caller cannot classify the failure.
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Iscc,
    [Parameter(Mandatory = $true)][string[]]$Arguments
  )

  $lines = New-Object System.Collections.Generic.List[string]
  try {
    & $Iscc @Arguments 2>&1 | ForEach-Object {
      if ($null -ne $_) {
        $lines.Add([string]$_)
        Write-Host $_
      }
    }
    return @{ ExitCode = $LASTEXITCODE; Lines = $lines; Captured = $true }
  } catch {
    # Only the host refusing the stdout pipe is recoverable here; a real
    # PowerShell failure (for example a strict $PSNativeCommandUseErrorActionPreference
    # turning ISCC's stderr into a terminating error) must not run ISCC twice.
    if ($_.CategoryInfo.Category -ne [System.Management.Automation.ErrorCategory]::ResourceUnavailable) {
      throw
    }
    Write-Host ("Output capture unavailable in this host ({0}); running ISCC directly." -f $_.Exception.Message) -ForegroundColor DarkGray
    & $Iscc @Arguments
    return @{ ExitCode = $LASTEXITCODE; Lines = $lines; Captured = $false }
  }
}

function Invoke-IsccCompile {
  <#
    Runs ISCC and returns nothing on success.

    On the EndUpdateResource lock failure it waits for the output EXE to be
    released and retries up to Attempts times. Any other compiler failure, and
    an exhausted retry budget, throws with actionable guidance.
  #>
  param(
    [Parameter(Mandatory = $true)][string]$Iscc,
    [Parameter(Mandatory = $true)][string[]]$Arguments,
    [string]$OutputExe,
    [string]$ResumeHint,
    [int]$Attempts = 3
  )

  if ($Attempts -lt 1) { $Attempts = 1 }

  for ($attempt = 1; $attempt -le $Attempts; $attempt++) {
    $run = Invoke-IsccRaw -Iscc $Iscc -Arguments $Arguments
    $exitCode = $run.ExitCode

    if ($exitCode -eq 0) { return }

    if (-not $run.Captured) {
      throw "ISCC compile failed (exit code $exitCode)"
    }

    $text = ($run.Lines -join [Environment]::NewLine)
    $resourceLock = $text -match 'EndUpdateResource|Resource update error'

    if (-not $resourceLock) {
      throw "ISCC compile failed (exit code $exitCode)"
    }

    if ($attempt -ge $Attempts) {
      $prefix = "ISCC could not stamp the setup EXE resources after $attempt attempt(s)."
      throw ($prefix + [Environment]::NewLine + (Get-IsccLockGuidance -OutputExe $OutputExe -ResumeHint $ResumeHint))
    }

    Write-Warning ("ISCC hit the EndUpdateResource lock (attempt {0}/{1}); the output EXE is held by another process." -f $attempt, $Attempts)
    if ($OutputExe) {
      if (-not (Wait-OutputFileUnlocked -Path $OutputExe -TimeoutSeconds 30)) {
        Write-Warning ("'{0}' is still locked after 30s; retrying anyway." -f $OutputExe)
      }
    }
    Start-Sleep -Seconds 5
    Write-Host ("Retrying ISCC compile (attempt {0}/{1})..." -f ($attempt + 1), $Attempts) -ForegroundColor Yellow
  }
}

