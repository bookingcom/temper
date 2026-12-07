---
stages: [intent, plan, build, review, rca, fix]
---

# Pack: security

## Rules that block
- Do not put input of a user into an SQL text. Use parameters.
- Do not show input of a user in HTML without the escape of the framework.
- Do not put a secret or a key in the code.
- Do not write sensitive data (a secret, a token, personal data) to a log.
- Do not show a stack trace to a user.
- Each endpoint that is not public checks who calls it and what that caller can do.

## Rules that warn
- Check each input at the edge of the system: its type, form, length and range.
- Use HTTPS for each call to an external service.
- Use a strong hash for a secret of a user (bcrypt, scrypt, Argon2).
- A token for access ends in one hour or less.
- An endpoint of login has a rate limit.
- An error goes to one handler that does not show internal details.

## For each stage
- **Intent:** when the request touches login, money, personal data or access rights, write a criterion for
  the case that must fail (for example: a user with no right gets an error).
- **Plan:** put the check of access in the same group as the endpoint that needs it.
- **Review:** a break of a rule that blocks is a finding at the level `high` or `critical`.
