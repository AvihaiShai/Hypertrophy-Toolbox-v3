<#
PreToolUse guard for Bash/PowerShell tool calls.

Outcomes (Claude Code PreToolUse contract):
  deny  -> exit 2. The ONLY exit code that blocks. Every other code, including
           1, is non-blocking, so any internal failure here must also exit 2.
  ask   -> permissionDecision JSON on stdout, exit 0. Owner confirms. In
           auto and bypassPermissions, without verified owner confirmation, ask-tier
           operations are denied instead of silently proceeding.
  allow -> exit 0, silent.

Profiles:
  agent (default) - charter contract: subagents never push, merge, or git rm.
  main            - the owner pushes and merges, so those are allowed; every
                    filesystem-destructive verb still applies.

THIS FILE MUST STAY PURE ASCII AND KEEP ITS UTF-8 BOM.
Windows PowerShell 5.1 decodes a BOM-less .ps1 as CP1252. A UTF-8 em dash
(E2 80 94) then becomes U+201D, which PowerShell accepts as a string delimiter,
producing a parser error, exit code 1, and a guard that silently fails open.
tests/test_guard_destructive_command.py pins this.

Worktree-retention hold: worktree removal and branch, tag, symbolic-ref,
update-ref and remote-ref deletion deny in both profiles and every permission
mode. Destructive push forms, worktree prune and git rm are exempt only for a
proven dry run from their own option parsers. Every one of those three
proofs is voided by xargs anywhere in the same segment: xargs appends
arguments the guard never sees, and the last of --dry-run / --no-dry-run
wins. Other retention checks precede the generic dry-run exemption;
those subcommands have no dry-run option, and git tag -n means annotation lines.
This is bounded Claude-tool coverage; opaque scripts, non-Claude tools and
non-delete ref retirement remain outside it.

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
(unbalanced quoting, an unclosed backtick or here-string, a here-string
header inside a word, a quoted substitution after a heredoc operator Bash may
read differently, base64 -EncodedCommand, nesting past depth 4) denies.
That extends to this script's own arguments and to the payload: a malformed
-GuardProfile registration and every string field of tool_input except
description are classified, never ignored.

Substring regexes were tried first and leaked: rm -fr, rm -r -f, leading
whitespace, sudo rm -rf, git -C <path> clean -fdx, git clean --force -d, and
git checkout -fq, while blocking the harmless git merge-base. This version
tokenizes with quote awareness, strips wrapper prefixes and their options,
resolves the git subcommand past global options, follows delegated execution
into the command string, and evaluates EVERY position of EVERY segment before
deciding.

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

$rmFamily = @('rm', 'del', 'erase', 'rd', 'rmdir', 'remove-item', 'ri')

# Programs that execute a command string given to them. Their argument has to be
# scanned too, or `sh -c "rm -rf tmp"` reads as a harmless call to `sh`.
$posixShells = @('sh', 'bash', 'zsh', 'dash', 'ksh', 'ash')
$psShells = @('powershell', 'pwsh')
# `xargs` deliberately absent: it takes a plain command, not a command string,
# so the every-position scan already reaches the verb in `xargs -I {} rm -rf {}`.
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
    # A backslash keeps a Bash backtick literal in and out of double quotes.
    if ($shell -eq 'Bash' -and $next -eq '`') { return $true }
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

