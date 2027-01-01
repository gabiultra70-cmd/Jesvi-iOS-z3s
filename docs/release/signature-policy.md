# Full image signature policy

The current XNU source contains a development AMFI stand-in, not a verifier. Its
miniamfi_vnode_check_signature callback marks code blobs as signed and returns
success, marks ad-hoc code as platform code, allows all dyld policy, and reports
AMFI enforcement as disabled. The userland build also documents that custom
system components can run unsigned because of this stand-in.

The release gate in tools/release/signature_policy.py blocks local and hosted
full-image packaging while this policy is present. It does not modify the kernel
or attempt to replace Apple’s trust decisions. Removing the known markers alone
will not certify a future policy; the gate still fails closed until an enforcing
implementation has been reviewed.

The iOS platform requires Apple-issued code signatures for executable code
([Apple Platform Security](https://support.apple.com/guide/security/app-code-signing-process-sec7c917bf14/web)).
An ad-hoc code signature or the AOSP AVB test key is not an Apple platform
signature. The GitHub Actions age identity only decrypts private build inputs.

## What must be true before image packaging

- The runtime must cryptographically validate executable signatures and reject
  missing, invalid, or modified signatures.
- The image must not treat every ad-hoc signature as a platform signature.
- The dyld policy and AMFI boot-argument status must report enforced policy.
- Tests must cover valid and invalid signatures, and a reviewer must inspect the
  implementation and the exact code that the image packages.

Until those conditions can be demonstrated with a supported signing authority,
the workflow should stop before compiling or uploading a flashable ZIP.
