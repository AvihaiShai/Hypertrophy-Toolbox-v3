<#
PreToolUse guard for Bash/PowerShell tool calls.

Outcomes (Claude Code PreToolUse contract):
  deny  -> exit 2. The ONLY exit code that blocks. Every other code, including
           1, is non-blocking, so any internal failure here must also exit 2.
  allow -> exit 0, silent.

Profiles:
  agent (default) - blocks subagent pushes, merges and git rm.
  main            - no subagent restrictions unless the payload has agent_id.

THIS FILE MUST STAY PURE ASCII AND KEEP ITS UTF-8 BOM.
Windows PowerShell 5.1 decodes a BOM-less .ps1 as CP1252. A UTF-8 em dash
(E2 80 94) then becomes U+201D, which PowerShell accepts as a string delimiter,
producing a parser error, exit code 1, and a guard that silently fails open.
tests/test_guard_destructive_command.py pins this.

Both profiles reject MSYS overrides, unconverted drive paths and inputs the
guard cannot classify. Push and git rm have separate dry-run grammars. xargs
in the same segment can append unseen arguments and invalidate that proof.
Project permission rules apply separately to selected destructive commands.

Drive-token rule: a POSIX drive path such as /d/x that reaches a native
Windows program unconverted resolves against the root of the CURRENT drive
(from cwd D: it becomes D:\d\x), so the output lands somewhere nobody meant.
A drive token is /<letter>/<segment> (or /<letter>//<segment>) at a path
boundary, or attached to a short option (-D/d/x, -Path:/d/x). It denies in
every profile and mode wherever nothing is known to convert it: anywhere in
a PowerShell-tool command or a payload whose tool_name is not exactly Bash;
in a python -c / node -e code body, a powershell / pwsh -Command or cmd /c
body, a heredoc or here-string; and in a Bash word where MSYS does not
convert it (only offset 0, NAME=, --opt= and an attached -X or -X: convert).
Drive-qualified paths (D:/x, D:\x) never match; nor do cmd switches written
apart (/s /q), URLs or relative paths. The refusal names the token and, for
a drive-letter cwd, the path it resolves to. This is a textual check:
scripts read from files and paths built at run time are not seen. Design:
docs/msys_destination_validation/PLANNING.md.

Contract: confidently classified, or denied. Syntax this guard cannot parse
(unbalanced quoting, base64 -EncodedCommand, nesting past depth 4) denies.
So does syntax it does not model (#997): a Bash backtick outside single
quotes, escaped or not; a PowerShell here-string that holds a quote of its
opener's kind (ASCII or typographic) or, in the expandable form, any $ or
backtick; and a cmd /c or /k body that holds an apostrophe or a backtick.
That extends to this script's own arguments and to the payload: a malformed
-GuardProfile registration and every string field of tool_input except
description are classified, never ignored.

The guard tokenizes with quote awareness, strips wrapper prefixes and their
options, resolves the git subcommand past global options, follows delegated
execution and evaluates every position of every segment before deciding.

Two deliberate limitations, documented so they are not mistaken for oversights:

  * Script FILES are not gated. `bash run.sh` and `powershell -File x.ps1` run
    contents this guard cannot read, but so do `python foo.py`, `node x.js` and
    `npm run x`. Gating only the two shells would break this repo's own
    scripts/*.ps1 tooling and buy consistency of appearance, not of protection.
  * Only two shell grammars are modelled, and only partially. This is a speed
    bump in front of honest mistakes, backed by the deny list in
    .claude/settings.json. It is not a sandbox and must not be described as one.
#>
# Deliberately no param() block. A typed [string] parameter cannot be used
# here: PowerShell raises a parameter-binding error for `-GuardProfile` with no
# value BEFORE the script body runs, exits 1, and exit 1 is non-blocking under
# the PreToolUse contract -- so a malformed registration made the guard fail
# OPEN, with no opportunity to catch it. Parsing $args keeps every malformed
# form on the fail-closed path. It also removes the positional binding that let
# a bare `main` argument select the permissive profile.
$ErrorActionPreference = 'Stop'

# Wrappers that delegate to the real command.
$prefixes = @('sudo', 'doas', 'command', 'time', 'nice', 'nohup', 'env', 'builtin', 'exec', 'setsid')
# Wrapper options that consume a following value token.
$prefixValueFlags = @('-u', '-g', '-p', '-C', '-t', '-r', '-h', '--user', '--group', '--prompt', '--chdir')

# git global options consumed before the subcommand.
$gitOptsWithValue = @('-C', '-c', '--git-dir', '--work-tree', '--namespace', '--exec-path', '--config-env')
$gitOptsBare = @('--no-pager', '--paginate', '--bare', '--literal-pathspecs', '--no-replace-objects', '--no-optional-locks')

# Programs that execute a command string given to them. Their argument has to be
# scanned too, or `sh -c "git push"` reads as a harmless call to `sh`.
$posixShells = @('sh', 'bash', 'zsh', 'dash', 'ksh', 'ash')
$psShells = @('powershell', 'pwsh')
# xargs takes a plain command and has its own argument scan.
$shellDelegators = $posixShells + $psShells + @('cmd', 'eval')
$maxDelegationDepth = 4

# Fields that may carry an executable command, in preference order.
$commandFields = @('command', 'script', 'code', 'cmd', 'input')

# Disabling MSYS argument conversion can turn a Windows path passed to Git into
# an unrelated POSIX path. Deny observable attempts to set or export either
# escape hatch, while leaving reads and documentation/search text alone.
$blockedEnvironmentNames = @('MSYS_NO_PATHCONV', 'MSYS2_ARG_CONV_EXCL')
$textInspectionCommands = @('echo', 'printf', 'write-output', 'out-string', 'rg',
    'grep', 'git-grep', 'select-string', 'findstr')
$commandPositionMarkers = @('then', 'do', 'else', 'if', 'while', 'until', '{', '(')

function Test-BlockedEnvironmentName([string]$name) {
    return $blockedEnvironmentNames -contains $name.Trim().ToUpperInvariant()
}

function Get-EnvironmentAssignmentName([string]$token) {
    $mutation = '(?:[-+*/%&|^]?=|<<=|>>=|\?\?=|\+\+|--)'
    if ($token -match ('^([A-Za-z_][A-Za-z0-9_]*)' + $mutation)) { return $matches[1] }
    if ($token -match ('^\$\{?env:([A-Za-z_][A-Za-z0-9_]*)\}?' + $mutation)) { return $matches[1] }
    if ($token -match '^(?:\+\+|--)\$\{?env:([A-Za-z_][A-Za-z0-9_]*)\}?$') { return $matches[1] }
    return $null
}

