# Decision Maintenance Rules

- Record cross-topic technical choices, collaboration practices and temporary development strategies. Keep topic-specific conclusions in the relevant design when practical.
- Use one UTF-8 YAML file per decision and cite its stable ID. Include the title, decision, rationale and status. Add scope only when it clarifies applicability.
- Clarify wording in place. For substantive changes, record a new active decision with a `supersedes` reference to the old ID and mark the old decision inactive in the same change.
- Preserve the old record's other fields. Find its successor by looking for the `supersedes` reference to its ID.
