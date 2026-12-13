# Security policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 0.1.x   | yes       |

## Reporting a vulnerability

Please open a private security advisory on GitHub
(Security → Report a vulnerability), or contact the maintainer via the
repo's contact details. Please do not open public issues for
vulnerabilities.

## Notes specific to this project

- The session file (`~/.iggrab/session`) contains your Instagram login
  cookies and is created with `0600` permissions. Never commit or share it.
- iggrab is a wrapper around instaloader; vulnerabilities in instaloader
  itself should be reported upstream
  (https://github.com/instaloader/instaloader).
