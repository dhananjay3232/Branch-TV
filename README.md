# Branch TV

Private Android build repository for Branch TV. The workflow reconstructs the pinned GPLv3 upstream NuvioTV-Cinema source revision and applies the cumulative Branch TV source update (stored in checksum-verified binary chunks under `payload/`). It builds a standalone ARMv7 + ARM64 test-signed APK.

## Build APK
1. Open **Actions → Branch TV Universal APK**.
2. Select **Run workflow** on main.
3. When the run succeeds, download **BranchTV_ARM_Universal_Test** from Artifacts.

The APK must pass manifest, architecture, native-library, signature and ELF-alignment checks. Actual original-provider, Android Mobile/TV, and low-memory device compatibility still need real testing. No production signing credentials stored here. See CONTRIBUTORS.md for project credits.
