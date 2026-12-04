# Document Search — Tenant status release

## Status lookup

An authenticated tenant can look up its own receipt and see Pending until the derived search record is committed. Once the record exists for that tenant and document version, the lookup returns Indexed. A client using another tenant's receipt gets the same response as for an unknown receipt.

## Release conditions

Before tenant-wide enablement, show the status transition using a document from the upload-to-index workflow. Preserve receipt validity during rollback by disabling status lookup independently of ingestion. Use the application identifier `app-document-search`. This document sets no environment, dates, or team assignments.
