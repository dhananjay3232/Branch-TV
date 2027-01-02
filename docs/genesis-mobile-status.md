# Branch Mobile — Genesis Development Status

Last updated: 2 January 2027 · Target: Android Mobile ARM64 (`tv.branch.mobile`)

## Implemented in `mobile-ui-port/direct-base.py`
1. **Isolated Native SDK Runtime (`:branch_native_sdk_worker`)**
   - `BranchIsolatedNativeSdkService.kt` (`android:isolatedProcess="true"`, `android:exported="false"`, isolated UID check `90000..99999`, 18.5s watchdog, `InMemoryDexClassLoader`, `ShimOnlyClassLoader`, `.so` native-library rejection).
   - `BranchIsolatedNativeSdkWire.java` (bounded binary IPC frames: `Start`, `Fetch`, `Reply`, `Result`).
   - `BranchAndroidIsolatedNativeSdk.kt` (`BranchAndroidNativeSdkTransport`, `BranchSignedNativeSdkSession` with `POST` body forwarding and `BranchOriginPolicy` enforcement).
2. **CloudStream & Flixclusive SDK Compatibility**
   - CloudStream3 shims (`com.lagradost.cloudstream3.*`, `Plugin`, `MainAPI`, `MainPageData`/`MainPageRequest`, `AnimeSearchResponse`/`AnimeLoadResponse`, `ExtractorApi`/`loadExtractor`, `app.get`/`post`, `AppUtils.parseJson`).
   - Flixclusive shims (`com.flixclusive.*`, `Provider`, `ProviderApi`, `ProviderCatalog`, `FilterList`, `FilmDetails`, `Stream`, `Subtitle`).
   - `BranchCloudStreamSdkAdapter` & `BranchFlixclusiveSdkAdapter` in `BranchNativeSdkAdapters.kt`.
3. **Installation, Registration, Catalog & Playback**
   - `BranchNativePackageInventory.java`, `BranchNativeInspection.kt`, `BranchExtensionStore.kt` (bounded `.cs3`/`.flx` inspection, HTTPS origin review, isolated install, rollback/uninstall cleanup, and batch `"Register All"` for repository previews).
   - Automatic CloudStream sub-provider registration (`branchsub:<idx>:` routing across multiple `MainAPI`s).
   - Universal catalog & metadata passthrough (`background`, `releaseInfo`, `genres`), video/audio/subtitle resource metadata (`hls`/`dash`, `audioLang`, `behaviorHints`, origin-checked subtitles), unified `BranchGenesisSources` summary/reset UI, cross-host playback recovery prioritization, and 2-entry DEX `ClassLoader` cache with `onTrimMemory`/`onLowMemory` eviction.

## Active GitHub Actions Workflows (2 total)
- `.github/workflows/branch-mobile-original-ui.yml` (`Branch Mobile - Original UI Port`, defaults to `direct-verify`)
- `.github/workflows/branch-unified.yml` (`Branch Mobile & TV Build`: `mobile-direct-verify` / `tv-universal`)

## Verification Summary
- `python -m py_compile mobile-ui-port/direct-base.py`: Passed
- `BranchNativePackageInventoryTest` (8/8), `BranchIsolatedNativeSdkWireTest` (6/6), `BranchNativeSdkIntegrationTest` (4/4): Passed
- Local `direct-base.py` end-to-end integration against `NuvioMobile-Enhanced` (`cb56588`) and `NuvioTV-Cinema` (`c2e9d36`): Passed (`75` verified source/assets)
- CI Mobile APK compilation & physical Android device testing: Pending