function Test-EnvironmentMutation([string[]]$tokens, [string]$printable) {
    if ($tokens.Count -eq 0) { return $null }

    $head = Get-BareName $tokens[0]
    if ($textInspectionCommands -contains $head) { return $null }
    if ($head -eq 'git' -and $tokens.Count -gt 1 -and $tokens[1].ToLowerInvariant() -eq 'grep') {
        return $null
    }

    # POSIX assignment words are executable only at the start of a simple
    # command (possibly behind wrappers), not as arguments to `echo` or `rg`.
    $i = 0
    while ($i -lt $tokens.Count) {
        $assignmentName = Get-EnvironmentAssignmentName $tokens[$i]
        if ($null -ne $assignmentName) {
            if (Test-BlockedEnvironmentName $assignmentName) {
                return @{ Decision = 'deny'; Reason = "MSYS path-conversion override assignment: $printable" }
            }
            $i++
            continue
        }
        $wrapper = Get-BareName $tokens[$i]
        if ($prefixes -notcontains $wrapper) { break }
        $i++
        while ($i -lt $tokens.Count -and $tokens[$i] -match '^-') {
            if ($prefixValueFlags -contains $tokens[$i]) { $i += 2 } else { $i++ }
        }
    }

    for ($i = 0; $i -lt $tokens.Count; $i++) {
        $token = $tokens[$i]
        $verb = Get-BareName $token
        $rest = @()
        if ($i + 1 -lt $tokens.Count) { $rest = @($tokens[($i + 1)..($tokens.Count - 1)]) }

        # A direct assignment may follow shell control syntax that this partial
        # parser deliberately does not otherwise model.
        $assignmentName = Get-EnvironmentAssignmentName $token
        if ($null -ne $assignmentName -and (Test-BlockedEnvironmentName $assignmentName)) {
            if ($i -eq 0 -or $commandPositionMarkers -contains $tokens[$i - 1].ToLowerInvariant()) {
                return @{ Decision = 'deny'; Reason = "MSYS path-conversion override assignment: $printable" }
            }
        }

        # PowerShell permits whitespace around the assignment operator.
        if ($token -match '^\$\{?env:([A-Za-z_][A-Za-z0-9_]*)\}?$' -and
            (Test-BlockedEnvironmentName $matches[1]) -and $rest.Count -gt 0 -and
            $rest[0] -match '^(?:[-+*/%&|^]?=|<<=|>>=|\?\?=|\+\+|--)$') {
            return @{ Decision = 'deny'; Reason = "MSYS path-conversion override assignment: $printable" }
        }

        if ($verb -eq 'env') {
            $j = 0
            while ($j -lt $rest.Count) {
                if ($rest[$j] -match '^-' ) {
                    if ($prefixValueFlags -contains $rest[$j]) { $j += 2 } else { $j++ }
                    continue
                }
                $name = Get-EnvironmentAssignmentName $rest[$j]
                if ($null -eq $name) { break }
                if (Test-BlockedEnvironmentName $name) {
                    return @{ Decision = 'deny'; Reason = "env sets an MSYS path-conversion override: $printable" }
                }
                $j++
            }
        }

        if ($verb -eq 'export') {
            foreach ($candidate in $rest) {
                $name = Get-EnvironmentAssignmentName $candidate
                if ($null -eq $name) {
                    if ($rest -contains '-p' -or $rest -contains '--print' -or $rest -contains '-n') { continue }
                    $name = $candidate
                }
                if (Test-BlockedEnvironmentName $name) {
                    return @{ Decision = 'deny'; Reason = "export exposes an MSYS path-conversion override: $printable" }
                }
            }
        }

        if ($verb -eq 'set' -and $rest.Count -gt 0) {
            if ($rest[0] -eq '/a') {
                # cmd arithmetic permits spaces around operators and several
                # assignments in one comma-separated expression.
                $arithmetic = ($rest | Select-Object -Skip 1) -join ' '
                foreach ($assignment in [regex]::Matches($arithmetic,
                    '(?:^|[,(\s])([A-Za-z_][A-Za-z0-9_]*)\s*(?:[-+*/%&|^]?=|<<=|>>=|\+\+|--)')) {
                    if (Test-BlockedEnvironmentName $assignment.Groups[1].Value) {
                        return @{ Decision = 'deny'; Reason = "cmd arithmetic changes an MSYS path-conversion override: $printable" }
                    }
                }
            }
            foreach ($candidate in $rest) {
                if ($candidate -match '^/[ap]$') { continue }
                $name = Get-EnvironmentAssignmentName $candidate
                if ($null -ne $name -and (Test-BlockedEnvironmentName $name)) {
                    return @{ Decision = 'deny'; Reason = "cmd set changes an MSYS path-conversion override: $printable" }
                }
            }
        }

        if ($verb -eq 'setx') {
            foreach ($candidate in $rest) {
                if (Test-BlockedEnvironmentName $candidate) {
                    return @{ Decision = 'deny'; Reason = "setx persists an MSYS path-conversion override: $printable" }
                }
            }
        }

        if (@('set-item', 'new-item', 'set-content', 'add-content', 'si', 'ni', 'sc', 'ac') -contains $verb) {
            foreach ($candidate in $rest) {
                if ($candidate -match '^(?:env:|environment::)[\\/]?([A-Za-z_][A-Za-z0-9_]*)$' -and
                    (Test-BlockedEnvironmentName $matches[1])) {
                    return @{ Decision = 'deny'; Reason = "PowerShell environment provider changes an MSYS path-conversion override: $printable" }
                }
            }
        }

        if ($token -match '^\[(?:System\.)?Environment\]::SetEnvironmentVariable' -and
            (($tokens[$i..($tokens.Count - 1)] -join ' ') -match
                '(MSYS_NO_PATHCONV|MSYS2_ARG_CONV_EXCL)')) {
            return @{ Decision = 'deny'; Reason = ".NET sets an MSYS path-conversion override: $printable" }
        }
    }
    return $null
}

function Get-CommandShell($toolName) {
    # The host running this guard says nothing about the command language.
    if ($toolName -is [string] -and $toolName -cin @('Bash', 'PowerShell')) { return $toolName }
    return 'Unknown'
}

