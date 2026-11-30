# Deployment dry-run discovery

Copy the workflow and script to the corresponding `.github` destinations. Run
this manually from the default branch before provisioning. It checks the named
repository identity and reads the selected `preview`, `dev`, `stage`, or `prod`
environment using GitHub's read-only workflow token. GitHub documents
[`Actions: read` for the environment GET endpoint](https://docs.github.com/en/rest/deployments/environments#get-an-environment).
Adapt the fixed role names when the project uses other environment names.

The job has no GitHub environment, target credential, or deployment operation.
A 404 is reported as **absent or inaccessible** because GitHub may hide a
resource from a token that cannot read it. An unreadable or mismatched repository
is an error, not an absent environment. GitHub Enterprise hosts require a
separately reviewed API adaptation.

A present environment is only inventory, not permission to deploy: environment
and repository owners must independently verify provisioning and protections;
the release and deployment owners must verify eligibility, provenance and
target access. Project-specific deployment simulations, if desired, belong in
separate uncredentialed jobs with reviewed project commands. This discovery
never enables deployment and does not replace the independent preflight.
