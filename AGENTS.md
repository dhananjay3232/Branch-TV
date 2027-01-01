# Branch project — Owner instructions

## Strict scope restriction
- Do exactly the work explicitly requested by Dhananjay. Do not add unrelated changes, features, dependencies, designs, phases, or workflows on your own.
- If a necessary change is outside the requested scope, explain it and obtain the owner's approval before making it.
- Do not replace the existing Branch Giant Engine, app behavior, package identity, signing configuration, or branding unless the owner explicitly requests that particular change.
- For the requested mobile visual update, use the original licensed NuvioMobile-Enhanced UI as the visual reference. Preserve Branch branding, Made by Dhananjay, the Branch Giant Engine name, and the existing Branch app behavior. Do not invent a different layout or claim visual parity without testing.
- Retain the existing provider support and FR-Badges. Do not independently add or remove providers or other functionality.
- Only build the requested target. Do not start TV builds when the request is for mobile. Do not add or modify a workflow unless explicitly requested.
- Do not trigger builds, publish releases, change signing keys, or require an uninstall when the owner asks only for code or UI changes. Do not claim an APK is upgrade-compatible without verifying its signing identity and version.
- Report the actual work performed and the actual verified status. Never mark unimplemented or untested work as completed.
- Preserve applicable open-source license notices and required attribution.
 
## Mandatory completion order for Branch Mobile
- Use the original licensed NuvioMobile-Enhanced app as the mobile codebase when the owner requests that migration. Integrate the requested Branch functionality into it; do not rebuild the old TV UI.
- Complete every explicitly requested item and check the source integration before starting the first APK compilation. Do not repeatedly compile incomplete changes or publish partial APKs.
- After source integration, compile only the requested mobile target, inspect actual build errors, fix those errors, and recompile as necessary. Do not call the work 100% complete until the agreed functionality is verified.
- Do not independently expand the task, add phases, or substitute features. Keep to the owner's exact scope. If a genuine blocker prevents completion, state it accurately rather than marking it complete.
- Preserve existing package identity and verified signing continuity; never force an uninstall or publish an incompatible update without the owner's explicit approval.
