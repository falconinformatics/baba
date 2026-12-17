# Security policy

BABA — Falcon Informatics. Source: <https://github.com/falconinformatics/baba>

## Supported versions

Security fixes are made to the latest release of BABA only. Please upgrade before reporting
a problem, and check that it still occurs on the latest version.

| Version | Supported |
|---|---|
| 0.8.91 (latest) | Yes |
| 0.8.9 | Yes |
| 0.6.9, 0.6.2 and 0.6.1 | No: upgrade to the latest release |
| Earlier internal development builds (never published) | No |

## Reporting a vulnerability

Please report suspected vulnerabilities **privately**. Do not open a public issue, pull
request or discussion for them.

1. Use GitHub's private vulnerability reporting for this repository, if it is enabled
   (the **Security** tab, then **Report a vulnerability**), or
2. email **info@falconinformatics.com** with the subject "BABA security report".

Please include: the BABA version (`baba --version`), your Python version and operating
system, what you did, what you expected and what happened, and, if you can, a minimal input
file or script that reproduces it. Please use synthetic data: do not send real personal or
confidential data.

## What to expect

- We will acknowledge your report and keep you informed as we investigate it. BABA is
  maintained by a small team, so we cannot promise a fixed response time.
- We ask for coordinated disclosure: please give us reasonable time to prepare and release
  a fix before you publish details.
- Confirmed issues are fixed in a new release and described in the
  [changelog](CHANGELOG.md). We credit reporters who want to be credited.

## Scope

BABA is a local application and library. It reads files you give it, writes files you ask
it to write and makes no network connections of its own (see
[docs/security-and-privacy.md](docs/security-and-privacy.md)). Examples of issues in scope: a data file that makes BABA write outside the
path you chose, run code, overwrite your source file, or produce an export or HTML report
that executes content from the dataset when opened in a spreadsheet program or a browser;
and a file that exhausts resources far beyond its size.

Out of scope: the behaviour of Excel, LibreOffice or a browser themselves; vulnerabilities
in third-party packages (report those to the package; tell us if BABA's minimum versions
need raising); and problems that require an attacker who can already run code as you or
edit BABA's installed files.

## Protections in BABA

The protections BABA applies when reading files, exporting data and writing reports (formula
protection, ZIP-bomb limits, atomic writes, HTML escaping, error-message hygiene) are described
in [docs/security-and-privacy.md](docs/security-and-privacy.md). They are engineering
measures, not certifications or guarantees.
