<div align="center">

<img src="docs/branch-header.svg" alt="Branch — a unified media experience for Android TV and mobile" width="100%">

<p>
  <a href="https://github.com/dhananjay3232/Branch-TV/releases"><img alt="Download APKs" src="https://img.shields.io/badge/DOWNLOAD-APK_RELEASES-42dca5?style=for-the-badge&logo=android&logoColor=white"></a>
  <a href="https://github.com/dhananjay3232/Branch-TV/actions/runs/53040956978"><img alt="Verified CI run: success" src="https://img.shields.io/badge/CI_BUILD-PASSED-177b59?style=for-the-badge&logo=githubactions&logoColor=white"></a>
  <a href="https://github.com/gadgetcue/NuvioTV-Cinema/blob/c2e9d36075b2756ee08bafc6c1bf9cf9419ba129/LICENSE"><img alt="Upstream GPLv3" src="https://img.shields.io/badge/LICENSE-GPL--3.0-805ad5?style=for-the-badge"></a>
</p>

[Downloads](#download-branch) · [Experience](#the-branch-experience) · [Engine](#how-the-giant-engine-works) · [Compatibility](#source-compatibility) · [Build](#build-and-verification) · [Credits](#credits--license)

</div>

---

## Download Branch

<div align="center">

<a href="https://github.com/dhananjay3232/Branch-TV/releases"><img src="https://img.shields.io/badge/ANDROID_TV-32--BIT-23b887?style=for-the-badge&amp;logo=android&amp;logoColor=white" alt="TV ARM32 — open release downloads"></a>
<a href="https://github.com/dhananjay3232/Branch-TV/releases"><img src="https://img.shields.io/badge/ANDROID_TV-64--BIT-7153cf?style=for-the-badge&amp;logo=android&amp;logoColor=white" alt="TV ARM64 — open release downloads"></a>
<a href="https://github.com/dhananjay3232/Branch-TV/releases"><img src="https://img.shields.io/badge/ANDROID_MOBILE-64--BIT-197ac9?style=for-the-badge&amp;logo=android&amp;logoColor=white" alt="Mobile ARM64 — open release downloads"></a>

</div>

Choose the APK that matches your device's operating system ABI. A 64-bit processor does not necessarily mean a TV runs a 64-bit Android OS.

| Edition | APK | Architecture | Input / default mode |
|:--|:--|:--|:--|
| **Branch TV 32-bit** | [Branch-TV-32bit.apk](https://github.com/dhananjay3232/Branch-TV/releases) | `armeabi-v7a` | TV remote / Cinema |
| **Branch TV 64-bit** | [Branch-TV-64bit.apk](https://github.com/dhananjay3232/Branch-TV/releases) | `arm64-v8a` | TV remote / Cinema |
| **Branch Mobile 64-bit** | [Branch-Mobile-64bit.apk](https://github.com/dhananjay3232/Branch-TV/releases) | `arm64-v8a` | Touch / Cinema |

**Build evidence:** [Successful GitHub Actions run #11](https://github.com/dhananjay3232/Branch-TV/actions/runs/53040956978) completed compilation, APK validation, artifact upload and the pre-release publishing job. The [build artifact](https://github.com/dhananjay3232/Branch-TV/actions/runs/53040956978/artifacts/18363461483) contains the three APKs, SHA-256 sums and verification report.

> These are test-signed pre-release builds, not production-signed releases. Read the release notes and verify the checksum. An existing installation with a different signing certificate may need to be removed first. Back up your app settings before uninstalling. This is a private repository; downloads require authorized GitHub access.

## The Branch experience

Branch is a media client based on the open-source NuvioTV-Cinema project, extended with a device-local provider engine. Its aim is to bring authorized media services, personal libraries and compatible extensions into one familiar Cinema-style viewing experience rather than switching between multiple apps.

<p align="center"><img src="docs/branch-interface.svg" alt="Illustrative layout of Branch Cinema TV and mobile screens, showing a featured hero, playback actions, media rows and source details" width="100%"></p>

*Illustrative layout based on the current source components, not a live screenshot or device-test result.*

| Experience | Implementation |
|:--|:--|
| **Cinema home** | Cinematic hero, media rows, play, library and detail controls; dedicated builds start in Cinema and advanced mode. |
| **TV navigation** | Remote focus and television layouts. |
| **Mobile navigation** | Touch targets and compact/portrait layouts adapted from the existing interface. |
| **Source management** | Separate Nuvio and CloudStream repository inputs, add-on import, direct JS and repository-preview paths. |
| **Playback** | Existing Media3 / MPV player paths, compact source rows and available source information. |
| **Account** | QR login with fallback instructions; requires a correctly configured account backend. |
| **Help & support** | Source documentation references within the existing Settings/About area. |

Classic and Grid layouts are mapped to Cinema by the source overlay. The separate Modern layout remains in the source; the dedicated build workflow chooses Cinema by default.

## How the Giant Engine works

The **Branch Parent Engine** coordinates provider execution. Each source is routed to the appropriate available adapter and runtime instead of running every engine at startup.

<p align="center"><img src="docs/branch-engine.svg" alt="Color-coded Giant Engine component map: parent engine, trust and routing, script interpreters, host and native kernels, network sources, media and compatibility" width="100%"></p>

<details>
<summary><strong>Detailed provider execution flow</strong></summary>

```mermaid
flowchart TD
    A["Branch Cinema UI<br/>TV · Mobile"] --> B["Source Manager<br/>Links · repositories · signed packages"]
    B --> C["Branch Parent Engine<br/>Admission · lifecycle · failure handling"]
    C --> D["Validation and permissions<br/>Manifest · trust · origins · operations"]
    D --> E["Runtime and adapter registries"]
    E --> F["Script providers<br/>QuickJS · Python · Lua · Dart · WASM"]
    E --> G["Bundled native routes<br/>C · C++ · Rust"]
    E --> H["HTTP / JSON · IPTV<br/>DLNA · network files"]
    F --> I["Bounded, normalized results"]
    G --> I
    H --> I
    I --> J["Catalog · search · details · episodes · streams"]
    J --> A
    J --> K["Media3 / MPV playback"]
    classDef core fill:#17634e,stroke:#55e4ad,color:#fff
    classDef layer fill:#203c36,stroke:#6b9a8b,color:#fff
    class C,D,E core
    class F,G,H,I,J,K layer
```

</details>

1. **Import** — select the source type, enter an approved link or import a supported package.
2. **Validate** — inspect the format, requested operations and network origins; review trust and permissions for signed packages.
3. **Route** — resolve the required runtime and adapter; reject unsupported combinations rather than pretending they work.
4. **Execute** — use the appropriate bounded interpreter, bundled native route or protocol adapter with resource and failure controls.
5. **Normalize** — produce compatible catalog, search, metadata, episode and stream results for the Cinema UI.
6. **Play** — hand a compatible, authorized media stream to the existing player path.

### All 16 registered engine components

| # | Component | Source-level capability |
|--:|:--|:--|
| 1 | JavaScript | QuickJS restricted provider execution; not arbitrary extension SDK compatibility. |
| 2 | Java | Android ART host language, not a downloadable desktop JVM. |
| 3 | Kotlin | Android ART host language, not arbitrary Kotlin package execution. |
| 4 | Dart | Branch bounded Dart-source provider dialect, not the official Dart VM. |
| 5 | Rust | Bundled native route kernel; depends on detected native availability. |
| 6 | Python | Branch bounded Python-source dialect, not full CPython or pip packages. |
| 7 | Lua | Branch bounded Lua-source dialect, not arbitrary Lua modules. |
| 8 | WebAssembly | Restricted i32 WebAssembly interpreter; no WASI or general Wasm modules. |
| 9 | C | Bundled native route kernel; no arbitrary downloaded native code. |
| 10 | C++ | Bundled native route kernel; no arbitrary downloaded native code. |
| 11 | HTTP / JSON | OkHttp, typed descriptors, compatible manifests and account APIs. |
| 12 | IPTV | M3U, configured Xtream and Stalker adapter paths. |
| 13 | DLNA / UPnP | Explicit server description and bounded read-only video browsing. |
| 14 | Network file system | User-configured WebDAV and SMB; not FTP/SFTP. |
| 15 | Universal Media | Existing Media3 / MPV playback path. |
| 16 | Universal Compatibility | Branch provider contracts and validated source routing. |

**Meaning of “16”:** the source registry describes sixteen components, not sixteen independent full language VMs. Java/Kotlin are host components; several scripting and native components intentionally execute restricted Branch provider contracts. Component availability depends on the build flavor, ABI and actual runtime checks.

## Source compatibility

The engine supports several distinct integration routes. A format appearing here is evidence of a declared or implemented source path, not proof that every third-party repository, extension or media stream will work.

| Source family | Integration scope |
|:--|:--|
| Stremio | Compatible HTTP manifests and bounded Stremio descriptor routes. |
| Nuvio | Dedicated JavaScript repository import. |
| CloudStream | Dedicated external extension repository path; individual extensions require testing. |
| Vega, Miru, Seanime, Sora / Luna, Mangayomi | Compatible JS descriptors or format-specific bridge/Branch contracts; not arbitrary upstream executables. |
| Syncler Express / Kosmos | Compatible JSON or JS routes, subject to the respective contract. |
| MovieBox | Authorized export / configured API route, not automatic access to a service. |
| M3U, Xtream, Stalker | User-authorized playlist or account configuration. |
| DLNA / UPnP, WebDAV, SMB | Authorized personal media servers and files. |
| Subsonic / OpenSubsonic | User-configured music account. |
| Branch packages | Signed HTTP, JS, native, WASM, Lua, Python, Dart and portable extension contracts. |

The `BranchNativeFormat` enum declares 23 device-local routing formats. Existing add-on and plugin integration paths operate alongside this registry. An unsupported or incompatible extension cannot be made compatible simply by changing its file extension or URL.

<details>
<summary><strong>How to add a source</strong></summary>

1. Open the app's Add-ons or Plugins area.
2. Select the matching source/repository input. For personal libraries use the matching account or server configuration.
3. Use only an authorized source you trust; preview and review any required permissions.
4. Install or enable the source, then check that its catalog actually loads and the selected media plays on your device.

Use the in-app Help & Support references for format-specific documentation. A documentation link alone does not indicate compatibility. Branch does not grant access rights to third-party content.

</details>

## Built for varying device capabilities

The source includes a low-memory policy. It selects a constrained tier for devices reporting low RAM, at most 2,304 MiB total RAM, or an app heap class of at most 128 MiB.

| Engine control | Standard tier | Low-RAM tier |
|:--|--:|--:|
| Maximum running provider tasks | 4 | 2 |
| Maximum admitted tasks | 20 | 8 |
| Cached title row limit | 512 | 128 |
| Title cache byte budget | 8 MiB | 2 MiB |
| Episode cache byte budget | 6 MiB | 3 MiB |

Memory-pressure handling can reduce limits further and clear caches. These are source-policy values, **not measured benchmark results** or a guarantee of smooth operation on every 2 GB TV.

## Security and trust

- Package and manifest validation, signer trust and explicit provider capability review.
- Approved network-origin restrictions, bounded JSON and response sizes.
- Dedicated worker path for restricted JavaScript, admitted-task limits and failure handling.
- Profile-scoped provider storage and Android Keystore-backed local import signing.
- No general-purpose download-and-execute mechanism for arbitrary native libraries.

These controls reduce risk, but are not a third-party security certification. Only install sources you trust and have permission to use.

## Build and verification

| Property | Current configuration |
|:--|:--|
| Base source | [NuvioTV-Cinema pinned commit](https://github.com/gadgetcue/NuvioTV-Cinema/commit/c2e9d36075b2756ee08bafc6c1bf9cf9419ba129) |
| Android baseline | min SDK 24 (Android 7.0), target / compile SDK 36 |
| Toolchain | JDK 17, Android Build Tools 36.0.0, NDK 29.0.14206865, CMake 3.22.1 |
| Dedicated APKs | TV ARM32, TV ARM64, Mobile ARM64 |
| TV test package | `tv.branch.tv.debug` |
| Mobile test package | `tv.branch.mobile.debug` |
| Signing | Test/debug signing; not production credentials |

This private repository stores the reproducible source overlay in checksum-verified binary chunks under `payload/`. GitHub Actions reconstructs the pinned upstream source, checks and applies the overlay and mobile-touch patch, prepares native archives, builds the dedicated variants, verifies APK package IDs, ABIs and signatures, calculates checksums and publishes a test pre-release.

```mermaid
flowchart LR
    A["Pinned upstream"] --> C["Reconstruct source"]
    B["Verified overlay + patches"] --> C
    C --> D["Native prep + audit tests"]
    D --> E["TV 32 / TV 64 / Mobile 64"]
    E --> F["ABI · signature · checksum"]
    F --> G["Test pre-release"]
```

<details>
<summary><strong>Build manually from GitHub Actions</strong></summary>

1. Open [Branch TV + Mobile APKs (Fast Cached)](https://github.com/dhananjay3232/Branch-TV/actions/workflows/branch-universal-fast.yml).
2. Run the workflow on `main`.
3. After successful completion, open **Artifacts → Branch-Three-APK-Test**, or the generated test pre-release under [Releases](https://github.com/dhananjay3232/Branch-TV/releases).

The earlier [Universal APK workflow](https://github.com/dhananjay3232/Branch-TV/actions/workflows/branch-universal.yml) remains available as a separate workflow. This documentation update does not modify those workflows.

</details>

### Release versioning and in-place upgrades

For all subsequent APK releases, use an increasing Android `versionCode` (build number), keeping the same application ID and a stable, authorized signing certificate for the same app. Verify the highest previously released `versionCode` for that package before assigning the next number; do not rely on a GitHub run number alone. Advance the human-readable `versionName` when publishing a new version.

- Preserve the TV package identity across TV releases and the Mobile package identity across Mobile releases.
- TV 32-bit and TV 64-bit variants share the TV package; retain consistent versioning across the two artifacts and select the correct ABI for the device.
- Confirm the generated APK package ID, signer and version code before publishing; test installation as an update without uninstalling on a representative device.
- A higher version code alone does not override signing-key mismatches. Existing test-signed installs may require a migration if the original signing key is unavailable.

This is the release policy for future builds; CI enforcement, persistent signing configuration and upgrade testing must be verified or implemented during the next build task. This documentation change does not trigger or create an APK.

### Verification status

| Check | Status |
|:--|:--|
| Three dedicated APKs compiled | Passed in [run #11](https://github.com/dhananjay3232/Branch-TV/actions/runs/53040956978) |
| Package IDs, expected ABI and test signatures | Passed by the build job |
| SHA-256 verification and pre-release publish | Passed by the publish job |
| Real TV and mobile installation, navigation and playback | Device verification remains separate |
| All third-party provider / extension combinations | Not claimed |
| 16 KB native compatibility | Review the included verification report; not universally certified |
| Production signing | Not performed by this workflow |

## Credits & license

**Created by Dhananjay** · Project direction: Dhananjay Enterprises.

AI-assisted implementation, build automation and documentation: ChatGPT (OpenAI). See [CONTRIBUTORS.md](CONTRIBUTORS.md).

Branch builds on the open-source [NuvioTV-Cinema](https://github.com/gadgetcue/NuvioTV-Cinema) and [NuvioTV](https://github.com/NuvioMedia/NuvioTV) projects. Upstream copyright, credits and GPL-3.0 obligations are retained. Third-party libraries, providers and assets have their own applicable terms. The application does not host media or grant rights to copyrighted content. Use only legitimate, authorized sources.

---

<div align="center">

**Branch** — your media, your sources, one experience.

[Download a test build](https://github.com/dhananjay3232/Branch-TV/releases) · [Report an issue](https://github.com/dhananjay3232/Branch-TV/issues) · [Build history](https://github.com/dhananjay3232/Branch-TV/actions)

</div>
