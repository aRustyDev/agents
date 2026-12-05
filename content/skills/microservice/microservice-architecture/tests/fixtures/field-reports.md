# Field Reports requirements

## Submit a report

An authenticated field technician can submit a visit report. A receipt confirms that the submitted report is durably recorded. A retry with the same submission identifier must return the original receipt.

## Export reports

A supervisor can request a CSV of accepted reports. A requested export may finish asynchronously. Uploads must remain available while exports are delayed or unavailable. The CSV must include only reports the supervisor is authorized to see.

## Operating constraints

A single team will operate the first release. Deployment platform, runtime placement, storage technology, rollout process, and detailed operator ownership are undecided.
