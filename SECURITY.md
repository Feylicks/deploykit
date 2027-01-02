# Security
While this repository is private, contact the owner directly using an established private channel. GitHub private vulnerability reporting is a public-repository feature. If unavailable, request a private contact without disclosing details. Supply affected versions and a sanitized reproduction. Never attach credentials, raw logs, backups or customer code.

Treat projects, dependencies, database dumps, deployment history and CI releases as executable trusted inputs. Keep the checkout and .deploykit private, outside public web roots. On Windows restrict the directory ACL to your user. Review generated files, backup contents and source archives before transferring them. Checksums identify corruption, not authorship. This release candidate has no independent security assessment.

## Operational boundaries

Server database restores bind the recorded engine, name, host and port. Authenticate the server with a trusted CA, protect local client settings, and verify the target account before approval. The backup checksum is stored alongside the file. Keep a separately authenticated recovery copy. A compromised project or history directory is outside the trust boundary.

The test suite uses ephemeral database credentials, private Docker networking, self-signed test identities and no published service ports. No external SMTP recipients are used. Never reuse these fixtures for production. Do not expose the local Docker daemon or mount its socket in test containers.
