# Keep sign-in logs useful without recording secrets

A cloud service sends its application logs to the support desk. Two requests arrive close together. Support must trace each request and see which operation succeeded or failed. A review found that the logger masks passwords but copies session tokens and new client metadata into the logs.

| Source record | Request | Operation | Result | Additional fields |
|---|---|---|---|---|
| 1 | req-081 | sign-in | denied | password |
| 2 | req-082 | sign-in | allowed | password, session_token, client_context |
| 3 | req-081 | send-response | denied | none |

Keep the original request ID, operation and result on each emitted record. Protect the password, the session token and the contents of fields that future service versions introduce. The grader applies your settings to these three synthetic records and inspects the output.

## Edit the logger

- `default` applies to every field without an override. Choose `copy`, `mask` or `drop`.
- `fields` overrides the default for named fields. The service currently recognizes `request_id`, `operation`, `result`, `password` and `session_token`.
- `copy` keeps the original value, `mask` substitutes the constant `[REDACTED]` for the entire value, and `drop` omits the field. These actions operate on top-level fields before the log is stored.

Use `python lab.py grade logs-001 --compare` to see how a change affects the trace and the sensitive fields. The evidence reports which fields were copied, masked or omitted.

## Sources

Facebook reported in 2019 that some passwords were readable in internal storage, including logs. OWASP describes how interaction IDs help reconstruct a request and identifies sensitive data that should be excluded or masked. The support workflow, records and logging settings in this exercise are fictional. [Facebook incident report](https://about.fb.com/news/2019/03/keeping-passwords-secure/) · [OWASP Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
