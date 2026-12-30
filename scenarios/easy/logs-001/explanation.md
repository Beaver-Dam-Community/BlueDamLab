# Keep an explicit set of diagnostic fields

Follow the denied request first. Support needs to find records 1 and 3 together, even though a successful request appears between them. Masking every field hides the sensitive values but also gives both requests the same identifier and obscures their results.

Set the default to `drop` and copy `request_id`, `operation` and `result`. The support trace is intact and new fields stay out of the logs. A default of `mask` also works with the same three overrides. It preserves the existence of other fields while replacing their entire values.

The starter masks the password. Adding a mask for the session token fixes the second credential field, but the default still copies the new `client_context` object. Check the final requirement to see how the policy behaves as the service evolves.
