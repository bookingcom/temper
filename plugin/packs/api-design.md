---
stages: [intent, plan, build, review, fix]
---

# Pack: api-design

## Rules that block
- Write the types of the request, of the response and of each error before the code that handles them.
- Check each input at the edge of the API (the handler), not inside the logic. Input from outside is not
  trusted.
- Each error has the same form in each endpoint. Do not send a stack trace or the text of an exception.
- Do not remove or rename a field that a client needs, and do not change its type. Add a new field, or make a
  new version.

## Rules that warn
- Use one form of names (`camelCase` or `snake_case`) in each part of the API: paths, parameters, fields.
  Use the form that the API uses already.
- `PUT` and `DELETE` give the same result when a client sends them two times. A `POST` that makes a thing can
  take a key that stops a second copy.
- A path names a thing, not an action: `/users/{id}`, not `/getUser`.
- An endpoint that gives a list has a limit and a way to get the next part of the list.
- A new required field in a request breaks the clients. Make it optional, or make a new version.

## For each stage
- **Intent:** when the request changes an API, write a criterion for each changed field, status or error.
  Name each client that uses the API, when the code shows it.
- **Plan:** put the types first, in the group that adds the endpoint.
- **Review:** a break of a rule that blocks is a finding at the level `high`. A break of a rule that warns is a
  finding at the level `medium`.
