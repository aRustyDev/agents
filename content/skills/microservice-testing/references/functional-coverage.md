# Functional coverage

Give each case one observable claim, concrete setup and input, an action, and an assertion on the result or state. Choose the lowest level that exposes the failure. Add wider coverage where the risk depends on real boundaries or deployed configuration.

| Level | Choose it when the failure depends on |
| --- | --- |
| Unit | Local logic, such as a deterministic retry decision, validation rule, or event/version comparison |
| Contract | A boundary's wire format, compatibility, context, error semantics, or interaction obligations |
| Component | One service's behavior from its public ingress through its own state, using controlled substitutes at dependency boundaries as needed |
| Integration | Actual client and provider, broker, store, transaction, credentials, or runtime configuration working together |
| End-to-end | A critical user-visible journey across deployed services, including the state or result that completes the journey |

For each in-scope requirement, identify which case can falsify it and which evidence can prove execution. Trace the expected observable outcome and every required write, publication, and acknowledgement back to the accountable service or interaction. A contract case can demonstrate payload compatibility while an integration case checks the commit or settlement semantics of the actual dependency.

Prefer named fixture data and fresh or reset state. Cover meaningful boundaries and invalid inputs with assertions about both the response and any forbidden side effects. For a behavior the design leaves open, record the missing policy, affected operation, and case or assertion that depends on it. If the implementation exhibits an undocumented behavior, record it as an observation and cite the implementation or run.