function Read-BashBacktick([string]$text, [int]$start, [bool]$doubleQuoted) {
    # `...` ends at the first backtick that no backslash precedes, whatever
    # quotes the body holds. Bash drops a backslash there only before another
    # backslash, a backtick or a dollar. Inside double quotes Bash also turns
    # \" into a live quote and other shells may not, so both readings return.
    $body = New-Object System.Text.StringBuilder
    $alternate = New-Object System.Text.StringBuilder
    for ($i = $start + 1; $i -lt $text.Length; $i++) {
        $ch = $text[$i]
        if ($ch -eq '`') {
            $bodies = @($body.ToString())
            if ($doubleQuoted -and $alternate.ToString() -cne $bodies[0]) { $bodies += $alternate.ToString() }
            return @{ End = $i; Bodies = $bodies }
        }
        if ($ch -eq '\' -and $i + 1 -lt $text.Length) {
            $escaped = $text[$i + 1]
            if ($escaped -in @('\', '`', '$')) {
                [void]$body.Append($escaped)
                [void]$alternate.Append($escaped)
                $i++
                continue
            }
            if ($escaped -eq '"') {
                [void]$body.Append('\"')
                [void]$alternate.Append('"')
                $i++
                continue
            }
        }
        [void]$body.Append($ch)
        [void]$alternate.Append($ch)
    }
    return @{ Error = "unbalanced backtick substitution; the command cannot be classified: $text" }
}

function Split-Segments([string]$text, [string]$shell, [switch]$DriveWords, [switch]$Heredoc) {
    # Quote-aware split into segments (on unquoted ; && || | & newline) and
    # tokens (on unquoted whitespace). Quote characters are removed, so a
    # quoted executable path containing spaces survives as one token.
    $segments = New-Object System.Collections.ArrayList
    $tokens = New-Object System.Collections.ArrayList
    $buffer = New-Object System.Text.StringBuilder
    $quote = [char]0
    # -Heredoc reads the body of a Bash heredoc whose delimiter is unquoted.
    # Bash expands it like one double-quoted string that no quote character
    # can close, so only the Spans of the result mean anything.
    if ($Heredoc) { $quote = [char]'"' }
    # An EMPTY quoted argument is a real argument position. Dropping it makes
    # `git update-ref <ref> "" <old-oid>` -- which deletes the ref -- read as an
    # ordinary two-operand update. A hashtable is used rather than a plain
    # variable because a nested function assigning to a parent-scope variable
    # would only create its own local copy; mutating a hashtable property does
    # reach the caller.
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
    # Inside a PowerShell @"..."@ here-string, where a quote is only data.
    $here = $false
    $literalFooter = [regex]'(?:\r\n?|\n)''@'
    for ($characterIndex = 0; $characterIndex -lt $text.Length; $characterIndex++) {
        $ch = $text[$characterIndex]
        $next = $text[$characterIndex + 1]
        if ($here) {
            # A backtick takes exactly one character with it, even a line
            # break, so the footer cannot follow an escaped one.
            if ($ch -eq '`' -and $null -ne $next) {
                if ($parents.Count -eq 0) { [void]$buffer.Append($next) }
                $characterIndex++
                continue
            }
            if ($ch -eq "`r" -or $ch -eq "`n") {
                $footer = $characterIndex + 1
                if ($ch -eq "`r" -and $next -eq "`n") { $footer++ }
                if ($text[$footer] -eq '"' -and $text[$footer + 1] -eq '@') {
                    $here = $false
                    $characterIndex = $footer + 1
                    continue
                }
            }
            if ($ch -eq '$' -and $next -eq '$') {
                # $$ is a variable of its own, so a brace or parenthesis
                # after it is text and opens nothing.
                if ($parents.Count -eq 0) { [void]$buffer.Append('$$') }
                $characterIndex++
                continue
            }
            if ($ch -eq '$' -and $next -eq '{') {
                # A braced variable name runs to its brace, footer text included.
                $close = $characterIndex + 2
                while ($close -lt $text.Length -and $text[$close] -ne '}') {
                    if ($text[$close] -eq '`') { $close++ }
                    $close++
                }
                if ($close -ge $text.Length) {
                    return @{ Error = "unterminated here-string; the command cannot be classified: $text" }
                }
                if ($parents.Count -eq 0) { [void]$buffer.Append($text, $characterIndex, $close - $characterIndex + 1) }
                $characterIndex = $close
                continue
            }
            if ($ch -eq '$' -and $next -eq '(') {
                $parents.Push(@{ Start = $characterIndex + 2; Quote = $quote; Level = $level; Here = $true })
                $here = $false
                $level = 1
                $characterIndex++
                continue
            }
            if ($parents.Count -eq 0) { [void]$buffer.Append($ch) }
            continue
        }
        if ($shell -eq 'Unknown' -and $ch -eq '`' -and $quote -ne "'") {
            # Bash would run a backtick body that PowerShell reads as an escape.
            $ambiguous = $true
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
        if ($ch -eq '`' -and $shell -eq 'Bash' -and $quote -ne "'") {
            # Bash runs `...` wherever it would run $(...).
            $substitution = Read-BashBacktick $text $characterIndex ($quote -eq '"')
            if ($substitution.Error) { return $substitution }
            if ($parents.Count -eq 0) {
                foreach ($reading in $substitution.Bodies) { [void]$spans.Add($reading) }
                if (-not $DriveWords) {
                    [void]$buffer.Append($text, $characterIndex, $substitution.End - $characterIndex + 1)
                }
            }
            $characterIndex = $substitution.End
            continue
        }
        if ($ch -eq '$' -and $next -eq '$' -and $quote -eq '"' -and
            ($shell -eq 'PowerShell' -or ($Heredoc -and $parents.Count -eq 0))) {
            # $$ is a variable of its own, so the parenthesis after it is text
            # in a PowerShell string and in a heredoc body. Bash still pairs
            # that parenthesis when it reads an ordinary double-quoted word,
            # so there it stays an opener.
            if ($parents.Count -eq 0) { [void]$buffer.Append('$$') }
            $characterIndex++
            continue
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
            if ($ch -eq $quote -and -not ($Heredoc -and $parents.Count -eq 0)) { $quote = [char]0 }
            elseif ($parents.Count -eq 0) { [void]$buffer.Append($ch) }
            continue
        }
        if ($ch -eq '@' -and ($next -eq "'" -or $next -eq '"') -and $shell -in @('PowerShell', 'Unknown')) {
            # @' or @" ending its line opens a PowerShell here-string, which
            # closes only at '@ or "@ opening a later line.
            $lineEnd = $characterIndex + 2
            while ($lineEnd -lt $text.Length -and $text[$lineEnd] -ne "`r" -and $text[$lineEnd] -ne "`n" -and
                [char]::IsWhiteSpace($text[$lineEnd])) { $lineEnd++ }
            $opensHere = $lineEnd -lt $text.Length -and ($text[$lineEnd] -eq "`r" -or $text[$lineEnd] -eq "`n")
            if ($opensHere -and $shell -eq 'Unknown') { $ambiguous = $true }
            elseif ($opensHere) {
                # Inside a word PowerShell reads an ordinary quote instead, and
                # an escaped space or separator does not end the word.
                if ($parents.Count -eq 0 -and ($buffer.Length -gt 0 -or $quoted.Seen -or
                    ($characterIndex -ge 2 -and $text[$characterIndex - 2] -eq '`'))) {
                    return @{ Error = "ambiguous here-string; the command cannot be classified: $text" }
                }
                if ($parents.Count -eq 0) { $quoted.Seen = $true }
                if ($next -eq '"') {
                    # Resume at the line break so an empty body finds its footer.
                    $here = $true
                    $characterIndex = $lineEnd - 1
                    continue
                }
                $footer = $literalFooter.Match($text, $lineEnd)
                if (-not $footer.Success) {
                    return @{ Error = "unterminated here-string; the command cannot be classified: $text" }
                }
                $bodyStart = $lineEnd + 1
                if ($text[$lineEnd] -eq "`r" -and $text[$bodyStart] -eq "`n") { $bodyStart++ }
                if ($parents.Count -eq 0 -and $footer.Index -gt $bodyStart) {
                    [void]$buffer.Append($text, $bodyStart, $footer.Index - $bodyStart)
                }
                $characterIndex = $footer.Index + $footer.Length - 1
                continue
            }
        }
        # cmd.exe reads an apostrophe as data; see Invoke-CommandScan.
        if ($ch -eq '"' -or ($ch -eq "'" -and $shell -ne 'cmd-literal')) {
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
                $here = [bool]$parent.Here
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
    if ($here) { return @{ Error = "unterminated here-string; the command cannot be classified: $text" } }
    if ($quote -ne [char]0 -and -not $Heredoc) { return @{ Error = "unbalanced quoting; the command cannot be classified: $text" } }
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

function Test-WorktreePruneDryRun([string[]]$pruneArgs) {
    # `git worktree prune` accepts -n/--dry-run, -v/--verbose and
    # --expire <expiry-date>, each with a --no- negation (git 2.55 usage).
    # Test-DryRun above matches a bare --dry-run token ANYWHERE, which two
    # real invocations defeat:
    #   git worktree prune --dry-run --no-dry-run  (last flag wins: prunes)
    #   git worktree prune --expire --dry-run      (--dry-run is eaten as the
    #                                               expiry value: prunes)
    # So prune parses its own grammar, tracking negation and flag order.
    # $true means PROVEN dry run. A proven real prune and anything this parser
    # does not recognise both return $false, so an unknown option is denied
    # rather than exempted.
    $dry = $false
    $i = 0
    while ($i -lt $pruneArgs.Count) {
        $t = $pruneArgs[$i]
        if ($t -eq '--') {
            # prune takes no operands; a trailing one is a malformed call.
            if ($i -ne $pruneArgs.Count - 1) { return $false }
            return $dry
        }
        elseif ($t -eq '--dry-run') { $dry = $true; $i++ }
        elseif ($t -eq '--no-dry-run') { $dry = $false; $i++ }
        elseif ($t -eq '--verbose' -or $t -eq '--no-verbose' -or $t -eq '--no-expire') { $i++ }
        elseif ($t -like '--expire=*') { $i++ }
        elseif ($t -eq '--expire') {
            # Consumes the next token as its value, whatever it looks like.
            # A missing value is malformed: fail closed.
            if ($i + 1 -ge $pruneArgs.Count) { return $false }
            $i += 2
        }
        elseif ($t -cmatch '^-[nv]+$') {
            # Bundled short flags; only n and v are valid here. Case-sensitive:
            # -N and -V are not options of this subcommand.
            if ($t -cmatch 'n') { $dry = $true }
            $i++
        }
        else { return $false }
    }
    return $dry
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
# EVERY push verdict -- dry run, deletion, force, and the operand list the
# refspec check reads -- comes from this one table and the one parser below.
# Two defects came from having more than one reading of the same argument list:
#   git push --del origin wt-example   an exact-string test for '--delete' misses
#                                      an unambiguous parse-opt abbreviation
#   git push -4d origin wt-example     Test-ShortFlag's ^-[a-zA-Z]+$ rejects a
#                                      cluster containing a digit, hiding -d
# Both are real deletions of a remote ref.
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
# Short options carrying no meaning for this guard. -n, -d, -f and -o are
# handled by name. Digits are included because -4 and -6 are real options, and a
# cluster may mix them with letters, as in -4d.
$pushShortBare = 'vqu46'

function Resolve-GitPushOption([string]$given) {
    # git's parse-opt takes an exact match first, then a UNIQUE prefix, so
    # `--del` resolves to --delete and deletes. Returns the canonical name, or
    # $null when the token is unknown OR ambiguous -- `--f` matches force,
    # force-with-lease, force-if-includes and follow-tags, and git rejects it.
    if ($pushLongNames -ccontains $given) { return $given }
    $candidates = @($pushLongNames | Where-Object { $_.StartsWith($given) })
    if ($candidates.Count -eq 1) { return $candidates[0] }
    return $null
}

function Set-GitPushIntent($state, [string]$name) {
    # Dry-run, delete, mirror and prune honor their own last positive/negative
    # option. Force and force-with-lease are separately latched during the
    # retention hold: neither negation clears positive force intent. This is
    # deliberately conservative, including self-cancelling force options.
    # A proven dry run remains exempt before the force verdict is evaluated.
    if ($name -ceq 'dry-run') { $state.Dry = $true }
    elseif ($name -ceq 'no-dry-run') { $state.Dry = $false }
    elseif ($name -ceq 'delete') { $state.Delete = $true }
    elseif ($name -ceq 'no-delete') { $state.Delete = $false }
    elseif ($name -ceq 'force') { $state.Force = $true }
    elseif ($name -ceq 'force-with-lease') { $state.ForceWithLease = $true }
    elseif ($name -ceq 'no-force' -or $name -ceq 'no-force-with-lease') {
        # Recognised, so the option resolves and the parse still succeeds, but
        # deliberately inert: a positive force option is not cancellable here.
    }
    elseif ($name -ceq 'mirror') { $state.Mirror = $true }
    elseif ($name -ceq 'no-mirror') { $state.Mirror = $false }
    elseif ($name -ceq 'prune') { $state.Prune = $true }
    elseif ($name -ceq 'no-prune') { $state.Prune = $false }
}

function Get-GitPushParse([string[]]$pushArgs) {
    # git push [<options>] [<repository> [<refspec>...]]
    # One pass produces every intent the caller needs:
    #   Dry / Delete / Mirror / Prune          option intent, negation-aware
    #   Force / ForceWithLease                 option intent, LATCHED; see
    #                                          Set-GitPushIntent for why
    #   Operands                               repository and refspec positions
    #   Parsed                                 $false if any token was not
    #                                          recognised; Unrecognised names it
    #
    # Test-DryRun cannot be used for any of this. It matches a bare --dry-run or
    # -n token anywhere in the list, and all three of these defeat it:
    #   git push --dry-run --no-dry-run ...  last flag wins, so this PUSHES
    #   git push -o --dry-run ...            --dry-run is -o's value
    #   git push --repo --dry-run ...        likewise
    $state = @{
        Dry = $false; Delete = $false; Force = $false; ForceWithLease = $false;
        Mirror = $false; Prune = $false; Operands = @(); Parsed = $true;
        Unrecognised = ''
    }
    $operands = New-Object System.Collections.ArrayList
    $i = 0
    while ($i -lt $pushArgs.Count) {
        $t = $pushArgs[$i]
        if ($t -eq '--') {
            $i++
            while ($i -lt $pushArgs.Count) { [void]$operands.Add($pushArgs[$i]); $i++ }
            break
        }
        if ($t -ceq '-') { [void]$operands.Add($t); $i++; continue }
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
            Set-GitPushIntent $state $name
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
                if ($letter -ceq 'd') { $state.Delete = $true; continue }
                if ($letter -ceq 'f') { $state.Force = $true; continue }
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
        [void]$operands.Add($t)
        $i++
    }
    $state.Operands = @($operands.ToArray())
    return $state
}

function Test-LongOptionPrefix([string]$token, [string]$name) {
    # git's parse-opt accepts any UNAMBIGUOUS abbreviation of a long option, so
    # `git branch --del x` deletes exactly as `--delete` does and must classify
    # the same way. Callers pass only names that are unambiguous WITHIN their
    # own subcommand; `git update-ref` deliberately does not use this helper,
    # because there `--d` is ambiguous between --deref and --no-deref and there
    # is no --delete long option at all.
    # A `--no-` negation never matches: it starts with n, so the safe direction
    # (classify as the deleting form) is what an operator gets.
    if ($token -cnotmatch '^--[a-z-]+$') { return $false }
    $given = $token.Substring(2)
    if ($given.Length -eq 0) { return $false }
    return $name.StartsWith($given)
}

function Test-GitBranchDelete([string[]]$branchArgs) {
    # git branch [<options>] [-r] (-d | -D) <branch-name>...
    # Verified against `git branch -h`: -d/--delete deletes a merged branch, -D
    # deletes regardless, and NO other short option of git branch is spelled d
    # in either case. Short options bundle, so -rd and -dr are the same call.
    # There is no --dry-run and no -n, which is why this runs before the
    # generic Test-DryRun exemption.
    # `--no-delete` is not credited: writing `--delete --no-delete` is not a
    # real invocation, and refusing to reason about it keeps the failure on the
    # deny side.
    foreach ($t in $branchArgs) {
        if (Test-ShortFlag $t 'd') { return $true }
        if (Test-ShortFlag $t 'D') { return $true }
        if (Test-LongOptionPrefix $t 'delete') { return $true }
    }
    return $false
}

function Test-GitTagDelete([string[]]$tagArgs) {
    # git tag -d <tagname>...
    # Verified against `git tag -h`. This subcommand is exactly why the generic
    # dry-run exemption cannot be reused: `-n[<num>]` prints annotation lines,
    # so Test-DryRun reads the bare `-n` of `git tag -n -d v1` as a dry run and
    # would exempt a command that still deletes the tag. git tag has no
    # --dry-run in any form.
    foreach ($t in $tagArgs) {
        if (Test-ShortFlag $t 'd') { return $true }
        if (Test-LongOptionPrefix $t 'delete') { return $true }
    }
    return $false
}

function Test-GitSymbolicRefDelete([string[]]$symArgs) {
    # git symbolic-ref --delete [-q] <name>
    # Verified against `git symbolic-ref -h`: long options are --delete,
    # --quiet, --short, --recurse and --no-recurse, so --d is unambiguous.
    # No dry-run option exists.
    foreach ($t in $symArgs) {
        if (Test-ShortFlag $t 'd') { return $true }
        if (Test-LongOptionPrefix $t 'delete') { return $true }
    }
    return $false
}

function Get-GitUpdateRefDenial([string[]]$refArgs) {
    # git update-ref [<options>] -d <refname> [<old-oid>]
    #   or:          [<options>]    <refname> <new-oid> [<old-oid>]
    #   or:          [<options>] --stdin [-z] [--batch-updates]
    # Verified against `git update-ref -h`. Returns a deny reason, or $null
    # when the call is not a ref deletion.
    #
    # Three option facts drive this parser:
    #   * There is NO --delete long option, and --d/--de are ambiguous with
    #     --deref/--no-deref, so ONLY the short -d spells deletion. Passing
    #     'delete' to Test-LongOptionPrefix here would be wrong.
    #   * -m consumes the next token as the reflog reason, so that token is a
    #     value and never an operand.
    #   * There is no --dry-run and no -n, so the generic exemption must not
    #     reach this subcommand.
    #   * Counting operands is NOT enough. `<refname> <new-oid>` deletes the ref
    #     whenever <new-oid> is the empty string or the all-zero object id, and
    #     both of those are two-operand calls. The new value is inspected.
    $operands = New-Object System.Collections.ArrayList
    $i = 0
    while ($i -lt $refArgs.Count) {
        $t = $refArgs[$i]
        if ($t -eq '--') {
            $i++
            while ($i -lt $refArgs.Count) { [void]$operands.Add($refArgs[$i]); $i++ }
            break
        }
        if ($t -eq '-m') {
            if ($i + 1 -ge $refArgs.Count) {
                return 'git update-ref -m is missing its reason and cannot be classified:'
            }
            $i += 2
            continue
        }
        if (Test-LongOptionPrefix $t 'stdin') {
            return 'git update-ref --stdin carries ref updates this guard cannot read:'
        }
        if ($t -cmatch '^-.') {
            if (Test-ShortFlag $t 'd') {
                return 'git update-ref -d deletes a ref; not authorized during the worktree-retention hold:'
            }
            $i++
            continue
        }
        [void]$operands.Add($t)
        $i++
    }
    if ($operands.Count -lt 2 -or $operands.Count -gt 3) {
        return 'git update-ref operand count matches no documented form; cannot be classified:'
    }
    $newValue = [string]$operands[1]
    if ($newValue.Length -eq 0) {
        # `git update-ref <ref> ""` deletes by writing an empty new value. This
        # position survives only because Split-Segments keeps empty quoted
        # arguments; without that it would look like a two-operand update.
        return 'git update-ref with an empty new value deletes a ref; not authorized during the worktree-retention hold:'
    }
    if ($newValue -cmatch '^0+$') {
        # The all-zero object id is git's deletion sentinel. Only the NEW value
        # position means deletion: an all-zero OLD value is the "must not exist
        # yet" guard on a creation, which is not a deletion.
        return 'git update-ref to the all-zero object id deletes a ref; not authorized during the worktree-retention hold:'
    }
    if ($newValue -match '[$`]') {
        # An unexpanded variable or substitution could be the empty string or
        # the null oid. Unclassifiable, so it denies rather than being guessed.
        return 'git update-ref new value contains an unexpanded expansion and cannot be classified:'
    }
    return $null
}

function Test-ShortFlag([string]$token, [string]$letter) {
    # Bundled unix short flag anywhere in the cluster: -f, -fdx, -qf.
    # Excludes PowerShell-style single-dash words such as -Force or -Recurse.
    if ($token -cmatch '^-[a-zA-Z]+$' -and $token -cnotmatch '^-[A-Z][a-z]{2,}$') {
        return $token.Substring(1).Contains($letter)
    }
    return $false
}

function Get-PsParameter([string]$token) {
    # PowerShell parameters may be abbreviated to any unambiguous prefix and may
    # carry an explicit switch value: -Rec, -Fo, -Recurse:$true, -Force:$false.
    if ($token -notmatch '^-([A-Za-z]+)(?::(.*))?$') { return $null }
    return @{
        Name     = $matches[1].ToLowerInvariant()
        HasValue = $token.Contains(':')
        Value    = $matches[2]
    }
}

function Test-PsSwitchOn($param) {
    # Conservative: a switch is ON unless it is explicitly given a false value.
    # Anything unrecognised (a variable, an expression) is treated as ON.
    if (-not $param.HasValue) { return $true }
    $value = ($param.Value -replace '^\$', '').ToLowerInvariant()
    return -not ($value -eq 'false' -or $value -eq '0')
}

function Get-RmFlags([string[]]$tokens, [string]$verb) {
    $recursive = $false
    $force = $false
    # cmd.exe deletion commands take slash-flags: rmdir /s /q, del /f /s /q.
    # Only parsed for those verbs, because `/s` after POSIX `rm` is a path.
    $slashFlagVerbs = @('del', 'erase', 'rd', 'rmdir')
    foreach ($t in $tokens) {
        if ($slashFlagVerbs -contains $verb -and $t -match '^/[a-zA-Z]+$') {
            $letters = $t.Substring(1).ToLowerInvariant()
            if ($letters.Contains('s')) { $recursive = $true }
            if ($letters.Contains('q') -or $letters.Contains('f')) { $force = $true }
            continue
        }
        $psParam = Get-PsParameter $t
        if ($null -ne $psParam) {
            $handled = $true
            if ('recurse'.StartsWith($psParam.Name)) {
                if (Test-PsSwitchOn $psParam) { $recursive = $true }
            }
            elseif ('force'.StartsWith($psParam.Name)) {
                if (Test-PsSwitchOn $psParam) { $force = $true }
            }
            elseif ($psParam.Name.Length -ge 2 -and 'confirm'.StartsWith($psParam.Name)) {
                # -Confirm:$false suppresses the prompt, which is what -Force does.
                if (-not (Test-PsSwitchOn $psParam)) { $force = $true }
            }
            else { $handled = $false }
            if ($handled) { continue }
        }
        if ($t -match '^--recursive$') { $recursive = $true; continue }
        if ($t -match '^--force$') { $force = $true; continue }
        if ($t -match '^--no-preserve-root$') { $force = $true; continue }
        if ((Test-ShortFlag $t 'r') -or (Test-ShortFlag $t 'R')) { $recursive = $true }
        if (Test-ShortFlag $t 'f') { $force = $true }
    }
    return @{ Recursive = $recursive; Force = $force }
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

function Test-AnyForce([string[]]$tokens) {
    foreach ($t in $tokens) {
        if ($t -eq '--force' -or (Test-ShortFlag $t 'f')) { return $true }
    }
    return $false
}

function Get-VerbCandidates([string]$token) {
    # Both readings of the program name, because they disagree on escapes:
    # `r\m` is a path whose basename is `m`, but Bash reads the backslash as an
    # escape and runs `rm`. Anything matching EITHER reading is treated as that
    # program. `/bin/rm` and `"C:\...\rm.exe"` still resolve through the path
    # reading.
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
    #   ask    -> an opaque script file is being executed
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
# token is the command, so consuming it would hide `xargs --replace rm -rf`.
$xargsOptionalLong = @('--replace', '--max-lines', '--eof')

function Get-XargsCommand([string[]]$tokens) {
    # Everything before the first non-option token belongs to xargs itself; what
    # follows is the program it will run. This boundary matters: in
    # `xargs -n1 echo rm -rf` the executable is `echo` and `rm` is data being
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

function Test-Segment([string[]]$tokens, [string]$printable, [bool]$openArgs) {
    # $openArgs: xargs appears in this segment, at the head or behind control
    # syntax, so arguments this guard never sees are appended to the command.
    $tokens = @(Remove-Wrappers $tokens)
    if ($tokens.Count -eq 0) { return $null }

    $verbs = @(Get-VerbCandidates $tokens[0])
    $verb = $null
    foreach ($v in $verbs) {
        if ($rmFamily -contains $v -or $v -eq 'git') { $verb = $v; break }
    }
    if ($null -eq $verb) { return $null }
    $rest = @()
    if ($tokens.Count -gt 1) { $rest = @($tokens[1..($tokens.Count - 1)]) }

    if ($rmFamily -contains $verb) {
        if (Test-DryRun $rest) { return $null }
        $flags = Get-RmFlags $rest $verb
        $inherentlyRecursive = @('rd', 'rmdir') -contains $verb
        if ($flags.Recursive -or $inherentlyRecursive) {
            if ($flags.Force) {
                return @{ Decision = 'deny'; Reason = "recursive force delete: $printable" }
            }
            return @{ Decision = 'ask'; Reason = "recursive delete, confirm the target: $printable" }
        }
        return $null
    }

    if ($verb -ne 'git') { return $null }
    $sub = Get-GitSubcommand $tokens
    if ($null -eq $sub) { return $null }
    $subRest = $sub.Rest
    # Evaluated BEFORE the generic dry-run exemption below, which cannot see
    # negation, flag order, or an option that swallows the next token.
    if ($sub.Name -eq 'worktree' -and $subRest.Count -ge 1 -and $subRest[0] -eq 'prune') {
        $pruneArgs = @()
        if ($subRest.Count -gt 1) { $pruneArgs = @($subRest[1..($subRest.Count - 1)]) }
        # xargs in this segment can append --no-dry-run, so the proof is void.
        if (-not $openArgs -and (Test-WorktreePruneDryRun $pruneArgs)) { return $null }
        return @{ Decision = 'deny'; Reason = "git worktree prune retires worktree registrations; not authorized during the worktree-cleanup hold: $printable" }
    }
    # --- worktree-retention hold ------------------------------------------
    # These operations are prohibited outright, so they DENY rather than ask:
    # an ask is softened by permission mode and by whoever answers the prompt,
    # and the hold is neither mode-dependent nor profile-dependent.
    #
    # They are classified HERE, above `Test-DryRun`, for the same reason the
    # prune block above is. Test-DryRun matches a bare --dry-run, -n, --whatif
    # or -WhatIf token ANYWHERE in the argument list, and NONE of the
    # subcommands below has a dry-run option at all (checked against
    # `git worktree -h`, `git branch -h`, `git tag -h`, `git update-ref -h`
    # and `git symbolic-ref -h`). Worse, `git tag` gives -n an unrelated
    # meaning, so reusing the generic exemption would wave through
    # `git tag -n -d v1`, which deletes.
    if ($sub.Name -eq 'worktree' -and $subRest.Count -ge 1 -and $subRest[0] -eq 'remove') {
        return @{ Decision = 'deny'; Reason = "git worktree remove retires a worktree registration; not authorized during the worktree-retention hold: $printable" }
    }
    if ($sub.Name -eq 'branch' -and (Test-GitBranchDelete $subRest)) {
        return @{ Decision = 'deny'; Reason = "git branch delete retires a ref; not authorized during the worktree-retention hold: $printable" }
    }
    if ($sub.Name -eq 'tag' -and (Test-GitTagDelete $subRest)) {
        return @{ Decision = 'deny'; Reason = "git tag delete retires a ref; not authorized during the worktree-retention hold: $printable" }
    }
    if ($sub.Name -eq 'symbolic-ref' -and (Test-GitSymbolicRefDelete $subRest)) {
        return @{ Decision = 'deny'; Reason = "git symbolic-ref delete retires a ref; not authorized during the worktree-retention hold: $printable" }
    }
    if ($sub.Name -eq 'update-ref') {
        $updateRefDenial = Get-GitUpdateRefDenial $subRest
        if ($null -ne $updateRefDenial) {
            return @{ Decision = 'deny'; Reason = "$updateRefDenial $printable" }
        }
    }

    if ($sub.Name -eq 'push') {
        # git push HAS a real --dry-run, so unlike the subcommands above it can
        # legitimately be exempted -- but only by its own grammar, and the SAME
        # parse decides deletion and force. Reading intent two different ways is
        # what let `git push --del ...` and `git push -4d ...` through.
        $push = Get-GitPushParse $subRest
        if (-not $push.Parsed) {
            # The guard's contract is "confidently classified, or denied". An
            # option it cannot resolve makes every other verdict here a guess --
            # including whether an operand is a refspec at all -- so it denies
            # rather than falling back to a second, looser reading.
            return @{ Decision = 'deny'; Reason = "git push option '$($push.Unrecognised)' is unknown or ambiguous, so the push cannot be classified: $printable" }
        }
        # Same open-argument void as prune and rm: git runs the appended
        # --no-dry-run last, and last flag wins, so the push is real.
        if ($push.Dry -and -not $openArgs) { return $null }
        if ($push.Delete) {
            return @{ Decision = 'deny'; Reason = "git push delete removes a remote ref; not authorized during the worktree-retention hold: $printable" }
        }
        if ($push.Mirror -or $push.Prune) {
            # Both delete every remote ref with no local counterpart, without
            # naming any of them.
            return @{ Decision = 'deny'; Reason = "git push mirror or prune removes remote refs that have no local counterpart; not authorized during the worktree-retention hold: $printable" }
        }
        if ($push.Force -or $push.ForceWithLease) {
            # Either positive force option blocks, and neither is cancellable.
            return @{ Decision = 'deny'; Reason = "force push rewrites remote history: $printable" }
        }
        # Refspec grammar is [+]<src>:<dst>. Only operand positions are
        # refspecs; an option VALUE that happens to look like one is not.
        foreach ($t in $push.Operands) {
            if ($t -cmatch '^\+?:.+') {
                # The optional force marker sits BEFORE the empty source, so
                # `+:dst` deletes exactly as `:dst` does.
                return @{ Decision = 'deny'; Reason = "empty-source refspec deletes a remote ref: $printable" }
            }
            if ($t -cmatch '^\+[^:]+:') {
                # Same force intent as --force, just spelled in the refspec.
                return @{ Decision = 'deny'; Reason = "leading + in a refspec forces the remote update: $printable" }
            }
        }
        if ($GuardProfile -eq 'agent') {
            return @{ Decision = 'deny'; Reason = "subagents do not push; hand the branch to the owner" }
        }
        return $null
    }

    if ($sub.Name -eq 'rm') {
        # Above the generic exemption, like prune: see Test-GitRmDryRun.
        if (-not $openArgs -and (Test-GitRmDryRun $subRest)) { return $null }
        if ($GuardProfile -eq 'agent') {
            return @{ Decision = 'deny'; Reason = "subagents do not run git rm; hand the removal to the owner: $printable" }
        }
        if ($subRest -contains '--cached') {
            # --cached only edits the index; the working tree is left alone.
            # The risk is downstream: once untracked, a later clean removes it.
            return @{ Decision = 'ask'; Reason = "git rm --cached untracks files, exposing them to a later clean: $printable" }
        }
        return @{ Decision = 'ask'; Reason = "git rm deletes working-tree files: $printable" }
    }

    if (Test-DryRun $subRest) { return $null }

    switch ($sub.Name) {
        'reset' {
            if ($subRest -contains '--hard') {
                return @{ Decision = 'deny'; Reason = "git reset --hard discards working-tree changes: $printable" }
            }
        }
        'clean' {
            if (Test-AnyForce $subRest) {
                return @{ Decision = 'deny'; Reason = "git clean force deletes untracked files: $printable" }
            }
        }
        # 'push' and 'rm' are handled above the generic dry-run exemption, because that
        # exemption cannot see negation, ordering, or an option that swallows
        # the next token.
        'merge' {
            if ($GuardProfile -eq 'agent') {
                return @{ Decision = 'deny'; Reason = "subagents do not merge; hand the branch to the owner" }
            }
        }
        # 'branch' and 'worktree remove' are handled above the dry-run
        # exemption, as hard denies. They previously asked; the retention hold
        # is not something a confirmation prompt may waive.
        'checkout' {
            if (Test-AnyForce $subRest) {
                return @{ Decision = 'ask'; Reason = "git checkout --force overwrites local modifications: $printable" }
            }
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

    # cmd.exe reads an apostrophe as data, so & and | between two of them still
    # separate commands. A program cmd starts may group its own arguments with
    # them. Keep the quoting reading below and add the literal one.
    if ($shell -eq 'cmd') { Invoke-CommandScan $command $depth 'cmd-literal' }

    # Quotes are text in a heredoc body whose delimiter is unquoted, so they
    # cannot stop Bash from running a substitution there. The scan below still
    # reads every body as commands; this adds what those quotes would hide.
    if ($shell -eq 'Bash') {
        $heredocs = Split-DriveTokenHeredocs $command
        $known = $script:denials.Count
        foreach ($body in $heredocs.Expanding) {
            $expanded = Split-Segments $body 'Bash' -Heredoc
            if ($expanded.Error) { [void]$script:denials.Add($expanded.Error) }
            else { foreach ($span in $expanded.Spans) { Invoke-CommandScan $span ($depth + 1) 'Bash' } }
        }
        # An operator Bash may read differently moves every later body. Then
        # no reading can show that the lines after it keep a quoted
        # substitution literal, so one there cannot be classified.
        if ($heredocs.Uncertain -and $script:denials.Count -eq $known) {
            # Read the operator's line both ways: a backslash that ends a
            # comment does not continue it.
            $raw = [string]$heredocs.Uncertain -replace '\r', ''
            foreach ($doubt in @($raw, ($raw -replace '(?<!\\)((?:\\\\)*)\\\n', '$1'))) {
                $operator = [regex]::Match($doubt, '(?<!<)<<(?!<)')
                $lineEnd = -1
                if ($operator.Success) { $lineEnd = $doubt.IndexOf("`n", $operator.Index) }
                if ($lineEnd -lt 0) { continue }
                $after = $doubt.Substring($lineEnd)
                if ($after.Contains("'") -and $after -match '`|\$\(') {
                    [void]$script:denials.Add("ambiguous heredoc; the command cannot be classified: $command")
                    break
                }
            }
        }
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
                        'ask' { [void]$script:asks.Add($delegation.Reason) }
                        'script' { Invoke-CommandScan $delegation.Script ($depth + 1) $delegation.Shell }
                    }
                }
                else {
                    $result = Test-Segment $inner ($inner -join ' ') $true
                    if ($null -ne $result) {
                        if ($result.Decision -eq 'deny') { [void]$script:denials.Add($result.Reason) }
                        elseif ($result.Decision -eq 'ask') { [void]$script:asks.Add($result.Reason) }
                    }
                }
            }
            continue
        }

        # Evaluate EVERY position, not just the head of the segment. A verb
        # reaches command position behind control syntax the guard does not
        # model -- `then rm -rf x`, `if exist x rmdir /s /q x`, `& { Remove-Item
        # ... }`, `try { ... } catch {}`, `xargs -I {} rm -rf {}`. Enumerating
        # keywords would be an endless list of two-shell grammar; scanning every
        # position removes the whole class instead.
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
                    'ask' { [void]$script:asks.Add($delegation.Reason) }
                    'script' { Invoke-CommandScan $delegation.Script ($depth + 1) $delegation.Shell }
                }
                # The rest of this segment is the nested command's own argument.
                break
            }

            $result = Test-Segment $suffix ($suffix -join ' ') $segmentOpensArgs
            if ($null -eq $result) { continue }
            if ($result.Decision -eq 'deny') { [void]$script:denials.Add($result.Reason) }
            elseif ($result.Decision -eq 'ask') { [void]$script:asks.Add($result.Reason) }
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

function Find-BashArithmeticEnd([string]$text, [int]$start) {
    # $start is the first of two opening parentheses. Bash reads the span as
    # arithmetic, where << is a shift, when the inner pair closes right before
    # another ")". Returns the index of that one, or -1. Only a span on one
    # line and free of quoting and nested expansion is trusted: there counting
    # parentheses is all Bash does. Anything else keeps the heredoc reading.
    $depth = 0
    for ($k = $start + 1; $k -lt $text.Length; $k++) {
        $c = $text[$k]
        if ($c -eq '(') { $depth++; continue }
        if ($c -eq ')') {
            $depth--
            if ($depth -gt 0) { continue }
            if ($text[$k + 1] -eq ')') { return $k + 1 }
            return -1
        }
        if ($c -eq '$') {
            if ([string]$text[$k + 1] -notmatch '^[A-Za-z0-9_]$') { return -1 }
            continue
        }
        if ([string]$c -notmatch '^[A-Za-z0-9_ \t+\-*/%<>=!&|^~?:,;.\[\]]$') { return -1 }
    }
    return -1
}

function Split-DriveTokenHeredocs([string]$text, [switch]$JoinFirst) {
    # Heredoc bodies (<< and <<-) and here-string words (<<<) are stdin,
    # which nothing converts. Returns them, and the text with them removed.
    # Expanding holds the bodies Bash expands. Uncertain is the text from the
    # line of the first operator Bash may read differently, or $null when
    # there is none: one in arithmetic, a parameter expansion, a test or a
    # pattern, one whose body a closing substitution cuts off, one with a
    # delimiter that is not a plain word, or any after quoting this scan
    # cannot follow.
    if (-not $text.Contains('<')) { return @{ Text = $text; Bodies = @() } }
    # A continuation can split the operator or precede its word. Preserve
    # pairs so a real line boundary cannot turn into an escaped quote.
    $continuation = '(?<!\\)((?:\\\\)*)\\\r?\n'
    $original = $text
    $flat = $text -replace $continuation, '$1'
    $bodies = New-Object System.Collections.ArrayList
    $expanding = New-Object System.Collections.ArrayList
    $out = New-Object System.Text.StringBuilder
    $pending = New-Object System.Collections.ArrayList
    # Open $( ), <( ) and backtick substitutions, and the brackets of a span
    # where << is not an operator.
    $frames = New-Object System.Collections.Stack
    $plainWord = '^(?:[A-Za-z0-9_.!-]+|''[A-Za-z0-9_.!-]+''|"[A-Za-z0-9_.!-]+"|\\[A-Za-z0-9_.!-]+)$'
    # Neither may hold a quote, so neither can change what the quotes around
    # it mean.
    $plainExpansion = [regex]'\G\$\{(?:[^"''`\\(){}\r\n]|\$\([^"''`\\(){}\r\n]*\)|`[^"''`\\{}\r\n]*`)*\}'
    $plainHereWord = '^(?:"\$\([^"''`\\()\r\n]*\)"|"`[^"''`\\\r\n]*`"|`[^"''`\\\s]*`)$'
    $caseWord = [regex]'\G(?:case|esac)(?![A-Za-z0-9_])'
    $uncertain = -1
    # Git for Windows Bash drops a carriage return wherever it stands, and no
    # Bash splits a word at the other blanks .NET knows.
    if ($text -match '\r(?!\n)|[\f\v\x85\xA0\u1680\u2000-\u200A\u2028\u2029\u202F\u205F\u3000]') { $uncertain = 0 }
    # Both count in the text as given: joining shortens the working copy.
    $removed = 0
    $lineRaw = 0
    $lose = {
        # An operator still waiting for its body is in doubt as well.
        $mark = $lineRaw
        foreach ($waiting in $pending) { if ($waiting.Raw -lt $mark) { $mark = $waiting.Raw } }
        if ($uncertain -lt 0 -or $mark -lt $uncertain) { $uncertain = $mark }
    }
    $continued = $false
    $escapeEnd = -1
    $quotedTicks = 0
    $quote = [char]0
    $joined = 0
    if ($JoinFirst) { $text = $flat; $joined = [int]::MaxValue }
    $i = 0
    while ($i -lt $text.Length) {
        if ($i -ge $joined) {
            # Join one command line at a time. A heredoc body follows the rule
            # of its own delimiter, so it must still hold its line breaks.
            $lineEnd = $i
            while ($true) {
                $lineEnd = $text.IndexOf("`n", $lineEnd)
                if ($lineEnd -lt 0) { $lineEnd = $text.Length; break }
                $k = $lineEnd - 1
                if ($k -ge $i -and $text[$k] -eq "`r") { $k-- }
                $slashes = 0
                while ($k -ge $i -and $text[$k] -eq '\') { $slashes++; $k-- }
                if ($slashes % 2 -eq 0) { break }
                $lineEnd++
            }
            $line = $text.Substring($i, $lineEnd - $i) -replace $continuation, '$1'
            $continued = ($line.Length -ne $lineEnd - $i)
            $lineRaw = $i + $removed
            $removed += $lineEnd - $i - $line.Length
            $text = $text.Substring(0, $i) + $line + $text.Substring($lineEnd)
            $joined = $i + $line.Length + 1
            if ($i -ge $text.Length) { break }
        }
        $ch = $text[$i]
        $next = $text[$i + 1]
        if ($quote -eq [char]0 -and $ch -eq '$' -and $next -eq "'") {
            $literal = Read-BashAnsiQuote $text $i
            if ($literal.Error) {
                # The read may have met a continuation on a line not joined yet.
                . $lose
                $doubt = $original.Substring($uncertain)
                $fallback = @{ Text = $flat; Bodies = @() }
                if (-not $JoinFirst) { $fallback = Split-DriveTokenHeredocs $original -JoinFirst }
                $fallback.Uncertain = $doubt
                return $fallback
            }
            [void]$out.Append($text, $i, $literal.End - $i + 1)
            $i = $literal.End + 1
            continue
        }
        # Inside backticks inside double quotes a backslash follows other rules.
        if ($ch -eq '\' -and $quotedTicks -gt 0) { . $lose }
        if ($ch -eq '\' -and $i + 1 -lt $text.Length -and
            (Test-QuoteEscape $ch $next $quote 'Bash')) {
            [void]$out.Append($text, $i, 2); $i += 2; $escapeEnd = $i; continue
        }
        if ($quote -ne [char]0) {
            if ($ch -eq $quote) { $quote = [char]0 }
            elseif ($quote -eq '"' -and $ch -eq '`') {
                $frames.Push(@{ Kind = 'tick'; Quote = $quote; Parens = 0 })
                $quotedTicks++
                $quote = [char]0
                [void]$out.Append($ch); $i++; continue
            }
            elseif ($quote -eq '"' -and $ch -eq '$' -and $next -eq '(' -and $text[$i + 2] -ne '(') {
                # A substitution starts its own quoting, until its parenthesis.
                $frames.Push(@{ Kind = 'sub'; Quote = $quote; Parens = 0 })
                $quote = [char]0
                [void]$out.Append($text, $i, 2); $i += 2; continue
            }
            elseif ($quote -eq '"' -and $ch -eq '$' -and $next -eq '(') {
                $close = Find-BashArithmeticEnd $text ($i + 1)
                if ($close -gt $i) { [void]$out.Append($text, $i, $close - $i + 1); $i = $close + 1; continue }
                . $lose
            }
            elseif ($quote -eq '"' -and $ch -eq '$' -and $next -eq '{') {
                $plain = $plainExpansion.Match($text, $i)
                if ($plain.Success) { [void]$out.Append($plain.Value); $i += $plain.Length; continue }
                . $lose
            }
            [void]$out.Append($ch); $i++; continue
        }
        $top = $null
        if ($frames.Count -gt 0) { $top = $frames.Peek() }
        $bracketed = ($null -ne $top -and $top.Kind -eq 'span')
        if ($ch -eq "'" -or $ch -eq '"') {
            # Arithmetic and patterns do not quote the way a command does.
            if ($bracketed -and -not $top.Test) { . $lose }
            $quote = $ch; [void]$out.Append($ch); $i++; continue
        }
        if ($ch -eq '\' -and $i + 1 -lt $text.Length -and $next -ne "`n") {
            [void]$out.Append($ch); [void]$out.Append($next); $i += 2; $escapeEnd = $i; continue
        }
        $previous = [char]0
        if ($i -gt 0) { $previous = $text[$i - 1] }
        $atWord = ($i -eq 0 -or ($i -ne $escapeEnd -and " `t`n;&|()".IndexOf($previous) -ge 0))
        if ($ch -eq '#' -and $atWord -and -not $bracketed -and $previous -eq ')') {
            # After a subshell this starts a comment. After a substitution,
            # arithmetic or an array it is part of the word.
            . $lose
        }
        elseif ($ch -eq '#' -and $atWord -and -not $bracketed) {
            # A comment: Bash reads no quote, bracket or operator in it. It
            # ends with its line, which a joined continuation has hidden, or
            # with the backticks around it.
            if ($continued) { . $lose }
            $stop = $text.IndexOf("`n", $i)
            if ($stop -lt 0) { $stop = $text.Length }
            if (@($frames | Where-Object { $_.Kind -eq 'tick' }).Count -gt 0) {
                $tick = $text.IndexOf('`', $i)
                if ($tick -ge 0 -and $tick -lt $stop) { $stop = $tick }
            }
            [void]$out.Append($text, $i, $stop - $i); $i = $stop; continue
        }
        if ($frames.Count -gt 0 -and $atWord -and $caseWord.Match($text, $i).Success) { . $lose }
        if ($ch -eq '`') {
            if ($null -ne $top -and $top.Kind -eq 'tick') {
                [void]$frames.Pop()
                if ($top.Quote -ne [char]0) { $quotedTicks-- }
                $quote = $top.Quote
                if (@($pending | Where-Object { $_.Depth -gt $frames.Count }).Count -gt 0) { . $lose }
            }
            else { $frames.Push(@{ Kind = 'tick'; Quote = [char]0; Parens = 0 }) }
            [void]$out.Append($ch); $i++; continue
        }
        if ($ch -eq '(' -and $next -eq '(' -and '<>'.IndexOf($previous) -lt 0) {
            $close = Find-BashArithmeticEnd $text $i
            if ($close -gt $i) { [void]$out.Append($text, $i, $close - $i + 1); $i = $close + 1; continue }
            $frames.Push(@{ Kind = 'span'; Closer = [char]')' })
            $frames.Push(@{ Kind = 'span'; Closer = [char]')' })
            [void]$out.Append($text, $i, 2); $i += 2; continue
        }
        if ($next -eq '(' -and -not $bracketed -and
            (($ch -eq '$' -and $text[$i + 2] -ne '(') -or $ch -eq '<' -or $ch -eq '>')) {
            $frames.Push(@{ Kind = 'sub'; Quote = [char]0; Parens = 0 })
            [void]$out.Append($text, $i, 2); $i += 2; continue
        }
        if ($ch -eq '$' -and ($next -eq '{' -or $next -eq '[')) {
            $closer = [char]'}'
            if ($next -eq '[') { $closer = [char]']' }
            # The word of a parameter expansion quotes as a command does.
            $frames.Push(@{ Kind = 'span'; Closer = $closer; Test = ($next -eq '{'); Word = $true })
            [void]$out.Append($text, $i, 2); $i += 2; continue
        }
        if ($bracketed) {
            $nested = ($top.Test -and -not $top.Word)
            if ($ch -eq '(') { $frames.Push(@{ Kind = 'span'; Closer = [char]')'; Test = $nested }) }
            elseif ($ch -eq '[') { $frames.Push(@{ Kind = 'span'; Closer = [char]']'; Test = $nested }) }
            elseif ($ch -eq '{') { $frames.Push(@{ Kind = 'span'; Closer = [char]'}'; Test = $nested }) }
            elseif ($ch -eq $top.Closer) { [void]$frames.Pop() }
        }
        elseif ($ch -eq '[') {
            # A test, a subscript or a pattern: part of a word, quoted as one.
            $frames.Push(@{ Kind = 'span'; Closer = [char]']'; Test = $true })
        }
        elseif ($ch -eq '(' -and '@?*+!'.IndexOf($previous) -ge 0) {
            $frames.Push(@{ Kind = 'span'; Closer = [char]')' })
        }
        elseif ($ch -eq '(' -and $null -ne $top) { $top.Parens++ }
        elseif ($ch -eq ')' -and $null -ne $top -and $top.Kind -eq 'sub') {
            if ($top.Parens -gt 0) { $top.Parens-- }
            else {
                [void]$frames.Pop()
                $quote = $top.Quote
                # Bash ends a body at the parenthesis that closes its command.
                if (@($pending | Where-Object { $_.Depth -gt $frames.Count }).Count -gt 0) { . $lose }
                [void]$out.Append($ch); $i++; continue
            }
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
                    if ($literal.Error) {
                        . $lose
                        return @{ Text = $flat; Bodies = @(); Uncertain = $original.Substring($uncertain) }
                    }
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
                # The word loop above follows no substitution inside quotes.
                if ($word -match '`|\$[({]' -and $word -notmatch $plainHereWord) { . $lose }
                [void]$out.Append($text.Substring($i, $wordStart - $i))
                [void]$bodies.Add($word)
                # ANSI-C whitespace can introduce a path boundary invisible in the raw word.
                if ($partStart -ne $wordStart) { [void]$bodies.Add($decodedWord) }
                $i = $j
                continue
            }
            [void]$out.Append($text.Substring($i, $j - $i))
            # Any quoting in the delimiter word makes the body literal.
            if ($bracketed -or $word -notmatch $plainWord) { . $lose }
            if ($decodedWord.Length -gt 0) {
                [void]$pending.Add(@{ Delimiter = $decodedWord; StripTabs = $stripTabs; Expands = ($word -ceq $decodedWord)
                    Raw = $lineRaw; Depth = $frames.Count })
            }
            $i = $j
            continue
        }
        if ($ch -eq "`n" -and $pending.Count -gt 0) {
            # A line break inside such a span does not start the body.
            if ($bracketed) { . $lose }
            [void]$out.Append($ch)
            $position = $i + 1
            foreach ($heredoc in $pending) {
                $body = New-Object System.Text.StringBuilder
                $terminated = $false
                while ($position -lt $text.Length) {
                    $lineEnd = $text.IndexOf("`n", $position)
                    if ($lineEnd -lt 0) { $lineEnd = $text.Length }
                    $line = $text.Substring($position, $lineEnd - $position)
                    $position = $lineEnd + 1
                    # Bash joins a continued line before it looks for the
                    # delimiter, and only in a body that expands.
                    while ($heredoc.Expands -and $position -le $text.Length -and $line -match '(?<!\\)(?:\\\\)*\\\r?\z') {
                        $lineEnd = $text.IndexOf("`n", $position)
                        if ($lineEnd -lt 0) { $lineEnd = $text.Length }
                        $line = ($line -replace '\\\r?\z', '') + $text.Substring($position, $lineEnd - $position)
                        $position = $lineEnd + 1
                    }
                    $candidate = $line.TrimEnd("`r")
                    if ($heredoc.StripTabs) { $candidate = $candidate.TrimStart("`t") }
                    if ($candidate -ceq $heredoc.Delimiter) { $terminated = $true; break }
                    [void]$body.Append($line).Append("`n")
                }
                [void]$bodies.Add($body.ToString())
                if ($heredoc.Expands) { [void]$expanding.Add($body.ToString()) }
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
    $doubt = $null
    if ($uncertain -ge 0) { $doubt = $original.Substring([Math]::Min($uncertain, $original.Length)) }
    return @{ Text = $out.ToString(); Bodies = @($bodies.ToArray()); Expanding = @($expanding.ToArray()); Uncertain = $doubt }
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
        # Unparseable: every token is refused (fail closed).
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

    # Evaluate EVERY segment of EVERY candidate before deciding. An early ask
    # must not mask a later deny: `rm -r a && rm -rf b` is a deny, because
    # approving the prompt would run both.
    $script:denials = New-Object System.Collections.ArrayList
    $script:asks = New-Object System.Collections.ArrayList
    $commandShell = Get-CommandShell $payload.tool_name
    $script:driveTokenCwdLetter = Get-DriveTokenCwdLetter $payload.cwd

    foreach ($command in $commands) {
        Invoke-CommandScan $command 0 $commandShell
        $script:driveTokenHedge = ($command -match $driveTokenDirectoryChange)
        Invoke-DriveTokenScan $command $commandShell 0
    }

    $denials = @($script:denials | Select-Object -Unique)
    $asks = @($script:asks | Select-Object -Unique)

    if ($denials.Count -gt 0) {
        [Console]::Error.WriteLine("Blocked by $GuardProfile guard: " + ($denials -join ' | '))
        exit 2
    }
    if ($asks.Count -gt 0) {
        $askReason = ($asks -join ' | ') + " ($GuardProfile guard)"
        if ([string]::IsNullOrWhiteSpace($permissionMode) -or $permissionMode -in @('auto','bypassPermissions')) {
            [Console]::Error.WriteLine(
                "Blocked by $GuardProfile guard: confirmation is required, but permission mode " +
                "'$permissionMode' has no verified owner confirmation for this guard. Use default mode " +
                "and retry, or run the command manually. $askReason"
            )
            exit 2
        }
        $decision = @{
            hookSpecificOutput = @{
                hookEventName            = 'PreToolUse'
                permissionDecision       = 'ask'
                permissionDecisionReason = $askReason
            }
        }
        [Console]::Out.WriteLine(($decision | ConvertTo-Json -Compress -Depth 5))
        exit 0
    }
    exit 0
}
catch {
    [Console]::Error.WriteLine("Guard failed to evaluate the command and is failing closed: $_")
    exit 2
}
