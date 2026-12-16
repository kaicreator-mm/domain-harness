# Domain Harness 0.11.11 — immutable SDK acquisition

The SDK is the existing exact R4 package set, not a new package build or npm release. The separately versioned consumer-kit contains only consumer-side tools and guidance. R4 exact final CI #3509 passed; R5 changes require their own CI. No SDK runtime/package modifications.

## Obtain the exact package bundle

Owner-controlled Google Drive: DomainHarness/0.11.11/distribution/dh-sdk-0.11.11-r4-exact.tar.gz
[Drive file](https://drive.google.com/open?id=1cRYplNZLoGG1qUwHkY1Nf36LoEtEdvpY)

Archive SHA-256: c3607b166123ffd32afa25377b418a3af0c77978e98b5f936760ec72a6bf0e81
Size: 1521910 bytes. Verify digest before extracting into a new directory. The bundle contains manifest.json and packs/ with 13 original npm tarballs. It does not contain credentials, model weights, project data or registry configuration. No sharing settings were changed. If access is unavailable, ask the owner for access; do not make the file public or substitute an arbitrary version.

Node.js >=22.12.0, npm supporting lockfileVersion 3. Actual verification Node 24.21.0 / npm 11.19.0, Linux. Use an empty/new project path; the installer refuses existing directories. It checks the exact manifest and selected tarball SHA-256/SHA-512, calculates internal dependency closure and installs from a pinned portable lockfile. It never invokes npm publish.

```sh
# SDK only (no optional Ext)
node consumer-kit/distribution/install.mjs /path/to/extracted-bundle /path/to/new-app
# Example: SDK plus asset and solver; ext-data included transitively
node consumer-kit/distribution/install.mjs /path/to/extracted-bundle /path/to/new-app-with-ext asset solver
# All 13 packages (only when actually needed)
node consumer-kit/distribution/install.mjs /path/to/extracted-bundle /path/to/new-app-full --all
```

Use --offline only when the external pinned npm dependencies are already cached. The archive is not a complete offline mirror: the SDK uses @photostructure/sqlite, yaml, node-addon-api and node-gyp-build from their locked registry artifacts, and the exact patched xstate is bundled inside the SDK. npm ci --ignore-scripts --no-audit --no-fund intentionally avoids unapproved dependency hooks. A native platform without a compatible prebuilt SQLite binary may need an explicitly reviewed platform setup. Windows and macOS were not run in this task. No npm credentials are required for the local SDK tarballs; external registry/proxy access is governed by the consumer environment.

The new app has vendor/*.tgz, package.json, package-lock.json and distribution-receipt.json. Keep vendor tarballs with the lockfile (or restore the same bytes from the verified Drive archive before npm ci). The relative file dependencies make the project relocatable. Each requested Ext is version 0.11.11 and all internal dependencies are exact. Do not replace files under the same version. For an existing app, use this generated project as a verified dependency/lock reference, integrate intentionally on a separate branch, resolve other app dependencies normally and run its own tests; do not overwrite its package.json/lock. Upgrade by staging a new version in a separate working directory or branch; rollback by restoring prior package/lock/vendor bytes and running npm ci. Do not claim rollback across arbitrary application state.

Package root imports only; SDK root Skill is node_modules/@kaicreator/domain-harness/skills/domain-harness-spec/SKILL.md. Ext package root SKILL.md and skills/index.json guide use. The actual 115 leaf Skills are in the packages. No source worktree fallback. Scope registry is not configured on the checked host; the known CI registry is a build/test endpoint, not verified distribution authority. No registry write or publication attempted. If approved private registry is introduced, verify existing version content and rights before publishing, never overwrite or unpublish.

## Actual verification
Three fresh consumer installs (SDK-only, selective asset/solver+data, all13); actual native quote and solver, budget UNKNOWN, all115 installed leaf hashes and two bundled examples, and relocated consumer reinstall from relative vendor paths. Unknown package, existing directory and corrupt tarball rejected without modifying target. The Drive archive was downloaded through the existing connection and its exact hash verified. See the A01 receipt.
