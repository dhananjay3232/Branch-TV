# Branch Mobile combined update — build chat handoff (2027-01-01)

## Verified status
- Build #12 failed at `:app:packageFullDebug` with Java heap OOM while TV split APKs packaged concurrently ([failed run](https://github.com/dhananjay3232/Branch-TV/actions/runs/53087407568)).
- Build #13 fixed CI isolation: three independent hosted jobs, one ABI per runner, 5 GiB Gradle heap, one worker, versionCode 1091, all checksums passed, published at 10:48 IST ([run](https://github.com/dhananjay3232/Branch-TV/actions/runs/53091418960), [release](https://github.com/dhananjay3232/Branch-TV/releases/tag/branch-test-13-1)).
- FR-Badges Minimal Lite (260 entries, 220 enabled) and mobile browser authorization code were added; TV QR stayed. Enhanced Mobile UI was NOT completed.
- Real phone report: touch does not work in Branch Mobile #13. Do not treat successful APK compilation as UI QA. Signing continuity was false for all 3 APKs, so version increment alone does not deliver in-place upgrades. Do not instruct the user to remove existing app or clear data without backing up and explicit consent.

## Source audit performed
Reconstructed the exact Build #13 source: pinned upstream gadgetcue/NuvioTV-Cinema commit c2e9d36075b2756ee08bafc6c1bf9cf9419ba129, all 14 payload chunks verified by git blob hashes, tarball SHA256 cd71639285cc6b84ac309d799a32f02466feb2766bed7cc27856ad3d31bbf6b5 matched workflow, cumulative patch and overlays applied, mobile-touch-fix.patch applied, dedicated target/FR-Badges/browser login reconstruction scripts executed successfully.

Findings:
1. `patches/mobile-touch-fix.patch` added tap handling to selected carousel/card/banner and onboarding components only; not comprehensive.
2. Reconstructed UI still imports TV Material3 Button in 58 Kotlin files, TV Card in 62, TV Surface in 18, TV IconButton in 8. Only 12 UI Kotlin files explicitly import/use pointerInput, 15 import/use foundation clickable; counts are source inventory, not proof every remaining control is broken.
3. `ui/screens/account/AuthQrSignInScreen.kt` mobile branch uses the TV Material3 Button for the new browser action, refresh/sign-out and continue/back. Browser button is also disabled until valid HTTPS authorization URL arrives and loading finishes. Distinguish missing touch handling from unavailable/expired authorization session.
4. `MainActivity.kt` exposes LocalMobileUsage; existing mobile viewport changes layout dimensions but does not by itself give every TV control touch semantics. `CinemaSidebarPanel.kt` has mobile expand click support but many controls are TV focus/key driven.
5. Actual `app/src/androidTest` contains existing instrumented tests, but only DeviceUsageSelectionScreenTest was found using performTouchInput. Coverage needs mobile physical tap, swipe, scroll and accessibility.
6. Design reference NuvioMobile-Enhanced (https://github.com/luqmanfadlli/NuvioMobile-Enhanced, inspected commit cb565881e59ea8b144bb4e5a9be34c2659dc8167) is GPL-3.0 and uses Kotlin Multiplatform modules composeApp/androidApp. Its UI patterns can be ported; it is not a drop-in module for Branch TV. Keep GPL notices, preserve Branch branding and provider/engine/data interfaces.

## Combined implementation scope — user direction
- Fix mobile touch regression and deliver the planned Enhanced-inspired mobile UI together, not as separate premature releases.
- Branch Mobile ARM64 only: touch-first navigation (Home, Discover/Search, Library, Settings/Profile, existing Live TV route where supported); responsive portrait/landscape home and poster rows; touch-first details, stream selection, settings and source import; player touch controls/gestures; retain existing features and FR-Badges. Use the reference for visual structure, do not copy unrelated unsupported features.
- Create mobile-specific native Compose Material3/foundation interactions with semantics, proper hit targets, scrolling, keyboard/IME, insets, back navigation and disabled state. Use shared mobile-only wrappers/route selection where safe. Preserve existing TV D-pad and original Cinema UI; avoid injecting fake global D-pad events as a substitute for proper touch. Prevent double action when combining key and touch.
- Keep account backend and existing authorization endpoints; preserve browser intent, URL validation, manual code fallback, polling, back/return/resume, expiring codes, retry and cancellation. Do not switch to QR graphic on dedicated Mobile. TV QR stays.
- Keep three separate APK jobs and existing engine/provider architecture. No unnecessary duplicate code/features, no new releases without QA gates. Build local/test artifact(s) to run tests, then publication only after checks and device acceptance. Signing: use secure, authorized persistent key for subsequent releases, compare previous fingerprint, provide migration plan if original key unavailable. Never commit private key.
- Maintain a detailed checklist of changed screens and feature status (implemented/code checked, compiled, emulator tested, actual phone/TV tested, blocked). Do not claim real testing from static inspection. Use authorized fixtures/media for stream or provider tests.

## Release acceptance gates
1. Reconstruct from pinned source and verify every patch applies; compile all three builds independently; retain checksum/package ID/ABI/version/signature verification.
2. Unit and component tests: mobile vs TV mode routing; tap once (no double invoke), disabled controls, swipe vs click, back; login URL/expiry/refresh/error/session; automatic menu/item selection; badge load/cache/fallback; preserve source/engine routing.
3. Instrumented mobile tests exercise real `performTouchInput` on login/skip/refresh, bottom navigation/home hero/posters, search keyboard, scrolling, details/streams, settings/toggles/dialogs, source forms, player overlay/seek/play/pause/volume/subtitle. Test portrait, landscape, narrow viewport, keyboard, offline recovery, process restart, no account and authenticated test account as available.
4. TV regression: remote D-pad focus/selection/back, QR login, Cinema layout, streams/player, both ARMv7 and ARM64.
5. Performance and install: 2 GB TV memory/startup, mobile smoothness, APK size, app package, signer continuity, version monotonicity, 16 KB alignment and native library compatibility. No claim without measurements.
6. Real-device test on user phone (vivo X200 FE) and TV. Current Dot cloud computer has no connected physical device, adb, Android SDK or /dev/kvm. Cloud source audit done; emulator/device screen interaction has not been verified. Arrange test workflow or user phone testing before publishing a new release; mark remaining blockers explicitly.
7. If any test fails, fix and repeat. Existing #11/#13 releases remain unchanged until the candidate is approved.

## Current work boundary
Only source audit / handoff so far. No Mobile Enhanced implementation, new APK build or new Release has been started during this audit. Continue implementation in the existing Branch build chat. Repo changes should preserve user's prior release and avoid concurrent edits from other chats.