function Test-QuoteEscape([char]$ch, [char]$next, [char]$quote, [string]$shell) {
    # Consume pairs from the left. Only an odd run escapes the next quote.
    # Bash double quotes leave a backslash before an apostrophe intact.
    if ($quote -eq "'" -or -not (($shell -eq 'Bash' -and $ch -eq '\') -or
        ($shell -eq 'PowerShell' -and $ch -eq '`'))) { return $false }
    if ($next -eq $ch -or $next -eq '"') { return $true }
    # A literal dollar must not open a substitution across quote boundaries.
    if ($quote -eq '"') { return $next -eq '$' }
    return $next -eq "'" -or $next -eq '(' -or $next -eq ')'
}

function Read-BashAnsiQuote([string]$text, [int]$start) {
    # $'...' is a single literal, including any separators or $(...) in it.
    # Consume escape pairs before looking for the closing apostrophe. Only
    # decode values we can pass faithfully to a delegated shell.
    $value = New-Object System.Text.StringBuilder
    for ($i = $start + 2; $i -lt $text.Length; $i++) {
        $ch = $text[$i]
        if ($ch -eq "'") { return @{ End = $i; Value = $value.ToString() } }
        if ($ch -eq '\') {
            $i++
            if ($i -ge $text.Length) { break }
            $ch = $text[$i]
            switch -CaseSensitive ($ch) {
                "'" { }
                '"' { }
                '\' { }
                'n' { $ch = "`n" }
                'r' { $ch = "`r" }
                't' { $ch = "`t" }
                default { return @{ Error = "unsupported ANSI-C escape; the command cannot be classified: $text" } }
            }
        }
        [void]$value.Append($ch)
    }
    return @{ Error = "unbalanced quoting; the command cannot be classified: $text" }
}

# Ends the backtick, here-string and cmd refusals (#997). A command moved into
# a script file is outside what this guard can read, so none of the three may
# offer one as a way to run it. A file is offered for literal text only (a
# message or a body). tests/test_guard_destructive_command.py pins each text.
$stopAndReport = 'Do not move the command into a script file or another wrapper to avoid this check; stop and report it'

# PowerShell also takes these typographic quotes as string delimiters, and any
# of them closes a here-string. Built from code points: this file is ASCII.
$hereStringSingles = "'" + [char]0x2018 + [char]0x2019 + [char]0x201A + [char]0x201B
$hereStringDoubles = '"' + [char]0x201C + [char]0x201D + [char]0x201E
$hereStringQuotes = $hereStringSingles + $hereStringDoubles

function Get-HereStringRefusal([string]$after, [char]$opener, [string]$shell) {
    # $after follows @' or @". Quote characters are literal inside a
    # here-string, but the scan toggles on each one. It reads the here-string
    # as PowerShell does only when the first quote after the header is the
    # closing delimiter: the opener itself, at the start of a line, before @.
    # An expandable body is refused for any $ or backtick: ${ runs on to its }
    # across the closing delimiter, and a backtick before the line break hides
    # that delimiter from PowerShell. What is left is literal text.
    # Returns $null when there is no header or the two readings agree.
    if ($after -notmatch '\A[^\S\r\n]*[\r\n]') { return $null }
    $family = $hereStringSingles
    if ($hereStringDoubles.IndexOf($opener) -ge 0) { $family = $hereStringDoubles }
    $close = $after.IndexOfAny($family.ToCharArray())
    if ($shell -eq 'PowerShell' -and $opener -in @("'", '"') -and $close -gt 0 -and
        $after[$close] -eq $opener -and $after[$close - 1] -in @("`r", "`n") -and
        $after[$close + 1] -eq '@' -and
        -not ($opener -eq '"' -and $after.Substring(0, $close) -match '[$`]')) { return $null }
    return 'here-string cannot be classified. For literal text, pass it from a file with -F or --body-file. A here-string is accepted only in a PowerShell command, with ASCII quote delimiters, with no quote of its delimiter''s kind (ASCII or typographic) in the body, and with no $ or backtick in the expandable form. ' + $stopAndReport
}

function Split-Segments([string]$text, [string]$shell, [switch]$DriveWords) {
    # Quote-aware split into segments (on unquoted ; && || | & newline) and
    # tokens (on unquoted whitespace). Quote characters are removed, so a
    # quoted executable path containing spaces survives as one token.
    $segments = New-Object System.Collections.ArrayList
    $tokens = New-Object System.Collections.ArrayList
    $buffer = New-Object System.Text.StringBuilder
    $quote = [char]0
    # Empty arguments occupy positions. In git push -o "" --dry-run,
    # dropping the empty value would hide the dry-run flag.
    # A nested function can mutate a shared hashtable property, whereas
    # assigning to a parent-scope variable would create a local copy.
    $quoted = @{ Seen = $false }

    function Complete-Token {
        if ($buffer.Length -gt 0 -or $quoted.Seen) {
            [void]$tokens.Add($buffer.ToString())
            [void]$buffer.Clear()
            $quoted.Seen = $false
        }
    }
    function Complete-Segment {
        Complete-Token
        if ($tokens.Count -gt 0) {
            [void]$segments.Add(@($tokens.ToArray()))
            [void]$tokens.Clear()
        }
    }

    # Each $(...) has its own quote context. Save the enclosing quote and
    # parenthesis count, even for a substitution inside another double quote.
    # Scan each outermost body separately, preserving the original source for
    # that scan. Only the drive rule drops spans when measuring word offsets.
    $spans = New-Object System.Collections.ArrayList
    $parents = New-Object System.Collections.Stack
    $continuation = if ($shell -eq 'PowerShell') { '`' } else { '\' }
    $ambiguous = $false
    $level = 0
    for ($characterIndex = 0; $characterIndex -lt $text.Length; $characterIndex++) {
        $ch = $text[$characterIndex]
        $next = $text[$characterIndex + 1]
        # #997: these two rules only refuse. They never change how accepted
        # text is read, so they cannot open a new way past the scan below.
        if ($ch -eq '`' -and $quote -ne "'") {
            # A Bash backtick body is a command this scan would not classify.
            if ($shell -eq 'Bash') {
                return @{ Backtick = $true; Error = 'backtick command substitution cannot be classified. Write a substitution as $(...) so it is checked. For literal text, use single quotes or pass it from a file with -F or --body-file. ' + $stopAndReport + ': ' + $text }
            }
            if ($shell -eq 'Unknown') { $ambiguous = $true }
        }
        if ($ch -eq '@' -and $quote -eq [char]0 -and $null -ne $next -and
            $shell -in @('PowerShell', 'Unknown') -and $hereStringQuotes.IndexOf($next) -ge 0) {
            $refusal = Get-HereStringRefusal $text.Substring($characterIndex + 2) $next $shell
            if ($refusal) { return @{ Error = "$refusal`: $text" } }
        }
        $escape = $ch -eq '\' -or $ch -eq '`'
        if ($shell -eq 'Unknown' -and $escape -and $quote -ne "'" -and
            ($next -eq '"' -or ($next -eq '$' -and $text[$characterIndex + 2] -eq '(') -or
            ($quote -eq [char]0 -and $next -in @("'", '(', ')')))) {
            # The old literal reading can balance yet hide a separator.
            $ambiguous = $true
        }
        $doubled = $shell -eq 'PowerShell' -and $ch -eq $quote -and $next -eq $quote
        if ($doubled -or ($escape -and $null -ne $next -and (Test-QuoteEscape $ch $next $quote $shell))) {
            if ($parents.Count -eq 0) { [void]$buffer.Append($next) }
            $characterIndex++
            continue
        }
        # Only an unpaired escape continues the line. Keep single-quoted
        # newlines for the next shell to read. A continuation can even
        # fall between the dollar and the opening delimiter of $(...) or $'...'.
        if ($ch -eq $continuation -and $quote -ne "'") {
            if ($next -eq "`n") { $characterIndex++; continue }
            if ($next -eq "`r" -and $text[$characterIndex + 2] -eq "`n") { $characterIndex += 2; continue }
        }
        if ($ch -eq '$') { $dollarIndex = $characterIndex }
        if ($ch -eq '$' -and $next -eq $continuation -and $quote -ne "'") {
            $rest = $text.Substring($characterIndex + 1)
            if ($rest -match ('^(?:' + [regex]::Escape($continuation) + '\r?\n)+(?=[(''])')) {
                $characterIndex += $matches[0].Length
                $next = $text[$characterIndex + 1]
            }
        }
        if ($quote -eq [char]0 -and $ch -eq '$' -and $next -eq "'" -and $shell -in @('Bash', 'Unknown')) {
            # An escaped dollar or the tail of $$ need not be an opener.
            if ($shell -eq 'Unknown' -or ($dollarIndex -gt 0 -and $text[$dollarIndex - 1] -in @('\', '$'))) {
                return @{ Error = "ambiguous ANSI-C quoting; the command cannot be classified: $text" }
            }
            $literal = Read-BashAnsiQuote $text $characterIndex
            if ($literal.Error) { return $literal }
            if ($parents.Count -eq 0) {
                [void]$buffer.Append($literal.Value)
                $quoted.Seen = $true
            }
            $characterIndex = $literal.End
            continue
        }
        if ($ch -eq '$' -and $next -eq '(' -and $quote -ne "'") {
            $parents.Push(@{ Start = $characterIndex + 2; Quote = $quote; Level = $level })
            $quote = [char]0
            $level = 1
            $characterIndex++
            continue
        }
        if ($quote -ne [char]0) {
            if ($ch -eq $quote) { $quote = [char]0 }
            elseif ($parents.Count -eq 0) { [void]$buffer.Append($ch) }
            continue
        }
        if ($ch -eq '"' -or $ch -eq "'") {
            $quote = $ch
            if ($parents.Count -eq 0) { $quoted.Seen = $true }
            continue
        }
        if ($parents.Count -gt 0) {
            if ($ch -eq '(') { $level++ }
            if ($ch -eq ')') { $level-- }
            if ($level -eq 0) {
                $parent = $parents.Pop()
                $quote = $parent.Quote
                $level = $parent.Level
                if ($parents.Count -eq 0) {
                    $body = $text.Substring($parent.Start, $characterIndex - $parent.Start)
                    [void]$spans.Add($body)
                    if (-not $DriveWords) { [void]$buffer.Append('$(').Append($body).Append(')') }
                }
            }
            continue
        }
        # Preserve cmd arithmetic compound operators long enough to classify
        # their assignment target; the shell boundary otherwise splits & and |.
        if (($ch -eq '&' -or $ch -eq '|') -and $characterIndex + 1 -lt $text.Length -and
            $text[$characterIndex + 1] -eq '=' -and $tokens.Count -ge 2 -and
            (Get-BareName $tokens[0]) -eq 'set' -and $tokens[1] -eq '/a') {
            [void]$buffer.Append($ch)
            continue
        }
        if ($ch -eq ';' -or $ch -eq '&' -or $ch -eq '|' -or $ch -eq "`n" -or $ch -eq "`r") {
            Complete-Segment
            continue
        }
        if ([char]::IsWhiteSpace($ch)) { Complete-Token; continue }
        [void]$buffer.Append($ch)
    }
    if ($parents.Count -gt 0) { return @{ Error = 'unbalanced command substitution' } }
    if ($quote -ne [char]0) { return @{ Error = "unbalanced quoting; the command cannot be classified: $text" } }
    if ($ambiguous) { return @{ Error = "ambiguous quoting without a known shell: $text" } }
    Complete-Segment
    return @{ Segments = $segments.ToArray(); Spans = $spans.ToArray() }
}

function Get-BareName([string]$token) {
    $name = $token
    if ($name.Contains('/') -or $name.Contains('\')) {
        $name = $name.Substring([Math]::Max($name.LastIndexOf('/'), $name.LastIndexOf('\')) + 1)
    }
    return ($name -replace '\.(exe|cmd|bat|ps1)$', '').ToLowerInvariant()
}

function Remove-Wrappers([string[]]$tokens) {
    $i = 0
    while ($i -lt $tokens.Count) {
        $t = $tokens[$i]
        if ($t -match '^[A-Za-z_][A-Za-z0-9_]*=') { $i++; continue }
        if ($prefixes -notcontains (Get-BareName $t)) { break }
        $i++
        while ($i -lt $tokens.Count -and $tokens[$i] -match '^-') {
            if ($prefixValueFlags -contains $tokens[$i]) { $i += 2 } else { $i++ }
        }
    }
    if ($i -ge $tokens.Count) { return @() }
    return @($tokens[$i..($tokens.Count - 1)])
}

function Test-DryRun([string[]]$tokens) {
    foreach ($t in $tokens) {
        if ($t -match '^(--dry-run|--whatif|-WhatIf|-n)$') { return $true }
    }
    return $false
}

function Test-GitRmDryRun([string[]]$rmArgs) {
    # git rm options, transcribed from git-rm(1) (git 2.55): -f/--force,
    # -n/--dry-run, -r, --cached, --ignore-unmatch, --sparse, -q/--quiet,
    # --pathspec-from-file=<file>, --pathspec-file-nul, and --no- negations
    # of the long forms. Test-DryRun cannot be used, because a bare -n
    # anywhere satisfies it:
    #   git rm -n --no-dry-run x  (last flag wins: removes)
    #   git rm -- -n              (-n is a path after --: removes)
    # Options may follow a pathspec until -- or --end-of-options, so every
    # token before those is read. $true means PROVEN dry run. A proven real
    # removal and anything unrecognised both return $false: an abbreviated
    # long option (--dry), an unknown flag, --pathspec-from-file (its value
    # may be the next token), and any path the shell may rewrite before git
    # sees it. The tokenizer keeps \ ` $ { } * ? [ ~ and commas, so
    # `git rm -n x \--no-dry-run` or PowerShell `git rm -n x,--no-dry-run`
    # would otherwise read as a path while git receives --no-dry-run.
    $dry = $false
    foreach ($t in $rmArgs) {
        if ($t -ceq '--' -or $t -ceq '--end-of-options') { return $dry }
        if ($t -ceq '--dry-run') { $dry = $true }
        elseif ($t -ceq '--no-dry-run') { $dry = $false }
        elseif ($t -cmatch '^--(no-)?(force|cached|ignore-unmatch|sparse|quiet|pathspec-file-nul)$') { }
        elseif ($t -cmatch '^-[fnrq]+$') {
            if ($t -cmatch 'n') { $dry = $true }
        }
        elseif ($t.StartsWith('-')) { return $false }
        elseif ($t -cnotmatch '^[A-Za-z0-9._/:+][A-Za-z0-9._/:@+=-]*$') { return $false }
    }
    return $dry
}

# git push option grammar, transcribed from `git push -h` (git 2.55).
# Keep the complete option list to resolve abbreviations and distinguish a
# dry-run flag from an option value. Unknown or ambiguous options fail closed.
$pushLongNames = @(
    'verbose', 'quiet', 'repo', 'all', 'branches', 'mirror', 'delete', 'tags',
    'dry-run', 'porcelain', 'force', 'force-with-lease', 'force-if-includes',
    'recurse-submodules', 'thin', 'receive-pack', 'exec', 'set-upstream',
    'progress', 'prune', 'verify', 'follow-tags', 'signed', 'atomic',
    'push-option', 'ipv4', 'ipv6',
    'no-verbose', 'no-quiet', 'no-repo', 'no-all', 'no-branches', 'no-mirror',
    'no-delete', 'no-tags', 'no-dry-run', 'no-porcelain', 'no-force',
    'no-force-with-lease', 'no-force-if-includes', 'no-recurse-submodules',
    'no-thin', 'no-receive-pack', 'no-exec', 'no-set-upstream', 'no-progress',
    'no-prune', 'no-verify', 'no-follow-tags', 'no-signed', 'no-atomic',
    'no-push-option')
# Options whose value is the FOLLOWING token when written without '='. The
# optional-argument options (--force-with-lease, --signed) are deliberately
# absent: they bind a value only with '=', so written alone they consume nothing.
$pushValueNames = @('repo', 'receive-pack', 'exec', 'push-option',
    'recurse-submodules')
# -n changes the verdict and -o consumes a value. Other flags may be bundled.
$pushShortBare = 'vqu46df'

function Resolve-GitPushOption([string]$given) {
    # Git takes an exact match first, then a unique prefix.
    if ($pushLongNames -ccontains $given) { return $given }
    $candidates = @($pushLongNames | Where-Object { $_.StartsWith($given) })
    if ($candidates.Count -eq 1) { return $candidates[0] }
    return $null
}

function Get-GitPushParse([string[]]$pushArgs) {
    # git push [<options>] [<repository> [<refspec>...]]
    # Test-DryRun cannot be used for any of this. It matches a bare --dry-run or
    # -n token anywhere in the list, and all three of these defeat it:
    #   git push --dry-run --no-dry-run ...  last flag wins, so this PUSHES
    #   git push -o --dry-run ...            --dry-run is -o's value
    #   git push --repo --dry-run ...        likewise
    $state = @{
        Dry = $false; Parsed = $true; Unrecognised = ''
    }
    $i = 0
    while ($i -lt $pushArgs.Count) {
        $t = $pushArgs[$i]
        if ($t -ceq '--') { break }
        if ($t -cmatch '^--') {
            $given = $t.Substring(2)
            $attached = $false
            if ($given.Contains('=')) {
                $given = ($given -split '=', 2)[0]
                $attached = $true
            }
            $name = Resolve-GitPushOption $given
            if ($null -eq $name) {
                $state.Parsed = $false
                $state.Unrecognised = $t
                return $state
            }
            if ($name -ceq 'dry-run') { $state.Dry = $true }
            elseif ($name -ceq 'no-dry-run') { $state.Dry = $false }
            if (-not $attached -and ($pushValueNames -ccontains $name)) {
                # The value is the following token, whatever it looks like.
                if ($i + 1 -ge $pushArgs.Count) {
                    $state.Parsed = $false
                    $state.Unrecognised = $t
                    return $state
                }
                $i += 2
                continue
            }
            $i++
            continue
        }
        if ($t -cmatch '^-[A-Za-z0-9]') {
            $cluster = $t.Substring(1)
            $takesNextToken = $false
            for ($c = 0; $c -lt $cluster.Length; $c++) {
                $letter = [string]$cluster[$c]
                if ($letter -ceq 'n') { $state.Dry = $true; continue }
                if ($letter -ceq 'o') {
                    # -o wants a value: the rest of the cluster if there is one,
                    # otherwise the next token. Either way the cluster ends here.
                    if ($c -eq $cluster.Length - 1) { $takesNextToken = $true }
                    break
                }
                if ($pushShortBare.Contains($letter)) { continue }
                $state.Parsed = $false
                $state.Unrecognised = $t
                return $state
            }
            $i++
            if ($takesNextToken) {
                if ($i -ge $pushArgs.Count) {
                    $state.Parsed = $false
                    $state.Unrecognised = $t
                    return $state
                }
                $i++
            }
            continue
        }
        $i++
    }
    return $state
}

function Get-GitSubcommand([string[]]$tokens) {
    $i = 1
    while ($i -lt $tokens.Count) {
        $t = $tokens[$i]
        if ($t.Length -eq 0) { $i++; continue }
        if ($gitOptsWithValue -contains $t) { $i += 2; continue }
        if ($t -match '^(--git-dir|--work-tree|--namespace|--exec-path|--config-env)=') { $i++; continue }
        if ($gitOptsBare -contains $t) { $i++; continue }
        if ($t -match '^-') { $i++; continue }
        # Two statements: see the note in Get-Delegation about single-element
        # arrays unrolling to scalars through if-statement output.
        $rest = @()
        if ($i + 1 -lt $tokens.Count) { $rest = @($tokens[($i + 1)..($tokens.Count - 1)]) }
        return @{ Name = $t.ToLowerInvariant(); Rest = $rest }
    }
    return $null
}

function Get-VerbCandidates([string]$token) {
    # Both readings of the program name, because they disagree on escapes:
    # Bash treats the backslash in g\it as an escape. A Windows path parser
    # sees a directory separator. Check the basename under both readings.
    $candidates = New-Object System.Collections.ArrayList
    [void]$candidates.Add((Get-BareName $token))
    # Retain the conservative reading of a leading dollar in a verb.
    $bare = $token -replace '^\$', ''
    $unescaped = $bare -replace '\\', ''
    foreach ($form in @($bare, $unescaped)) {
        if ($form -ne $token) {
            [void]$candidates.Add((Get-BareName $form))
            [void]$candidates.Add($form.ToLowerInvariant())
        }
    }
    return $candidates.ToArray()
}

function Get-Delegation([string[]]$tokens, [string]$parentShell) {
    # Returns how to treat a program that runs another command:
    #   script -> the nested command string, to be scanned recursively
    #   deny   -> the nested command cannot be recovered (base64)
    #   $null  -> not a delegator
    $verbs = Get-VerbCandidates $tokens[0]
    $shell = $null
    foreach ($v in $verbs) {
        if ($shellDelegators -contains $v) { $shell = $v; break }
    }
    if ($null -eq $shell) { return $null }

    $printable = $tokens -join ' '
    # Assigned in two statements on purpose: `$x = if (...) { @($a[1..1]) }`
    # unrolls a one-element array to a scalar string through the if-statement's
    # output, after which $x[0] indexes a CHARACTER instead of the token.
    $rest = @()
    if ($tokens.Count -gt 1) { $rest = @($tokens[1..($tokens.Count - 1)]) }

    foreach ($t in $rest) {
        if ($t -match '^-{1,2}(e|enc|encoded|encodedcommand)$') {
            return @{ Kind = 'deny'; Reason = "base64-encoded shell command cannot be classified: $printable" }
        }
    }

    $flagIndex = -1
    for ($i = 0; $i -lt $rest.Count; $i++) {
        $t = $rest[$i]
        # `c` need not be last in the cluster: `bash -cl <script>` is valid.
        if ($posixShells -contains $shell -and $t -cmatch '^-[a-z]*c[a-z]*$') { $flagIndex = $i; break }
        if ($psShells -contains $shell -and $t -match '^-c[a-z]*$') { $flagIndex = $i; break }
        if ($shell -eq 'cmd' -and $t -match '^[/-][ck]$') { $flagIndex = $i; break }
    }

    if ($shell -eq 'eval') {
        if ($rest.Count -eq 0) { return $null }
        return @{ Kind = 'script'; Script = ($rest -join ' '); Shell = $parentShell }
    }
    if ($flagIndex -ge 0) {
        $nested = ''
        if ($flagIndex + 1 -lt $rest.Count) {
            $nested = (@($rest[($flagIndex + 1)..($rest.Count - 1)]) -join ' ')
        }
        # Empty quoted arguments now survive tokenization, so `sh -c ""` arrives
        # as an empty script rather than as a missing one. Both are the same
        # malformed call, and both deny.
        if ([string]::IsNullOrWhiteSpace($nested)) {
            return @{ Kind = 'deny'; Reason = "shell invoked with an empty command argument: $printable" }
        }
        if ($posixShells -contains $shell) { $shell = 'Bash' }
        elseif ($psShells -contains $shell) { $shell = 'PowerShell' }
        return @{ Kind = 'script'; Script = $nested; Shell = $shell }
    }

    # A shell handed a script FILE (`bash run.sh`, `powershell -File x.ps1`) is
    # deliberately not escalated. The guard cannot read that file either way, and
    # gating it while `python foo.py`, `node x.js` and `npm run x` stay ungated
    # buys nothing while breaking this repo's own scripts/*.ps1 tooling.
    return $null
}

# xargs options split by how they take a value, because getting this wrong
# swallows the executable. Case matters: `-I` requires a replace-string, while
# its deprecated lowercase synonym `-i` takes one only when attached.
$xargsRequiredShort = @('-I', '-L', '-n', '-P', '-s', '-d', '-a', '-E')
$xargsOptionalShort = @('-i', '-l', '-e')
$xargsRequiredLong = @('--max-args', '--max-procs', '--max-chars', '--delimiter',
    '--arg-file', '--process-slot-var')
# Optional-value long options bind ONLY as --opt=value. Written alone, the next
# token is the command, so consuming it would hide `xargs --replace git push`.
$xargsOptionalLong = @('--replace', '--max-lines', '--eof')

function Get-XargsCommand([string[]]$tokens) {
    # Everything before the first non-option token belongs to xargs itself; what
    # follows is the program it will run. This boundary matters: in
    # `xargs -n1 echo git push` the executable is `echo` and `git push` is data being
    # printed, so the every-position rule must not be applied to this segment.
    $i = 1
    while ($i -lt $tokens.Count) {
        $t = $tokens[$i]
        # An empty quoted argument is a real position but never the program, and
        # this segment gets no every-position rescan to recover from it.
        if ($t.Length -eq 0) { $i++; continue }
        # --opt=value carries its own value.
        if ($t -match '^--[a-zA-Z-]+=') { $i++; continue }
        if ($xargsRequiredLong -ccontains $t) { $i += 2; continue }
        # Optional-value long options bind only with `=`, so written alone they
        # consume nothing and the next token is the command.
        if ($xargsOptionalLong -ccontains $t) { $i++; continue }
        if ($t -match '^--') { $i++; continue }
        if ($t -match '^-.') {
            # `-n1` and `-i{}` carry their value attached, whatever the option.
            if ($t.Length -gt 2) { $i++; continue }
            $short = $t.Substring(0, 2)
            # -ccontains: `-I` requires a value, `-i` does not.
            if ($xargsRequiredShort -ccontains $short) { $i += 2; continue }
            # Optional-value and plain switches alone consume nothing.
            $i++
            continue
        }
        break
    }
    if ($i -ge $tokens.Count) { return @() }
    return @($tokens[$i..($tokens.Count - 1)])
}

function Get-GitDenial([string[]]$tokens, [bool]$openArgs) {
    # $openArgs: xargs appears in this segment, at the head or behind control
    # syntax, so arguments this guard never sees are appended to the command.
    $tokens = @(Remove-Wrappers $tokens)
    if ($tokens.Count -eq 0) { return $null }
    if ((Get-VerbCandidates $tokens[0]) -notcontains 'git') { return $null }
    $sub = Get-GitSubcommand $tokens
    if ($null -eq $sub) { return $null }
    $subRest = $sub.Rest

    if ($sub.Name -eq 'push') {
        $push = Get-GitPushParse $subRest
        if (-not $push.Parsed) {
            return "git push option '$($push.Unrecognised)' is unknown or ambiguous, so the push cannot be classified: $($tokens -join ' ')"
        }
        if ($GuardProfile -eq 'agent' -and ($openArgs -or -not $push.Dry)) {
            return "subagents do not push; hand the branch to the owner"
        }
    }
    elseif ($GuardProfile -eq 'agent') {
        if ($sub.Name -eq 'rm' -and ($openArgs -or -not (Test-GitRmDryRun $subRest))) {
            return "subagents do not run git rm; hand the removal to the owner: $($tokens -join ' ')"
        }
        if ($sub.Name -eq 'merge' -and -not (Test-DryRun $subRest)) {
            return "subagents do not merge; hand the branch to the owner"
        }
    }
    return $null
}

function Get-CandidateCommands($toolInput) {
    # No comma operator here: `, $empty` returns a one-element array containing
    # an empty array, which reads as Count 1 at the call site and defeats the
    # fail-closed check.
    $found = New-Object System.Collections.ArrayList
    if ($null -eq $toolInput) { return @() }
    foreach ($field in $commandFields) {
        $value = $toolInput.PSObject.Properties[$field]
        if ($null -ne $value -and $value.Value -is [string] -and -not [string]::IsNullOrWhiteSpace($value.Value)) {
            [void]$found.Add([string]$value.Value)
        }
    }
    # Every other string field is scanned too, not only when no declared field
    # was found. The previous `if ($found.Count -eq 0)` gate meant a payload
    # carrying a benign declared field alongside a renamed or additional
    # command-bearing field had that second field examined by nothing at all.
    # Free-text metadata stays excluded.
    foreach ($property in $toolInput.PSObject.Properties) {
        if ($property.Name -eq 'description') { continue }
        if ($commandFields -contains $property.Name) { continue }
        if ($property.Value -is [string] -and -not [string]::IsNullOrWhiteSpace($property.Value)) {
            [void]$found.Add([string]$property.Value)
        }
    }
    return $found.ToArray()
}

function Invoke-CommandScan([string]$command, [int]$depth, [string]$shell) {
    if ($depth -gt $maxDelegationDepth) {
        [void]$script:denials.Add("command nesting exceeds $maxDelegationDepth levels; cannot classify: $command")
        return
    }

    # #997: cmd reads an apostrophe as an ordinary character, so & and |
    # between two of them still separate commands, while a program cmd starts
    # may group its arguments with them. No single reading covers both, and
    # for /f runs the text between apostrophes or backticks. Refuse them all.
    if ($shell -eq 'cmd' -and $command -match "['``]") {
        [void]$script:denials.Add("cmd command with an apostrophe or backtick cannot be classified. $stopAndReport`: $command")
        return
    }

    $parsed = Split-Segments $command $shell
    if ($parsed.Error) {
        [void]$script:denials.Add($parsed.Error)
        return
    }
    foreach ($span in $parsed.Spans) { Invoke-CommandScan $span ($depth + 1) $shell }

    foreach ($tokens in $parsed.Segments) {
        if ($tokens.Count -eq 0) { continue }

        $environmentMutation = Test-EnvironmentMutation $tokens ($tokens -join ' ')
        if ($null -ne $environmentMutation) {
            [void]$script:denials.Add($environmentMutation.Reason)
        }

        $stripped = @(Remove-Wrappers $tokens)
        if ($stripped.Count -eq 0) { continue }

        # xargs states its own command boundary, so honour it rather than
        # scanning positions: only the program it runs is executable, and its
        # trailing arguments are data.
        if ((Get-VerbCandidates $stripped[0]) -contains 'xargs') {
            $inner = @(Get-XargsCommand $stripped)
            if ($inner.Count -gt 0) {
                $delegation = Get-Delegation $inner $shell
                if ($null -ne $delegation) {
                    switch ($delegation.Kind) {
                        'deny' { [void]$script:denials.Add($delegation.Reason) }
                        'script' { Invoke-CommandScan $delegation.Script ($depth + 1) $delegation.Shell }
                    }
                }
                else {
                    $reason = Get-GitDenial $inner $true
                    if ($reason) { [void]$script:denials.Add($reason) }
                }
            }
            continue
        }

        # Evaluate EVERY position, not just the head of the segment. A verb
        # reaches command position behind control syntax the guard does not
        # model, for example in `if true; then git push; fi`.
        # The branch above catches xargs only at the segment head. Behind `{`,
        # `then`, `(` or any other control token it reaches this scan instead,
        # and the arguments it appends are just as invisible there -- so the
        # open-argument flag is a property of the whole segment, not of one
        # position.
        $segmentOpensArgs = $false
        foreach ($t in $stripped) {
            if ((Get-VerbCandidates $t) -contains 'xargs') { $segmentOpensArgs = $true; break }
        }

        for ($i = 0; $i -lt $stripped.Count; $i++) {
            $suffix = @($stripped[$i..($stripped.Count - 1)])

            $delegation = Get-Delegation $suffix $shell
            if ($null -ne $delegation) {
                switch ($delegation.Kind) {
                    'deny' { [void]$script:denials.Add($delegation.Reason) }
                    'script' { Invoke-CommandScan $delegation.Script ($depth + 1) $delegation.Shell }
                }
                # The rest of this segment is the nested command's own argument.
                break
            }

            $reason = Get-GitDenial $suffix $segmentOpensArgs
            if ($reason) { [void]$script:denials.Add($reason) }
        }
    }
}

function Get-GuardProfileArgument([string[]]$arguments) {
    # PowerShell normalises `-GuardProfile:main` into two tokens and accepts any
    # unambiguous prefix, so `-GuardProfile main`, `-GuardProfile:main`,
    # `-G main` and `-G:main` all arrive here as the same two tokens. Anything
    # else -- a bare value, `-GuardProfile=main`, a surplus argument, an
    # unknown switch, a repeated parameter, or the parameter with no value --
    # is a malformed registration and throws, which the caller turns into the
    # blocking exit code rather than a silent profile choice.
    $selected = $null
    $index = 0
    while ($index -lt $arguments.Count) {
        $token = $arguments[$index]
        if ($token -notmatch '^-([A-Za-z]+)$') {
            throw "Unrecognized guard argument: $token"
        }
        $name = $matches[1].ToLowerInvariant()
        if (-not 'guardprofile'.StartsWith($name)) {
            throw "Unrecognized guard argument: $token"
        }
        if ($null -ne $selected) { throw 'Guard profile given more than once' }
        if ($index + 1 -ge $arguments.Count) {
            throw 'Guard profile argument has no value'
        }
        $selected = $arguments[$index + 1]
        $index += 2
    }
    if ($null -eq $selected) { return 'agent' }
    return $selected
}

# --- drive-token rule ----------------------------------------------------------
# Self-contained: it reads Split-Segments, Remove-Wrappers, Get-Delegation and
# Get-VerbCandidates but never changes them or Invoke-CommandScan, and it only
# adds to $script:denials. Pure string computation, no filesystem call, so it
# behaves the same under Windows PowerShell, pwsh on Windows and pwsh on Linux.

# A drive token is /<letter>/<segment> (the slash after the letter may be
# doubled: /d//x resolves like /d/x) at a path boundary, or right after an
# attached short option, optionally colon-bound: -D/d/x, -Path:/d/x. Group 1
# is the token; group 2 extends it to the rest of the path for the message.
$driveTokenPattern = '(?:(?<![\w./:\\~*%})\]$])|(?<=(?:^|[\s''"(])-[A-Za-z]+:?))' +
    '(/[A-Za-z]/+[^/\\\s''"`,;)\]}|&<>]+)([^\s''"`,;)\]}|&<>=]*)'
# The prefixes MSYS is measured to convert after: NAME=, --opt=, chained a=b=,
# attached -X and colon-bound -X:. Offset 0 is the empty prefix. \z, not $:
# $ also matches before a trailing line feed.
$driveTokenConvertedPrefix = '\A(?:[A-Za-z0-9_.-]+=)*(?:-[A-Za-z]+:?)?\z'
$driveTokenDirectoryChange = '(?i)(?<![\w-])(?:cd|chdir|pushd|set-location|sl|push-location)(?![\w-])'
$driveTokenNodeHint = 'If this is a JavaScript regex literal, use new RegExp(...) or a script file.'
$driveTokenCmdHint = 'If these are cmd switches, separate them with spaces.'
$driveTokenRawCmd = '(?i)(?<![\w.-])cmd(?:\.exe)?\s+[/-][ck](?!\w)'
$driveTokenRawNode = '(?i)(?<![\w.-])node(?:\.exe)?(?![\w.-])'
$pythonValueLetters = 'WX'
$nodeCodeFlags = @('-e', '--eval', '-p', '--print')
$nodeValueOptions = @('-r', '--require', '--import', '--input-type', '--loader', '--experimental-loader')

function Get-DriveTokenCwdLetter($cwd) {
    # A resolved path is named only for a drive-letter cwd.
    if ($cwd -is [string] -and $cwd -match '^([A-Za-z]):[\\/]') { return $matches[1].ToUpperInvariant() }
    return $null
}

function Test-DriveTokenConverted([string]$word, [int]$index) {
    # Converted only at offset 0 of the word or after a measured prefix.
    return $word.Substring(0, $index) -match $driveTokenConvertedPrefix
}

function Get-DriveTokenRefusal([string]$token, [bool]$conservative, [string[]]$hints) {
    # Sentences in a fixed order. Pure ASCII: anything else in the token becomes ?.
    $shown = [regex]::Replace($token, '[^\x20-\x7E]', '?')
    $letter = $shown.Substring(1, 1).ToUpperInvariant()
    $parts = New-Object System.Collections.ArrayList
    if ($conservative) {
        [void]$parts.Add("Refused conservatively: '$shown' is a POSIX drive path inside a nested command body; MSYS may or may not convert it.")
    }
    else {
        [void]$parts.Add("Refused: '$shown' is a POSIX drive path where nothing converts it.")
    }
    $cwdLetter = $script:driveTokenCwdLetter
    if ($null -ne $cwdLetter) {
        $resolved = $cwdLetter + ':' + [regex]::Replace($shown, '/+', '\')
        if ($conservative) {
            [void]$parts.Add("If MSYS does not convert it, from cwd ${cwdLetter}: a native Windows program resolves it to $resolved.")
        }
        else {
            [void]$parts.Add("From cwd ${cwdLetter}: a native Windows program resolves it to $resolved.")
        }
        if ($script:driveTokenHedge) { [void]$parts.Add('A directory change in this command may alter this.') }
    }
    else {
        [void]$parts.Add('cwd unavailable; no resolved path is claimed.')
    }
    [void]$parts.Add('This is a textual check; it does not know what the command would do.')
    [void]$parts.Add("Write it drive-qualified (${letter}:/... or ${letter}:\...); for prose, write the text to a file (for example with the Write tool) and pass it with -F / --body-file.")
    foreach ($hint in @($hints | Select-Object -Unique)) {
        if (-not [string]::IsNullOrEmpty($hint)) { [void]$parts.Add($hint) }
    }
    return ($parts -join ' ')
}

function Add-DriveTokenRawRefusals([string]$text, [bool]$conservative, [string[]]$hints) {
    # An unconverted region refuses every drive token in its raw text.
    $all = New-Object System.Collections.ArrayList
    foreach ($hint in @($hints)) { [void]$all.Add($hint) }
    if ($text -match $driveTokenRawNode) { [void]$all.Add($driveTokenNodeHint) }
    if ($text -match $driveTokenRawCmd) { [void]$all.Add($driveTokenCmdHint) }
    foreach ($match in [regex]::Matches($text, $driveTokenPattern)) {
        [void]$script:denials.Add((Get-DriveTokenRefusal $match.Value $conservative @($all.ToArray())))
    }
}

function Split-DriveTokenHeredocs([string]$text) {
    # Heredoc bodies (<< and <<-) and here-string words (<<<) are stdin,
    # which nothing converts. Returns them, and the text with them removed.
    if (-not $text.Contains('<')) { return @{ Text = $text; Bodies = @() } }
    # A continuation can split the operator or precede its word. Preserve
    # pairs so a real line boundary cannot turn into an escaped quote.
    $text = $text -replace '(?<!\\)((?:\\\\)*)\\\r?\n', '$1'
    $bodies = New-Object System.Collections.ArrayList
    $out = New-Object System.Text.StringBuilder
    $pending = New-Object System.Collections.ArrayList
    $quote = [char]0
    $i = 0
    while ($i -lt $text.Length) {
        $ch = $text[$i]
        if ($quote -eq [char]0 -and $ch -eq '$' -and $text[$i + 1] -eq "'") {
            $literal = Read-BashAnsiQuote $text $i
            if ($literal.Error) { return @{ Text = $text; Bodies = @() } }
            [void]$out.Append($text, $i, $literal.End - $i + 1)
            $i = $literal.End + 1
            continue
        }
        if ($ch -eq '\' -and $i + 1 -lt $text.Length -and
            (Test-QuoteEscape $ch $text[$i + 1] $quote 'Bash')) {
            [void]$out.Append($text, $i, 2); $i += 2; continue
        }
        if ($quote -ne [char]0) {
            if ($ch -eq $quote) { $quote = [char]0 }
            [void]$out.Append($ch); $i++; continue
        }
        if ($ch -eq "'" -or $ch -eq '"') { $quote = $ch; [void]$out.Append($ch); $i++; continue }
        if ($ch -eq '\' -and $i + 1 -lt $text.Length -and $text[$i + 1] -ne "`n") {
            [void]$out.Append($ch); [void]$out.Append($text[$i + 1]); $i += 2; continue
        }
        if ($ch -eq '<' -and $i + 1 -lt $text.Length -and $text[$i + 1] -eq '<') {
            $isHereString = ($i + 2 -lt $text.Length -and $text[$i + 2] -eq '<')
            $j = $i + 2
            if ($isHereString) { $j = $i + 3 }
            $stripTabs = $false
            if (-not $isHereString -and $j -lt $text.Length -and $text[$j] -eq '-') { $stripTabs = $true; $j++ }
            while ($j -lt $text.Length -and ($text[$j] -eq ' ' -or $text[$j] -eq "`t")) { $j++ }
            $wordStart = $j
            $decodedWord = ''
            $partStart = $j
            $wordQuote = [char]0
            while ($j -lt $text.Length) {
                $w = $text[$j]
                if ($wordQuote -eq [char]0 -and $w -eq '$' -and $text[$j + 1] -eq "'") {
                    $literal = Read-BashAnsiQuote $text $j
                    if ($literal.Error) { return @{ Text = $text; Bodies = @() } }
                    $decodedWord += ($text.Substring($partStart, $j - $partStart) -replace '[''"\\]', '') + $literal.Value
                    $j = $literal.End + 1
                    $partStart = $j
                    continue
                }
                if ($w -eq '\' -and $j + 1 -lt $text.Length -and
                    (Test-QuoteEscape $w $text[$j + 1] $wordQuote 'Bash')) { $j += 2; continue }
                if ($wordQuote -ne [char]0) { if ($w -eq $wordQuote) { $wordQuote = [char]0 }; $j++; continue }
                if ($w -eq "'" -or $w -eq '"') { $wordQuote = $w; $j++; continue }
                if ([char]::IsWhiteSpace($w) -or ';&|<>()'.IndexOf($w) -ge 0) { break }
                $j++
            }
            $word = $text.Substring($wordStart, $j - $wordStart)
            $decodedWord += $text.Substring($partStart, $j - $partStart) -replace '[''"\\]', ''
            if ($isHereString) {
                [void]$out.Append($text.Substring($i, $wordStart - $i))
                [void]$bodies.Add($word)
                # ANSI-C whitespace can introduce a path boundary invisible in the raw word.
                if ($partStart -ne $wordStart) { [void]$bodies.Add($decodedWord) }
                $i = $j
                continue
            }
            [void]$out.Append($text.Substring($i, $j - $i))
            if ($decodedWord.Length -gt 0) { [void]$pending.Add(@{ Delimiter = $decodedWord; StripTabs = $stripTabs }) }
            $i = $j
            continue
        }
        if ($ch -eq "`n" -and $pending.Count -gt 0) {
            [void]$out.Append($ch)
            $position = $i + 1
            foreach ($heredoc in $pending) {
                $body = New-Object System.Text.StringBuilder
                $terminated = $false
                while ($position -lt $text.Length) {
                    $lineEnd = $text.IndexOf("`n", $position)
                    if ($lineEnd -lt 0) { $lineEnd = $text.Length }
                    $line = $text.Substring($position, $lineEnd - $position)
                    $candidate = $line.TrimEnd("`r")
                    if ($heredoc.StripTabs) { $candidate = $candidate.TrimStart("`t") }
                    $position = $lineEnd + 1
                    if ($candidate -ceq $heredoc.Delimiter) { $terminated = $true; break }
                    [void]$body.Append($line).Append("`n")
                }
                [void]$bodies.Add($body.ToString())
                if (-not $terminated) { $position = $text.Length }
            }
            [void]$pending.Clear()
            if ($position -lt $text.Length) { [void]$out.Append("`n") }
            $i = $position
            continue
        }
        [void]$out.Append($ch)
        $i++
    }
    return @{ Text = $out.ToString(); Bodies = @($bodies.ToArray()) }
}

function Get-DriveTokenInterpreterBody([string[]]$tokens) {
    # The code body of python -c / node -e, recognised only among the
    # interpreter's own options before its first non-option argument or -m.
    # Returns @{ Index; Body; Node } with Index relative to $tokens, or $null.
    $isPython = $false
    $isNode = $false
    foreach ($candidate in (Get-VerbCandidates $tokens[0])) {
        if ($candidate -cmatch '^(?:python(?:\d+(?:\.\d+)*)?|pythonw|py)$') { $isPython = $true }
        if ($candidate -ceq 'node') { $isNode = $true }
    }
    if (-not ($isPython -or $isNode)) { return $null }
    $i = 1
    while ($i -lt $tokens.Count) {
        $t = $tokens[$i]
        if ($t.Length -lt 2 -or $t[0] -ne '-' -or $t -eq '--') { return $null }
        if ($isNode) {
            if ($nodeCodeFlags -ccontains $t) {
                if ($i + 1 -lt $tokens.Count) { return @{ Index = $i + 1; Body = $tokens[$i + 1]; Node = $true } }
                return $null
            }
            if ($t -cmatch '^--(?:eval|print)=(.*)$') { return @{ Index = $i; Body = $matches[1]; Node = $true } }
            if ($nodeValueOptions -ccontains $t) { $i += 2; continue }
            $i++
            continue
        }
        if ($t.StartsWith('--')) { $i++; continue }
        $cluster = $t.Substring(1)
        $consumesNext = $false
        for ($c = 0; $c -lt $cluster.Length; $c++) {
            $letter = [string]$cluster[$c]
            if ($letter -ceq 'c') {
                if ($c + 1 -lt $cluster.Length) { return @{ Index = $i; Body = $cluster.Substring($c + 1); Node = $false } }
                if ($i + 1 -lt $tokens.Count) { return @{ Index = $i + 1; Body = $tokens[$i + 1]; Node = $false } }
                return $null
            }
            if ($letter -ceq 'm') { return $null }
            if ($pythonValueLetters.Contains($letter)) {
                if ($c + 1 -ge $cluster.Length) { $consumesNext = $true }
                break
            }
        }
        if ($consumesNext) { $i += 2 } else { $i++ }
    }
    return $null
}

function Invoke-DriveTokenScan([string]$text, [string]$region, [int]$depth, [bool]$conservative = $false, [string[]]$hints = @()) {
    # Owns its own recursion and depth limit. Only Bash uses the MSYS word
    # grammar. All other regions get a raw scan. $conservative marks a body MSYS
    # may still convert when it is passed.
    if ($depth -gt $maxDelegationDepth) {
        [void]$script:denials.Add("Drive-token rule: nesting exceeds $maxDelegationDepth levels, so the command cannot be checked for POSIX drive paths.")
        return
    }
    if ([string]::IsNullOrEmpty($text)) { return }
    if ($region -ne 'Bash') {
        Add-DriveTokenRawRefusals $text $conservative $hints
        return
    }

    # Stdin bodies first, on the raw text.
    $heredocs = Split-DriveTokenHeredocs $text
    foreach ($body in $heredocs.Bodies) { Invoke-DriveTokenScan $body 'Unconverted' $depth $false $hints }
    $work = $heredocs.Text

    # $(...) spans are Bash commands of their own, removed from the outer
    # word before its positions are read.
    $parsed = Split-Segments $work 'Bash' -DriveWords
    if ($parsed.Error) {
        # Unparseable: every token is refused (fail closed). The raw pattern
        # misses a token split by quotes. The backtick refusal can stop text
        # that used to parse here, so it denies by itself; the older failures
        # keep their raw scan only, or an arithmetic << would deny.
        if ($parsed.Backtick) { [void]$script:denials.Add($parsed.Error) }
        Add-DriveTokenRawRefusals $work $conservative $hints
        return
    }
    foreach ($span in $parsed.Spans) { Invoke-DriveTokenScan $span 'Bash' ($depth + 1) $false $hints }

    foreach ($segment in $parsed.Segments) {
        $tokens = @($segment)
        if ($tokens.Count -eq 0) { continue }
        $exempt = @{}
        $stripped = @(Remove-Wrappers $tokens)
        $offset = $tokens.Count - $stripped.Count
        for ($i = 0; $i -lt $stripped.Count; $i++) {
            $suffix = @($stripped[$i..($stripped.Count - 1)])
            $delegation = Get-Delegation $suffix 'Bash'
            if ($null -ne $delegation) {
                if ($delegation.Kind -eq 'script') {
                    # The delegated words are decided by the nested scan.
                    for ($j = $offset + $i + 1; $j -lt $tokens.Count; $j++) { $exempt[$j] = $true }
                    if ($delegation.Shell -eq 'cmd') {
                        Invoke-DriveTokenScan $delegation.Script 'Unconverted' ($depth + 1) $true (@($hints) + $driveTokenCmdHint)
                    }
                    elseif ($delegation.Shell -eq 'PowerShell') {
                        Invoke-DriveTokenScan $delegation.Script 'Unconverted' ($depth + 1) $true $hints
                    }
                    else {
                        Invoke-DriveTokenScan $delegation.Script 'Bash' ($depth + 1) $false $hints
                    }
                }
                break
            }
            $code = Get-DriveTokenInterpreterBody $suffix
            if ($null -ne $code) {
                $exempt[$offset + $i + $code.Index] = $true
                $codeHints = @($hints)
                if ($code.Node) { $codeHints += $driveTokenNodeHint }
                Invoke-DriveTokenScan $code.Body 'Unconverted' $depth $true $codeHints
            }
        }
        for ($j = 0; $j -lt $tokens.Count; $j++) {
            if ($exempt.ContainsKey($j)) { continue }
            $word = [string]$tokens[$j]
            foreach ($match in [regex]::Matches($word, $driveTokenPattern)) {
                if (-not (Test-DriveTokenConverted $word $match.Index)) {
                    [void]$script:denials.Add((Get-DriveTokenRefusal $match.Value $conservative $hints))
                }
            }
        }
    }
}

# --- entry point -------------------------------------------------------------
try {
    $GuardProfile = Get-GuardProfileArgument @($args)
    if ($GuardProfile -notin @('agent','main')) { throw 'Unknown guard profile' }
    $raw = [Console]::In.ReadToEnd()
    if ([string]::IsNullOrWhiteSpace($raw)) {
        [Console]::Error.WriteLine("Guard received no hook payload; failing closed.")
        exit 2
    }
    $payload = $raw | ConvertFrom-Json
    $permissionMode = [string]$payload.permission_mode
    if ($permissionMode -notin @('','default','auto','acceptEdits','plan','dontAsk','bypassPermissions')) { throw 'Unknown permission mode' }
    # A subagent tightens to the agent profile whatever the registration said.
    # agent_id is the harness's own answer to this question -- the CLI 2.1.296
    # hook schema documents it as "Present only when the hook fires from within
    # a subagent" and "Use this field (not agent_type) to distinguish subagent
    # calls from main-thread calls". agent_type is deliberately NOT used: the
    # same schema says it is also present on the main thread of an --agent
    # session, so keying on it would deny the owner's own push.
    #
    # This is the only lever that reaches the harness-provided agent types
    # (general-purpose, claude, Explore, Plan). They have no charter file, so no
    # frontmatter hook can register the agent profile for them, and they
    # otherwise run under the settings-level -GuardProfile main.
    #
    # Absence leaves the registered profile exactly as it was, so a CLI that
    # does not send the field behaves as it did before this change rather than
    # failing in either direction.
    if (-not [string]::IsNullOrWhiteSpace([string]$payload.agent_id)) { $GuardProfile = 'agent' }
    $toolInput = $payload.tool_input
    if ($null -eq $toolInput) {
        [Console]::Error.WriteLine("Guard received no tool_input; failing closed.")
        exit 2
    }
    $commands = @(Get-CandidateCommands $toolInput)
    if ($commands.Count -eq 0) {
        [Console]::Error.WriteLine("Guard found no command field in tool_input; failing closed.")
        exit 2
    }

    # Evaluate every segment of every candidate before deciding.
    $script:denials = New-Object System.Collections.ArrayList
    $commandShell = Get-CommandShell $payload.tool_name
    $script:driveTokenCwdLetter = Get-DriveTokenCwdLetter $payload.cwd

    foreach ($command in $commands) {
        Invoke-CommandScan $command 0 $commandShell
        $script:driveTokenHedge = ($command -match $driveTokenDirectoryChange)
        Invoke-DriveTokenScan $command $commandShell 0
    }

    $denials = @($script:denials | Select-Object -Unique)

    if ($denials.Count -gt 0) {
        [Console]::Error.WriteLine("Blocked by $GuardProfile guard: " + ($denials -join ' | '))
        exit 2
    }
    exit 0
}
catch {
    [Console]::Error.WriteLine("Guard failed to evaluate the command and is failing closed: $_")
    exit 2
}
