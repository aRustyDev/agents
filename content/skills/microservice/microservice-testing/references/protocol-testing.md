# Protocol testing

Read the contract and identify producer, consumer, payload owner, interaction mode, wire protocol and transport, supported versions, and identity/context scope. Treat each direction independently when the contract distinguishes request, response, event, and settlement.

- **Compatibility** — Exercise supported old/new producer and consumer combinations during rollout. Cover required and optional fields, additive changes, defaults, unknown fields or event types, and defined handling for unsupported versions. Link any unsupported combination to the documented compatibility policy.
- **Payload and protocol** — Use representative bytes or frames. Check encoding, media type, framing, version negotiation, size boundaries, and the observable response or delivery disposition. Use the real protocol/client for behavior that depends on framing, streaming, or transport.
- **Identity and context** — Check permitted caller, action, resource, and scope in the setup. Assert the intended tenant, request, trace, or correlation context arrives at each handoff and that missing or mismatched context gets the documented disposition. Use fixture identities and scrub secrets from evidence.
- **Errors and recovery** — Trigger defined errors and assert their wire representation, durable state, retryability, and recovery path. For messages, cover delivery, redelivery, settlement, and ordering when specified. Preserve a minimal reusable pair of request/response or event/settlement examples.

Use schema validation for structural constraints and exercise behavioral obligations with provider/consumer or integration cases. Record an explicit gap when a required wire, version, authorization, or failure rule cannot be inferred from the source.
