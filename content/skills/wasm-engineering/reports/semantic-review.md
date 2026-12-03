# Review of QMD neighborhoods

The corpus query report records the candidate files, score, expected path, and rank for each fixed question. A targeted diagnostic question tests whether error terminology improves retrieval alongside the general host-mismatch question. An absent rank means the expected page fell outside the results returned for that query. Every expected page is also retrieved by path and checked against its title.

| Candidate action | Review decision |
| --- | --- |
| Relate the runtime-format synthesis and the glossary | Their high mutual relevance comes from common format and interface terminology. Keep the glossary's definitions and the format guide's debugging decision as separate reading paths. A conceptual cross-link is appropriate when it gives the reader a direct glossary entry. |
| Merge the JavaScript host probes into the runtime-format synthesis | They share host and module vocabulary. Keep the executable Node and Deno evidence in the probe record so engine-specific observations remain easy to repeat and cite. |
| Split the Workers integration synthesis by toolchain | The source and workflow guide distinctions already give separate entry points for Go, TinyGo, Rust library bindings, and a full Rust Worker. Keep the synthesis focused on the shared loader contract and the independent initialization paths. |
| Relate local performance evidence to the Workers host contract | A review can link a measurement claim to the local runtime contract and host-specific timer documentation. A ranking similarity on its own gives no support for portability or performance. |

[Ranked queries and inferred neighbors](qmd.json) · [Explicit graph](graph.json)
