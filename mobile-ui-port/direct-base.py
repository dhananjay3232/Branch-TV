#!/usr/bin/env python3
"""Stage Branch's real Android engine in the pinned original mobile app.
No TV activity or skin is copied. This is source integration, not a completed release.
Mobile-only compilation requested: verify the nine logos and offline video splash.
"""
from pathlib import Path
import argparse, hashlib, json, shutil, zipfile

REF = 'cb565881e59ea8b144bb4e5a9be34c2659dc8167'

def change(p, old, new):
    s=p.read_text(encoding='utf-8')
    assert s.count(old)==1, (str(p),old[:100],s.count(old))
    p.write_text(s.replace(old,new,1),encoding='utf-8')

def integrate_remaining(m):
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'
    ios=m/'composeApp/src/iosMain/kotlin/com/nuvio/app'
    # Hook the original app's existing badge importer, keeping user-edited rules intact.
    badge=common/'features/streams/StreamBadgeSettingsRepository.kt'
    change(badge,'val storedRules = parseStreamBadgeRules(StreamBadgeSettingsStorage.loadStreamBadgeRules())','val storedPayload = StreamBadgeSettingsStorage.loadStreamBadgeRules()\n        val storedRules = parseStreamBadgeRules(storedPayload)')
    change(badge,'streamBadgeRules = storedRules ?: legacyRules ?: StreamBadgeRules()','''streamBadgeRules = storedRules ?: legacyRules ?: StreamBadgeRules()
        // A deleted preset is persisted as an empty string; never re-add it on the next launch.
        if (storedPayload == null && legacyRules == null) {
            val payload = branchDefaultBadgePreset()
            if (payload != null) {
                val bundled = runCatching { StreamBadgeRulesParser.parse(
                    sourceUrl = "https://raw.githubusercontent.com/farizmohd70/FR-Badges/58f574e9a34d402d423fc6d344c3b2bd777b42ae/badges-minimal.json",
                    payload = payload,
                ) }.getOrNull()
                if (bundled != null) {
                    streamBadgeRules = StreamBadgeRules().upsert(bundled, activate = true)
                    saveStreamBadgeRules()
                }
            }
        }''')
    # KMP platform boundaries: Android gets Branch's engine; iOS retains its own original flow.
    def put(root, rel, body):
        p=root/rel; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(body,encoding='utf-8')
    put(common,'features/streams/BranchDefaultBadgePreset.kt','''package com.nuvio.app.features.streams
internal expect fun branchDefaultBadgePreset(): String?
''')
    put(android,'features/streams/BranchDefaultBadgePreset.kt','''package com.nuvio.app.features.streams
import com.nuvio.app.core.network.BranchMobileRuntime
internal actual fun branchDefaultBadgePreset(): String? = BranchMobileRuntime.badgePreset()
''')
    put(ios,'features/streams/BranchDefaultBadgePreset.kt','''package com.nuvio.app.features.streams
internal actual fun branchDefaultBadgePreset(): String? = null
''')
    put(common,'features/addons/BranchSourceBridge.kt','''package com.nuvio.app.features.addons
internal expect fun branchSourceFormats(): List<Pair<String, String>>
internal expect suspend fun installBranchSource(format: String, input: String): AddAddonResult
internal expect fun removeBranchSource(manifestUrl: String)
internal expect fun removeBranchProfile(profileIndex: Int)
''')
    put(android,'features/addons/BranchSourceBridge.kt','''package com.nuvio.app.features.addons
import com.nuvio.app.core.network.BranchMobileRuntime
import com.nuvio.tv.core.universal.BranchNativeFormat
internal actual fun branchSourceFormats(): List<Pair<String, String>> = BranchNativeFormat.entries.mapNotNull { f -> f.importFormat?.let { f.key to it.label } }
internal actual suspend fun installBranchSource(format: String, input: String): AddAddonResult = BranchMobileRuntime.install(format,input)
internal actual fun removeBranchSource(manifestUrl: String) = BranchMobileRuntime.remove(manifestUrl)
internal actual fun removeBranchProfile(profileIndex: Int) = BranchMobileRuntime.removeProfile(profileIndex)
''')
    put(ios,'features/addons/BranchSourceBridge.kt','''package com.nuvio.app.features.addons
internal actual fun branchSourceFormats(): List<Pair<String, String>> = emptyList()
internal actual suspend fun installBranchSource(format: String, input: String): AddAddonResult = AddAddonResult.Error("Android source runtime required")
internal actual fun removeBranchSource(manifestUrl: String) = Unit
internal actual fun removeBranchProfile(profileIndex: Int) = Unit
''')
    screen=common/'features/addons/AddonsScreen.kt'
    change(screen,'var addonUrl by rememberSaveable { mutableStateOf("") }','''var addonUrl by rememberSaveable { mutableStateOf("") }
    var branchFormat by rememberSaveable { mutableStateOf("") }''')
    change(screen,'            addonUrl = addonUrl,\n            formMessage = formMessage,','''            addonUrl = addonUrl,
            branchFormat = branchFormat,
            onBranchFormatChange = { branchFormat = it },
            formMessage = formMessage,''')
    change(screen,'val result = AddonRepository.addAddon(requestedUrl)','''val result = if (branchFormat.isEmpty()) AddonRepository.addAddon(requestedUrl)
                    else installBranchSource(branchFormat, requestedUrl)''')
    change(screen,'private fun AddAddonCard(\n    addonUrl: String,','''private fun AddAddonCard(
    addonUrl: String,
    branchFormat: String,
    onBranchFormatChange: (String) -> Unit,''')
    change(screen,'    NuvioSurfaceCard {\n        NuvioInputField(\n            value = addonUrl,','''    NuvioSurfaceCard {
        val formats = branchSourceFormats()
        if (formats.isNotEmpty()) {
            var expanded by remember { mutableStateOf(false) }
            Box {
                androidx.compose.material3.TextButton(onClick = { expanded = true }) {
                    Text(formats.firstOrNull { it.first == branchFormat }?.second ?: "Add-on URL")
                }
                androidx.compose.material3.DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                    androidx.compose.material3.DropdownMenuItem(text = { Text("Add-on URL") }, onClick = { onBranchFormatChange(""); expanded = false })
                    formats.forEach { (key, label) ->
                        androidx.compose.material3.DropdownMenuItem(text = { Text(label) }, onClick = { onBranchFormatChange(key); expanded = false })
                    }
                }
            }
        }
        NuvioInputField(
            value = addonUrl,''')
    repo=common/'features/addons/AddonRepository.kt'
    change(repo,'        edited(AddonEdit.Remove(manifestUrl))','        edited(AddonEdit.Remove(manifestUrl))\n        removeBranchSource(manifestUrl)')
    # Clean only the account-scoped Branch profile actually being deleted by the upstream app.
    profile=common/'features/profiles/ProfileRepository.kt'
    s=profile.read_text(); anchor='ServerRepository.removeProfile(profileIndex)'; assert s.count(anchor)==2, s.count(anchor)
    s=s.replace(anchor,anchor+'\n            com.nuvio.app.features.addons.removeBranchProfile(profileIndex)'); profile.write_text(s)
    # Android host: use account+profile isolation, not bare profile indexes which can repeat on account switch.
    runtime=android/'core/network/BranchMobileRuntime.kt'
    runtime.write_text('''package com.nuvio.app.core.network
import android.content.Context
import android.content.SharedPreferences
import com.nuvio.tv.core.universal.BranchMobileHost
import com.nuvio.tv.core.universal.BranchNativeFormat
import com.nuvio.app.features.profiles.ProfileRepository
import com.nuvio.app.features.addons.AddonRepository
import com.nuvio.app.features.addons.AddAddonResult
import com.nuvio.app.core.auth.AuthRepository
import com.nuvio.app.core.auth.AuthState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.withContext
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import okhttp3.Interceptor
import okhttp3.Response
import okhttp3.Protocol
import okhttp3.ResponseBody.Companion.toResponseBody
import java.security.MessageDigest
import java.util.concurrent.ConcurrentHashMap

internal object BranchMobileRuntime {
    @Volatile private var host: BranchMobileHost? = null
    @Volatile private var app: Context? = null
    private val installMutex = Mutex()
    private val pending = ConcurrentHashMap<String,Int>()
    fun initialize(context: Context) { synchronized(this) {
        if (host == null) { app = context.applicationContext; host = BranchMobileHost(context) }
    } }
    private fun prefs(): SharedPreferences? = app?.getSharedPreferences("branch_mobile_profile_map_v1",Context.MODE_PRIVATE)
    private fun account(): String? = (AuthRepository.state.value as? AuthState.Authenticated)?.userId?.takeIf { it.isNotBlank() }
    private fun profileKey(account: String, index: Int) = "profile." + MessageDigest.getInstance("SHA-256").digest("$account:$index".toByteArray()).joinToString("") { "%02x".format(it) }
    private fun scopedProfile(index: Int, create: Boolean): Int? = synchronized(this) {
        val account = account() ?: return@synchronized null
        val prefs = prefs() ?: return@synchronized null
        val key = profileKey(account,index)
        val existing = prefs.getInt(key,0)
        if (existing > 0) return@synchronized existing
        if (!create) return@synchronized null
        val next = prefs.getInt("next",100000)
        if (next < 100000 || next == Int.MAX_VALUE) return@synchronized null
        if (prefs.edit().putInt(key,next).putInt("next",next+1).commit()) next else null
    }
    private fun profile(create: Boolean = false): Int? = ProfileRepository.state.value.activeProfile?.let { scopedProfile(if (it.usesPrimaryAddons) 1 else it.profileIndex,create) }
    private fun registered(base: String) = AddonRepository.uiState.value.addons.any { it.enabled && it.manifestUrl.trimEnd('/') == "$base/manifest.json" }
    private fun allowed(profileId: Int, base: String): Boolean = profile() == profileId && (pending[base] == profileId || registered(base))
    fun badgePreset(): String? = app?.let { context -> runCatching { context.assets.open("branch/branch_fr_badges.json").bufferedReader().use { it.readText() }.replace("/farizmohd70/FR-Badges/main/","/farizmohd70/FR-Badges/58f574e9a34d402d423fc6d344c3b2bd777b42ae/") }.getOrNull() }
    suspend fun install(format: String, input: String): AddAddonResult = installMutex.withLock {
        val engine = host ?: return@withLock AddAddonResult.Error("Branch Giant Engine not ready")
        val native = BranchNativeFormat.find(format)?.takeIf { it.importFormat != null } ?: return@withLock AddAddonResult.Error("Unsupported source format")
        val active = ProfileRepository.state.value.activeProfile ?: return@withLock AddAddonResult.Error("Choose a profile first")
        if (active.profileIndex != 1 && active.usesPrimaryAddons) return@withLock AddAddonResult.Error("Install from the primary profile")
        val id = profile(true) ?: return@withLock AddAddonResult.Error("Sign in and select a profile first")
        var base: String? = null
        var keep = false
        try {
            // Keep the generated source identity available even if the requesting coroutine is cancelled.
            base = withContext(Dispatchers.IO + NonCancellable) { engine.install(id,native,input.trim()) }
            val source = base ?: return@withLock AddAddonResult.Error("Source installation failed")
            if (profile()!=id) return@withLock AddAddonResult.Error("Profile changed during installation")
            if (AddonRepository.uiState.value.addons.any { it.manifestUrl.trimEnd('/') == "$source/manifest.json" }) {
                keep = true
                return@withLock AddAddonResult.Error("Already installed")
            }
            pending[source] = id
            val result = AddonRepository.addAddon("$source/manifest.json")
            keep = result is AddAddonResult.Success
            result
        } catch (error: CancellationException) { throw error }
        catch (_: Exception) { AddAddonResult.Error("Branch source validation or installation failed") }
        finally {
            base?.let { source ->
                pending.remove(source,id)
                if (!keep && profile()==id && !registered(source)) withContext(Dispatchers.IO + NonCancellable) { runCatching { engine.remove(id,source) } }
            }
        }
    }
    fun remove(manifestUrl: String) {
        if (!manifestUrl.startsWith("https://branch-local.invalid/")) return
        val id=profile() ?: return
        runCatching { host?.remove(id,manifestUrl.removeSuffix("/manifest.json")) }
    }
    fun removeProfile(index: Int) {
        val id=scopedProfile(index,false) ?: return
        val engine=host ?: return
        runCatching { engine.removeProfile(id) }.onSuccess {
            account()?.let { owner -> prefs()?.edit()?.remove(profileKey(owner,index))?.commit() }
        }
    }
    val interceptor = Interceptor { chain ->
        if (chain.request().url.host != "branch-local.invalid") chain.proceed(chain.request()) else {
            val engine = host
            if (engine == null) Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1).code(503).message("Branch engine not ready").body("{}".toResponseBody()).build()
            else engine.interceptor({ profile() },::allowed).intercept(chain)
        }
    }
}
''')


def integrate_signed(m):
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'; android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'; ios=m/'composeApp/src/iosMain/kotlin/com/nuvio/app'
    host=m/'branchEngine/src/main/java/com/nuvio/tv/core/universal/BranchMobileHost.kt'
    change(host,'    fun runtimeCapabilities() = engine.runtimeCapabilities()','''    data class SignedPreview(val token: String, val details: String)
    private var signedReview: Pair<String,BranchPluginReview>? = null
    @Synchronized fun clearReview() { signedReview = null }
    @Synchronized fun prepareSigned(profile: Int, url: String, key: String, fingerprint: String, active: () -> Boolean): SignedPreview {
        signedReview = null
        val review = engine.prepareSignedPackage(profile,engine.downloadSignedPackage(url),key,fingerprint,url,active)
        val token = java.util.UUID.randomUUID().toString()
        signedReview = token to review
        val manifest = review.manifest
        return SignedPreview(token, listOf(
            "Provider: ${manifest.providerId}  ${manifest.version}",
            "Runtime: ${manifest.runtime.label}",
            "Format: ${manifest.format.key}",
            "Signer fingerprint: ${review.fingerprint}",
            "New signer: ${review.newSigner}",
            "Operations: ${manifest.operations.joinToString()}",
            "Allowed origins: ${manifest.origins.joinToString()}"
        ).joinToString("\\n"))
    }
    suspend fun approveSigned(profile: Int, token: String, active: () -> Boolean, register: suspend (String) -> Boolean): Boolean {
        val review = synchronized(this) {
            val current = signedReview
            if (current == null || current.first != token || current.second.profile != profile) null
            else { signedReview = null; current.second }
        } ?: return false
        return engine.approveSignedPackage(review,false,active,register).state == BranchPluginInstallState.REGISTERED
    }
    fun runtimeCapabilities() = engine.runtimeCapabilities()''')
    bridge=common/'features/addons/BranchSourceBridge.kt'
    with bridge.open('a') as f:f.write('''
internal data class BranchSignedReview(val token: String, val details: String)
internal expect suspend fun previewBranchSigned(url: String, key: String, fingerprint: String): BranchSignedReview
internal expect suspend fun approveBranchSigned(token: String): AddAddonResult
internal expect fun cancelBranchSigned()
''')
    bridge=android/'features/addons/BranchSourceBridge.kt'
    with bridge.open('a') as f:f.write('''
internal actual suspend fun previewBranchSigned(url: String, key: String, fingerprint: String): BranchSignedReview = BranchMobileRuntime.previewSigned(url,key,fingerprint)
internal actual suspend fun approveBranchSigned(token: String): AddAddonResult = BranchMobileRuntime.approveSigned(token)
internal actual fun cancelBranchSigned() = BranchMobileRuntime.cancelSigned()
''')
    bridge=ios/'features/addons/BranchSourceBridge.kt'
    with bridge.open('a') as f:f.write('''
internal actual suspend fun previewBranchSigned(url: String, key: String, fingerprint: String): BranchSignedReview = error("Android source runtime required")
internal actual suspend fun approveBranchSigned(token: String): AddAddonResult = AddAddonResult.Error("Android source runtime required")
internal actual fun cancelBranchSigned() = Unit
''')
    bridge=android/'features/addons/BranchSourceBridge.kt'
    change(bridge,'BranchNativeFormat.entries.mapNotNull { f -> f.importFormat?.let { f.key to it.label } }','BranchNativeFormat.entries.mapNotNull { f -> f.importFormat?.let { f.key to it.label } } + ("branch-signed" to "Signed Branch plugin (.branchpkg)")')
    runtime=android/'core/network/BranchMobileRuntime.kt'
    change(runtime,'import com.nuvio.app.features.addons.AddAddonResult','import com.nuvio.app.features.addons.AddAddonResult\nimport com.nuvio.app.features.addons.BranchSignedReview')
    change(runtime,'    fun remove(manifestUrl: String) {','''    suspend fun previewSigned(url: String, key: String, fingerprint: String): BranchSignedReview = installMutex.withLock {
        val engine = host ?: error("Branch Giant Engine not ready")
        val active = ProfileRepository.state.value.activeProfile ?: error("Choose a profile first")
        require(active.profileIndex == 1 || !active.usesPrimaryAddons) { "Install from the primary profile" }
        val id = profile(true) ?: error("Choose a profile first")
        val review = withContext(Dispatchers.IO) { engine.prepareSigned(id,url.trim(),key.trim(),fingerprint.trim()) { profile()==id } }
        BranchSignedReview(review.token,review.details)
    }
    suspend fun approveSigned(token: String): AddAddonResult = installMutex.withLock {
        val engine = host ?: return@withLock AddAddonResult.Error("Branch Giant Engine not ready")
        val id = profile() ?: return@withLock AddAddonResult.Error("Profile changed")
        var registration: AddAddonResult? = null
        try {
            val success = withContext(Dispatchers.IO) { engine.approveSigned(id,token,{ profile()==id }) { base ->
                pending[base]=id
                try {
                    val existing=AddonRepository.uiState.value.addons.firstOrNull { it.manifestUrl.trimEnd('/') == "$base/manifest.json" }
                    if (existing != null) {
                        AddonRepository.setAddonEnabled(existing.manifestUrl,true)
                        AddonRepository.refreshAddon(existing.manifestUrl,true)
                        existing.manifest?.let { registration=AddAddonResult.Success(it) }
                        profile()==id
                    } else {
                        registration = AddonRepository.addAddon("$base/manifest.json")
                        registration is AddAddonResult.Success
                    }
                } finally { pending.remove(base,id) }
            } }
            if (success) registration ?: AddAddonResult.Error("Plugin stored and catalog refresh requested")
            else AddAddonResult.Error("Plugin not registered; verify the reviewed package")
        } catch (e: CancellationException) { throw e }
        catch (_: Exception) { AddAddonResult.Error("Signed plugin installation failed") }
    }
    fun cancelSigned() { host?.clearReview() }
    fun remove(manifestUrl: String) {''')
    screen=common/'features/addons/AddonsScreen.kt'
    change(screen,'    var branchFormat by rememberSaveable { mutableStateOf("") }','''    var branchFormat by rememberSaveable { mutableStateOf("") }
    var signerKey by remember { mutableStateOf("") }
    var signerFingerprint by remember { mutableStateOf("") }
    var signedReview by remember { mutableStateOf<BranchSignedReview?>(null) }''')
    change(screen,'            onBranchFormatChange = { branchFormat = it },','''            onBranchFormatChange = { branchFormat = it; cancelBranchSigned(); signedReview = null },
            signerKey = signerKey,
            onSignerKeyChange = { signerKey = it },
            signerFingerprint = signerFingerprint,
            onSignerFingerprintChange = { signerFingerprint = it },''')
    change(screen,'                    val result = if (branchFormat.isEmpty()) AddonRepository.addAddon(requestedUrl)','''                    if (branchFormat == "branch-signed") {
                        try {
                            signedReview = previewBranchSigned(requestedUrl,signerKey,signerFingerprint)
                            installModalState = null
                        } catch (e: kotlinx.coroutines.CancellationException) { throw e }
                        catch (_: Exception) { installModalState = AddonInstallModalState.Error("Signature, package or independent signer verification failed") }
                        return@launch
                    }
                    val result = if (branchFormat.isEmpty()) AddonRepository.addAddon(requestedUrl)''')
    change(screen,'    val trackingConsentManifest = pendingTrackingConsent','''    signedReview?.let { review ->
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { signedReview = null; cancelBranchSigned() },
            title = { Text("Review signed Branch plugin") },
            text = { Text(review.details) },
            confirmButton = { androidx.compose.material3.TextButton(onClick = {
                signedReview = null; installModalState = AddonInstallModalState.Checking
                coroutineScope.launch {
                    installModalState = when (val result = approveBranchSigned(review.token)) {
                        is AddAddonResult.Success -> { addonUrl = ""; signerKey = ""; signerFingerprint = ""; AddonInstallModalState.Success(result.manifest.name) }
                        is AddAddonResult.Error -> AddonInstallModalState.Error(result.message)
                        else -> AddonInstallModalState.Error("Plugin registration requires further approval")
                    }
                }
            }) { Text("Approve and install") } },
            dismissButton = { androidx.compose.material3.TextButton(onClick = { signedReview = null; cancelBranchSigned() }) { Text("Cancel") } },
        )
    }
    val trackingConsentManifest = pendingTrackingConsent''')
    change(screen,'    onBranchFormatChange: (String) -> Unit,','''    onBranchFormatChange: (String) -> Unit,
    signerKey: String,
    onSignerKeyChange: (String) -> Unit,
    signerFingerprint: String,
    onSignerFingerprintChange: (String) -> Unit,''')
    change(screen,'        Spacer(modifier = Modifier.height(18.dp))\n        NuvioPrimaryButton(','''        if (branchFormat == "branch-signed") {
            NuvioInputField(value = signerKey, onValueChange = onSignerKeyChange, placeholder = "Independent signer public key (PEM/base64)")
            NuvioInputField(value = signerFingerprint, onValueChange = onSignerFingerprintChange, placeholder = "Expected SHA-256 fingerprint (64 hex characters)")
        }
        Spacer(modifier = Modifier.height(18.dp))
        NuvioPrimaryButton(''')
    # Keep upstream attribution pages, show Branch owner/engine in the original mobile About page.
    settings=common/'features/settings/SettingsScreen.kt'
    change(settings,'SettingsPage.About -> aboutSettingsContent(\n                    isTablet = false,','''SettingsPage.About -> {
                    item { Text("Branch Mobile • Made by Dhananjay • Branch Giant Engine") }
                    aboutSettingsContent(
                    isTablet = false,''')
    change(settings,'                    showSupportersContributorsPage = AppFeaturePolicy.supportersContributorsPageEnabled,\n                )\n                SettingsPage.Advanced','''                    showSupportersContributorsPage = AppFeaturePolicy.supportersContributorsPageEnabled,
                )
                }
                SettingsPage.Advanced''')


def integrate_signed_file(m):
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'; android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'; ios=m/'composeApp/src/iosMain/kotlin/com/nuvio/app'
    host=m/'branchEngine/src/main/java/com/nuvio/tv/core/universal/BranchMobileHost.kt'
    change(host,'    fun install(profile: Int, format: BranchNativeFormat, input: String) = engine.install(profile, format, input)','''    fun install(profile: Int, format: BranchNativeFormat, input: String): String {
        require(format.importFormat?.let { engine.nativeFormat(it,input) } == format) { "Invalid Branch source type" }
        return engine.install(profile, format, input)
    }''')
    change(host,'@Synchronized fun prepareSigned(profile: Int, url: String, key: String, fingerprint: String, active: () -> Boolean): SignedPreview {','''@Synchronized fun prepareSigned(profile: Int, url: String, bytes: ByteArray?, key: String, fingerprint: String, active: () -> Boolean): SignedPreview {''')
    change(host,'val review = engine.prepareSignedPackage(profile,engine.downloadSignedPackage(url),key,fingerprint,url,active)','val review = engine.prepareSignedPackage(profile,bytes ?: engine.downloadSignedPackage(url),key,fingerprint,url.takeIf { bytes == null },active)')
    for root in (common,android,ios):
        p=root/'features/addons/BranchSourceBridge.kt'; s=p.read_text(); s=s.replace('previewBranchSigned(url: String, key: String, fingerprint: String)','previewBranchSigned(url: String, bytes: ByteArray?, key: String, fingerprint: String)').replace('BranchMobileRuntime.previewSigned(url,key,fingerprint)','BranchMobileRuntime.previewSigned(url,bytes,key,fingerprint)');p.write_text(s)
    p=common/'features/addons/BranchSourceBridge.kt';p.write_text(p.read_text()+'''\n@androidx.compose.runtime.Composable
internal expect fun rememberBranchPackagePicker(onResult: (ByteArray?) -> Unit): () -> Unit
''')
    p=android/'features/addons/BranchSourceBridge.kt';p.write_text(p.read_text()+'''
@androidx.compose.runtime.Composable
internal actual fun rememberBranchPackagePicker(onResult: (ByteArray?) -> Unit): () -> Unit {
    val context = androidx.compose.ui.platform.LocalContext.current
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    val callback = androidx.compose.runtime.rememberUpdatedState(onResult)
    val launcher = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch {
            val bytes = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                runCatching {
                    context.contentResolver.openInputStream(uri)?.use { input ->
                        val out = java.io.ByteArrayOutputStream(); val buffer = ByteArray(8192)
                        while (true) { val size = input.read(buffer); if (size < 0) break; require(size > 0 && out.size()+size <= 768*1024+70000+1024); out.write(buffer,0,size) }
                        out.toByteArray().takeIf { it.isNotEmpty() }
                    }
                }.getOrNull()
            }
            callback.value(bytes)
        }
    }
    return { launcher.launch(arrayOf("application/octet-stream","application/zip","*/*")) }
}
''');s=p.read_text().replace('import com.nuvio.app.core.network.BranchMobileRuntime','import com.nuvio.app.core.network.BranchMobileRuntime\nimport kotlinx.coroutines.launch');p.write_text(s)
    p=ios/'features/addons/BranchSourceBridge.kt';p.write_text(p.read_text()+'''\n@androidx.compose.runtime.Composable
internal actual fun rememberBranchPackagePicker(onResult: (ByteArray?) -> Unit): () -> Unit = { onResult(null) }
''')
    runtime=android/'core/network/BranchMobileRuntime.kt'
    change(runtime,'suspend fun previewSigned(url: String, key: String, fingerprint: String)','suspend fun previewSigned(url: String, bytes: ByteArray?, key: String, fingerprint: String)')
    change(runtime,'engine.prepareSigned(id,url.trim(),key.trim(),fingerprint.trim())','engine.prepareSigned(id,url.trim(),bytes,key.trim(),fingerprint.trim())')
    screen=common/'features/addons/AddonsScreen.kt'
    change(screen,'    var signedReview by remember { mutableStateOf<BranchSignedReview?>(null) }','''    var signedReview by remember { mutableStateOf<BranchSignedReview?>(null) }
    var signedBytes by remember { mutableStateOf<ByteArray?>(null) }
    val pickBranchPackage = rememberBranchPackagePicker { bytes -> signedBytes = bytes }''')
    change(screen,'onBranchFormatChange = { branchFormat = it; cancelBranchSigned(); signedReview = null },','onBranchFormatChange = { branchFormat = it; cancelBranchSigned(); signedReview = null; signedBytes = null },\n            signedFileSelected = signedBytes != null,\n            onPickSignedFile = pickBranchPackage,')
    change(screen,'if (requestedUrl.isBlank()) {','if (requestedUrl.isBlank() && !(branchFormat == "branch-signed" && signedBytes != null)) {')
    change(screen,'signedReview = previewBranchSigned(requestedUrl,signerKey,signerFingerprint)','signedReview = previewBranchSigned(requestedUrl,signedBytes,signerKey,signerFingerprint)')
    change(screen,'addonUrl = ""; signerKey = ""; signerFingerprint = ""; AddonInstallModalState.Success','addonUrl = ""; signerKey = ""; signerFingerprint = ""; signedBytes = null; AddonInstallModalState.Success')
    change(screen,'    signerKey: String,\n    onSignerKeyChange: (String) -> Unit,','    signedFileSelected: Boolean,\n    onPickSignedFile: () -> Unit,\n    signerKey: String,\n    onSignerKeyChange: (String) -> Unit,')
    change(screen,'        if (branchFormat == "branch-signed") {\n            NuvioInputField','''        if (branchFormat == "branch-signed") {
            androidx.compose.material3.TextButton(onClick = onPickSignedFile) { Text(if (signedFileSelected) "Branch package selected" else "Choose .branchpkg file") }
            NuvioInputField''')
    change(screen,'            enabled = addonUrl.isNotBlank(),','            enabled = addonUrl.isNotBlank() || (branchFormat == "branch-signed" && signedFileSelected),')


def integrate_branding(m,b):
    root=m/'composeApp/src/commonMain'; resources=root/'composeResources'
    drawable=resources/'drawable'; drawable.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(b/'app/src/main/res/mipmap-xxxhdpi/ic_launcher_cinema.png',drawable/'branch_mobile_symbol.png')
    changed=0
    for f in resources.glob('values*/strings.xml'):
        s=f.read_text(encoding='utf-8')
        import re
        s,n=re.subn(r'(<string name="app_brand_name">)[^<]*(</string>)',r'\g<1>Branch Mobile\g<2>',s)
        if n: f.write_text(s,encoding='utf-8'); changed+=n
    assert changed>0,'Missing original branding resource'
    brand=root/'kotlin/com/nuvio/app/features/settings/AppBrandWordmark.kt'
    change(brand,'import androidx.compose.foundation.Image','''import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Text
import androidx.compose.ui.Alignment
import androidx.compose.ui.unit.dp
import nuvio.composeapp.generated.resources.Res
import nuvio.composeapp.generated.resources.branch_mobile_symbol''')
    change(brand,'''        Image(
            painter = painter,
            contentDescription = contentDescription,
            contentScale = ContentScale.Fit,
        )''','''        Row(verticalAlignment = Alignment.CenterVertically) {
            Image(
                painter = painter,
                modifier = Modifier.fillMaxHeight().aspectRatio(1f),
                contentDescription = contentDescription,
                contentScale = ContentScale.Fit,
            )
            Spacer(Modifier.width(8.dp))
            Text("Branch", style = MaterialTheme.typography.headlineSmall, maxLines = 1)
        }''')
    change(brand,'return icon?.wordmarkResource ?: MaterialTheme.appTheme.wordmarkResource(state.selected)','return Res.drawable.branch_mobile_symbol')


def integrate_mobile_cleanup(m, b):
    """Keep the original app, account service and launcher component identities."""
    import re
    root=m/'composeApp/src/commonMain'
    common=root/'kotlin/com/nuvio/app'
    android=m/'composeApp/src/androidMain'
    logo=b/'app/src/main/res/mipmap-xxxhdpi/ic_launcher_cinema.png'
    # Android 12+ starting window and pre-12 compatibility splash use this resource.
    dst=android/'res/drawable-nodpi/branch_splash_logo.png'
    shutil.copyfile(logo,dst)
    theme=android/'res/values/themes.xml'
    s=theme.read_text()
    s,n=re.subn(r'@drawable/ic_splash_logo(?:_[a-z_]+)?', '@drawable/branch_splash_logo',s)
    assert n==7,n
    theme.write_text(s)
    # The old Lottie file embeds the upstream wordmark. Do not load it at startup.
    # Retain both composition locals used by the existing app's startup coordinator.
    (common/'LaunchAnimation.kt').write_text('''package com.nuvio.app

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.nuvio.app.features.settings.AppIconOption
import kotlinx.coroutines.delay
import nuvio.composeapp.generated.resources.Res
import nuvio.composeapp.generated.resources.branch_mobile_symbol
import org.jetbrains.compose.resources.painterResource

internal val LocalLaunchAnimationLoading = staticCompositionLocalOf<((Boolean) -> Unit)?> { null }
internal val LocalLaunchIcon = staticCompositionLocalOf { AppIconOption.ORIGINAL }

@Composable
internal fun LaunchAnimation(onFinished: () -> Unit) {
    val finish by rememberUpdatedState(onFinished)
    LaunchedEffect(Unit) {
        delay(500)
        finish()
    }
    Column(horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Image(painterResource(Res.drawable.branch_mobile_symbol), "Branch",
            modifier = Modifier.size(144.dp))
        Text("BRANCH", style = MaterialTheme.typography.headlineMedium)
        Text("Powered by Branch Giant Engine", style = MaterialTheme.typography.bodySmall)
    }
}
''',encoding='utf-8')
    # Mobile login uses its normal email/password service. Do not touch backend or TV.
    p=common/'features/auth/AuthScreen.kt'
    s=p.read_text()
    assert s.count('deviceLinkEnabled = serverConnectionState.activeServer.capabilities.tvLogin,')==2
    s=s.replace('deviceLinkEnabled = serverConnectionState.activeServer.capabilities.tvLogin,','deviceLinkEnabled = false,')
    s=s.replace('if (email.isBlank() || password.length < 6 || isLoading) return','if (email.isBlank() || password.isEmpty() || (isSignUp && password.length < 6) || isLoading) return',1)
    old="""            if (isSignUp) AuthRepository.signUpWithEmail(email, password)
            else AuthRepository.signInWithEmail(email, password)
            isLoading = false"""
    new="""            try {
                if (isSignUp) AuthRepository.signUpWithEmail(email.trim(), password)
                else AuthRepository.signInWithEmail(email.trim(), password)
            } finally {
                isLoading = false
            }"""
    assert s.count(old)==1
    s=s.replace(old,new)
    s=s.replace('var password by rememberSaveable { mutableStateOf("") }','var password by remember { mutableStateOf("") }',1)
    p.write_text(s)
    # Preserve resource keys and translations. Only selected product-facing strings
    # are rebranded; third-party service identity, legal notices and URLs stay intact.
    for f in (root/'composeResources').glob('values*/strings.xml'):
        s=f.read_text(encoding='utf-8')
        s=re.sub(r'(<string name="compose_about_made_with">)[^<]*(</string>)',r'\g<1>Made by Dhananjay · Branch Giant Engine\g<2>',s)
        def brand(match):
            key, content=match.group(1),match.group(2)
            if key.startswith(('settings_licenses_', 'community_', 'server_', 'compose_auth_link_', 'settings_tracking_nuvio_', 'trakt_library_source_nuvio', 'trakt_watch_progress_source_nuvio')):
                return match.group(0)
            if 'Nuvio Sync' in content or 'Nuvio Library' in content or 'Nuvio web' in content:
                return match.group(0)
            return match.group(0).replace('Nuvio','Branch') if 'Nuvio' in content and 'http' not in content else match.group(0)
        s=re.sub(r'<string name="([^"]+)">([^<]*)</string>',brand,s)
        f.write_text(s,encoding='utf-8')
    # The private project cannot rely on unauthenticated upstream release history.
    # A local current-build changelog is available even offline.
    p=common/'features/whatsnew/WhatsNewRepository.kt'
    s=p.read_text()
    start=s.index('        return try {',s.index('    suspend fun load('))
    end=s.index('\n    private suspend fun loadInternal(',start)
    s=s[:start]+'''        val current = WhatsNewRelease(
            version = currentVersion,
            title = "Branch Mobile",
            notes = listOf(
                WhatsNewNote(WhatsNewNoteCategory.FIXES, "Branch startup branding and mobile email login layout", null),
                WhatsNewNote(WhatsNewNoteCategory.FIXES, "Single Branch launcher icon and local build information", null),
                WhatsNewNote(WhatsNewNoteCategory.FEATURES, "Extension Store and source management", null),
            ),
            publishedAt = null,
            releaseUrl = null,
        )
        return Result.success(WhatsNewContent(
            snapshot = WhatsNewSnapshot(listOf(current), currentVersion, emptyList(), false),
            fromCache = false, isStale = false, fetchedAtMillis = Clock.System.now().toEpochMilliseconds(),
        ))
    }
'''+s[end:]
    p.write_text(s)
    # Never advertise/download another app's APK. The source repo is private, so
    # manual authenticated Releases access is still needed until a signed release exists.
    p=common/'features/updater/AppUpdaterRepository.kt'
    change(p,'internal const val GITHUB_OWNER = "luqmanfadlli"','internal const val GITHUB_OWNER = "dhananjay3232"')
    change(p,'internal const val GITHUB_REPO = "NuvioMobile-Enhanced"','internal const val GITHUB_REPO = "Branch-TV"')
    change(p,'        val apkAssets = assets.filter { asset ->','''        val apkAssets = assets.filter { asset ->
            val name = asset.name.lowercase()
            if (!name.contains("branch") || !name.contains("mobile") || name.contains("unreleased") || name.contains("debug")) return@filter false''')
    p=common/'features/settings/SupportersContributorsPage.kt'
    change(p,'''    item {
        SupportersContributorsBody(isTablet = isTablet)
    }''','''    item {
        NuvioSurfaceCard {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("Branch Mobile", style = MaterialTheme.typography.titleMedium)
                Text("Made by Dhananjay")
                Text("Development assistance: ChatGPT")
                Text("Branch Giant Engine")
            }
        }
    }
    item {
        Text("Original project community and membership", style = MaterialTheme.typography.titleMedium)
        SupportersContributorsBody(isTablet = isTablet)
    }''')
    p=common/'features/settings/SettingsSearch.kt'
    s=p.read_text()
    import re
    s,n=re.subn(r'    addRow\(\n        page = SettingsPage\.Appearance,\n        key = "app-icon",[\s\S]*?\n    \)\n','',s)
    assert n<=1
    p.write_text(s)


STORE_SOURCE = r'''package com.nuvio.app.features.addons

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Extension
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.nuvio.app.core.build.AppFeaturePolicy
import com.nuvio.app.core.ui.NuvioInputField
import com.nuvio.app.core.ui.NuvioSurfaceCard
import com.nuvio.app.features.plugins.AddPluginRepositoryResult
import com.nuvio.app.features.plugins.PluginRepository
import com.nuvio.app.features.streams.BranchGenesisSources
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.serialization.json.*

internal data class BranchStoreEntry(
    val title: String, val url: String, val ecosystem: String,
    val categories: List<String>, val description: String = "",
    val version: String = "", val format: String = "",
    val configure: Boolean = false,
)

internal data class BranchStoreImportTarget(val url: String, val format: String = "", val plugin: Boolean = false)

internal fun branchStoreImportTarget(
    input: String,
    ecosystem: String,
    formats: List<Pair<String, String>>,
    pluginsEnabled: Boolean,
): BranchStoreImportTarget? {
    val url = input.trim()
    if (url.any { it.isWhitespace() } ||
        listOf("https://", "http://", "stremio://").none { url.startsWith(it, ignoreCase = true) && url.length > it.length }) return null
    // The existing import form still validates the URL, format and consent.
    // Choose a native format only if the selected app maps to exactly one supported format.
    if (ecosystem == "Nuvio" && pluginsEnabled) return BranchStoreImportTarget(url, plugin = true)
    val format = if (ecosystem !in listOf("All", "Branch", "Nuvio", "Stremio")) {
        formats.filter { BranchGenesisSources.formatName(it.first) == ecosystem }.singleOrNull()?.first.orEmpty()
    } else ""
    return BranchStoreImportTarget(url, format)
}

private val bundledSources = listOf(BranchStoreEntry(
    title = "Cinemeta", url = "https://v3-cinemeta.strem.io/manifest.json",
    ecosystem = "Stremio", categories = listOf("Catalogs", "Metadata"),
    description = "Official catalog and metadata manifest",
))

// A public directory entry is data, not trusted executable code. We never run
// a downloaded provider during discovery and never auto-install a listing.
internal object BranchSourceDiscovery {
    private const val DIRECTORY = "https://api.strem.io/addonscollection.json"
    private fun obj(v: JsonElement?) = v as? JsonObject
    private fun arr(v: JsonElement?) = v as? JsonArray ?: JsonArray(emptyList())
    private fun str(v: JsonElement?) = (v as? JsonPrimitive)?.contentOrNull.orEmpty()
    internal fun httpsManifest(s: String): Boolean {
        if (!s.startsWith("https://") || s.length > 2048 || s.any { it.isWhitespace() } ||
            s.contains('\\') || s.contains('@') || s.contains('#')) return false
        val host = s.substringAfter("https://").substringBefore('/').substringBefore('?')
        if (!host.matches(Regex("[A-Za-z0-9.-]+")) || !host.contains('.') ||
            host.all { it.isDigit() || it == '.' } || host.endsWith(".local") ||
            host.endsWith(".localhost") || host.endsWith(".internal")) return false
        return s.substringBefore('?').endsWith("/manifest.json")
    }

    internal fun parseDirectory(payload: String): List<BranchStoreEntry> {
        require(payload.length <= 4_000_000) { "Directory response is too large" }
        val entries = Json.parseToJsonElement(payload) as? JsonArray ?: error("Invalid extension directory")
        return entries.take(2500).mapNotNull { node ->
            val row = obj(node) ?: return@mapNotNull null
            val manifest = obj(row["manifest"]) ?: return@mapNotNull null
            val url = str(row["transportUrl"])
            if (!httpsManifest(url)) return@mapNotNull null
            val name = str(manifest["name"]).take(120).trim()
            if (name.isEmpty()) return@mapNotNull null
            val hints = obj(manifest["behaviorHints"])
            if (str(hints?.get("adult")) == "true") return@mapNotNull null
            val resources = arr(manifest["resources"]).map { v ->
                if (v is JsonObject) str(v["name"]) else str(v)
            }.toSet()
            val categories = buildList {
                if ("catalog" in resources) add("Catalogs")
                if ("meta" in resources) add("Metadata")
                if ("subtitles" in resources) add("Subtitles")
                if ("stream" in resources) add("Streaming Sources")
                if ("player" in resources || "library" in resources) add("Add-ons")
            }
            if (categories.isEmpty()) return@mapNotNull null
            BranchStoreEntry(name, url, "Stremio", categories,
                str(manifest["description"]).take(500), str(manifest["version"]).take(80),
                configure = str(hints?.get("configurationRequired")) == "true")
        }.distinctBy { it.url }.sortedBy { it.title.lowercase() }
    }

    suspend fun discover(): List<BranchStoreEntry> {
        val response = httpRequestRaw("GET", DIRECTORY,
            mapOf("Accept" to "application/json", "Cache-Control" to "no-cache"), "",
            followRedirects = false, maxResponseBodyBytes = 4_000_000)
        require(response.status in 200..299) { "Directory request failed" }
        return parseDirectory(response.body)
    }

    // Only known manifest locations in repositories the user searches. No
    // repository executable is run and no access token is accepted.
    internal fun githubRepoName(input: String): String? {
        val name = Regex("https://github[.]com/([A-Za-z0-9-]+/[A-Za-z0-9_.-]+)/?", RegexOption.IGNORE_CASE)
            .matchEntire(input.trim())?.groupValues?.get(1)?.removeSuffix(".git") ?: return null
        return name.takeIf { it.substringAfter('/') !in listOf("", ".", "..") }
    }

    suspend fun githubSearch(query: String): List<BranchStoreEntry> {
        val clean = query.trim()
        val exact = githubRepoName(clean)
        val endpoint = if (exact != null) "https://api.github.com/repos/$exact" else {
            require(clean.length in 2..80 && clean.matches(Regex("[A-Za-z0-9 ._-]+"))) {
                "Use a GitHub repository link or letters, numbers, spaces, dots, underscores or hyphens"
            }
            val search = clean.replace(" ", "+")
            "https://api.github.com/search/repositories?q=$search&per_page=10"
        }
        val text = httpRequestRaw("GET", endpoint,
            mapOf("Accept" to "application/vnd.github+json", "User-Agent" to "Branch-Mobile"), "",
            followRedirects = false, maxResponseBodyBytes = 2_000_000)
        require(text.status in 200..299) { "GitHub search unavailable (${text.status})" }
        val data = Json.parseToJsonElement(text.body)
        val items = if (exact != null) listOf(data) else arr(obj(data)?.get("items"))
        val results = mutableListOf<BranchStoreEntry>()
        for (item in items.take(10)) {
            val repo = obj(item) ?: continue
            val fullName = str(repo["full_name"])
            val branch = str(repo["default_branch"])
            if (!fullName.matches(Regex("[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")) ||
                !branch.matches(Regex("[A-Za-z0-9_.-]+"))) continue
            val url = "https://raw.githubusercontent.com/$fullName/$branch/manifest.json"
            try {
                val data = fetchAddonResponseText(url)
                if (data.length > 500_000) continue
                val manifest = obj(Json.parseToJsonElement(data)) ?: continue
                val title = str(manifest["name"]).take(100).ifBlank { fullName }
                if (arr(manifest["scrapers"]).isNotEmpty()) {
                    results.add(BranchStoreEntry(title, url, "Nuvio", listOf("Plugins", "Repositories"),
                        fullName, str(manifest["version"]).take(80), "nuvio-repository"))
                } else if (arr(manifest["resources"]).isNotEmpty()) {
                    val wrapper = buildJsonArray {
                        add(buildJsonObject { put("transportUrl",url); put("manifest",manifest) })
                    }
                    results.addAll(parseDirectory(wrapper.toString()))
                }
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { /* Missing or invalid root manifest is not a store entry. */ }
        }
        return results.distinctBy { it.url }
    }
}

internal fun LazyListScope.branchExtensionStoreContent() {
    item(key = "branch-extension-store") { BranchExtensionStore() }
}

internal fun LazyListScope.branchComingSoonContent() {
    item(key = "branch-store-coming-soon") {
        NuvioSurfaceCard {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Branch Store", style = MaterialTheme.typography.titleLarge)
                Text("Coming Soon", style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

@Composable
private fun BranchExtensionStore() {
    val addons by AddonRepository.uiState.collectAsStateWithLifecycle()
    val plugins by PluginRepository.uiState.collectAsStateWithLifecycle()
    val tracking by AddonRepository.pendingTrackingConsent.collectAsStateWithLifecycle()
    val scope = rememberCoroutineScope()
    val formats = branchSourceFormats()
    val groups = listOf("All", "Stremio", "Nuvio", "CloudStream", "Flixclusive", "Vega", "Miru",
        "Seanime", "Sora", "Luna", "Mangayomi JS", "Mangayomi Dart", "Syncler Express", "Syncler Kosmos", "MovieBox", "Branch")
    var tab by rememberSaveable { mutableStateOf("Store") }
    var query by rememberSaveable { mutableStateOf("") }
    var group by rememberSaveable { mutableStateOf("All") }
    var category by rememberSaveable { mutableStateOf("All") }
    var pageSize by rememberSaveable { mutableStateOf(24) }
    var remote by remember { mutableStateOf(emptyList<BranchStoreEntry>()) }
    var github by remember { mutableStateOf(emptyList<BranchStoreEntry>()) }
    var message by remember { mutableStateOf("") }
    var discoveryBusy by remember { mutableStateOf(false) }
    var installBusy by remember { mutableStateOf(false) }
    var review by remember { mutableStateOf<BranchStoreEntry?>(null) }
    var remove by remember { mutableStateOf<Pair<String, Boolean>?>(null) }
    var importFormat by rememberSaveable { mutableStateOf("") }
    var importUrl by rememberSaveable { mutableStateOf("") }
    var repositoryInput by rememberSaveable { mutableStateOf("") }
    var pluginImport by rememberSaveable { mutableStateOf(false) }

    fun install(entry: BranchStoreEntry) {
        if (installBusy) return
        if (entry.configure) {
            message = "This source requires configuration. Configure it with its publisher, then import its manifest URL."
            tab = "Import Source"; importUrl = entry.url; importFormat = ""; pluginImport = false
            return
        }
        installBusy = true; message = "Validating and installing…"
        scope.launch {
            try {
                if (entry.format == "nuvio-repository") {
                    message = when (val result = PluginRepository.addRepository(entry.url)) {
                        is AddPluginRepositoryResult.Success -> "Installed: ${result.repository.name}"
                        is AddPluginRepositoryResult.Error -> result.message
                    }
                } else {
                    val result = if (entry.format.isEmpty()) AddonRepository.addAddon(entry.url)
                        else installBranchSource(entry.format, entry.url)
                    message = when (result) {
                        is AddAddonResult.Success -> "Installed: ${result.manifest.name}"
                        is AddAddonResult.Error -> result.message
                        is AddAddonResult.TrackingConsentRequired -> {
                            AddonRepository.requestTrackingConsent(result.manifest)
                            "Review tracking permission before installing"
                        }
                    }
                }
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { message = "Installation failed. Check the source and connection." }
            finally { installBusy = false }
        }
    }
    fun discover() {
        if (discoveryBusy) return
        discoveryBusy = true
        scope.launch {
            try { remote = BranchSourceDiscovery.discover(); message = "Discovered ${remote.size} directory entries" }
            catch (e: CancellationException) { throw e }
            catch (_: Exception) { message = "Directory unavailable. Existing sources remain available." }
            finally { discoveryBusy = false }
        }
    }
    LaunchedEffect(Unit) { discover() }
    Column(modifier = Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            listOf("Store", "Installed", "Update", "Import Source").forEach { name ->
                FilterChip(selected = tab == name, onClick = { tab = name }, label = { Text(name) })
            }
        }
        if (message.isNotEmpty()) Text(message, style = MaterialTheme.typography.bodyMedium)
        when (tab) {
            "Store" -> {
                NuvioInputField(value = query, onValueChange = { query = it; pageSize = 24 }, placeholder = "Search extensions or paste a source link")
                val exactRepo = BranchSourceDiscovery.githubRepoName(query)
                val pasted = if (exactRepo == null) branchStoreImportTarget(query, group, formats, AppFeaturePolicy.pluginsEnabled) else null
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(enabled = !discoveryBusy, onClick = { discover() }) { Text(if (discoveryBusy) "Searching…" else "Refresh sources") }
                    OutlinedButton(enabled = pasted != null || (!discoveryBusy && query.isNotBlank()), onClick = {
                        if (pasted != null) {
                            importUrl = pasted.url
                            importFormat = pasted.format
                            pluginImport = pasted.plugin
                            repositoryInput = if (pasted.plugin) pasted.url else ""
                            tab = "Import Source"
                            message = ""
                        } else {
                            val search = query
                            discoveryBusy = true
                            scope.launch {
                                try { github = BranchSourceDiscovery.githubSearch(search); group = "All"; category = "All"
                                    // Results are matched by the GitHub search, not by the local title.
                                    if (query == search) query = ""
                                    message = if (exactRepo != null && github.isEmpty())
                                        "No supported root manifest found. Import the publisher's source descriptor in Import Source."
                                    else "Found ${github.size} matching GitHub manifests"
                                }
                                catch (e: CancellationException) { throw e }
                                catch (_: Exception) { message = "GitHub search failed or query is invalid" }
                                finally { discoveryBusy = false }
                            }
                        }
                    }) { Text(when { pasted != null -> "Import link"; exactRepo != null -> "Find repository"; else -> "Search GitHub" }) }
                }
                Text("Applications", style = MaterialTheme.typography.titleMedium)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    groups.forEach { name ->
                        FilterChip(selected = group == name, onClick = { group = name; pageSize = 24 }, label = {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                Icon(Icons.Rounded.Extension, contentDescription = null)
                                Text(name)
                            }
                        })
                    }
                }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("All","Add-ons","Extensions","Plugins","Providers","Repositories","Catalogs","Metadata","Subtitles","Streaming Sources").forEach { name ->
                        FilterChip(selected = category == name, onClick = { category = name; pageSize = 24 }, label = { Text(name) })
                    }
                }
                val sources = (bundledSources + github + remote).distinctBy { it.url }
                    .filter { group == "All" || it.ecosystem == group }
                    .filter { category == "All" || category in it.categories }
                    .filter { query.isBlank() || "${it.title} ${it.description} ${it.ecosystem}".contains(query,true) }
                sources.take(pageSize).forEach { entry ->
                    val installed = addons.addons.any { it.manifestUrl.trimEnd('/') == entry.url.trimEnd('/') } ||
                        plugins.repositories.any { it.manifestUrl.trimEnd('/') == entry.url.trimEnd('/') }
                    NuvioSurfaceCard {
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(entry.title, style = MaterialTheme.typography.titleMedium)
                            Text("${entry.ecosystem} · ${entry.categories.joinToString(" / ")}${if (entry.version.isBlank()) "" else " · v${entry.version}"}")
                            Text("Mobile format detected · Mobile test required · TV not tested")
                            if (entry.description.isNotBlank()) Text(entry.description, maxLines = 3)
                            Button(enabled = !installBusy && !installed, onClick = {
                                if (entry.format == "nuvio-repository") review = entry else install(entry)
                            }) { Text(if (installed) "Installed" else if (entry.configure) "Configure / Import" else "Install") }
                        }
                    }
                }
                if (sources.size > pageSize) TextButton(onClick = { pageSize += 24 }) { Text("Show more") }
                val native = formats.filter { (key,label) ->
                    (group == "All" || group == "Branch" || group.split(' ').all { part -> "$key $label".contains(part,true) }) &&
                        (query.isBlank() || "$key $label".contains(query,true))
                }
                if (native.isNotEmpty() && category in listOf("All","Extensions","Providers")) {
                    Text("Branch Engine source formats", style = MaterialTheme.typography.titleMedium)
                    native.forEach { (format,label) ->
                        NuvioSurfaceCard {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(label, modifier = Modifier.weight(1f))
                                OutlinedButton(onClick = { importFormat = format; importUrl = ""; pluginImport = false; tab = "Import Source" }) { Text("Import") }
                            }
                        }
                    }
                }
                if (sources.isEmpty() && native.isEmpty()) Text("No matching verified-format listing. Search a repository or import a source.")
                if (AppFeaturePolicy.pluginsEnabled && group in listOf("All", "Nuvio") && category in listOf("All","Plugins","Repositories")) {
                    OutlinedButton(onClick = { pluginImport = true; tab = "Import Source" }) { Text("Import Nuvio plugin repository") }
                }
            }
            "Installed", "Update" -> {
                val updating = tab == "Update"
                if (updating) {
                    Button(onClick = { AddonRepository.refreshAll(); if (AppFeaturePolicy.pluginsEnabled) PluginRepository.refreshAll() }) { Text("Check / refresh all") }
                    Text("Refreshes live add-on manifests and plugin repositories. Signed packages require re-import of the new signed version.")
                }
                if (addons.addons.isEmpty() && plugins.repositories.isEmpty()) Text("No installed sources in this profile.")
                val installedByApp = addons.addons.groupBy { BranchGenesisSources.addonOrigin(it.manifestUrl) }.entries.sortedBy { it.key }
                installedByApp.forEach { (ecosystem, entries) ->
                    Text("$ecosystem · ${entries.size}", style = MaterialTheme.typography.titleMedium)
                    entries.forEach { addon ->
                        NuvioSurfaceCard {
                            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                Text(addon.displayTitle, style = MaterialTheme.typography.titleMedium)
                                Text("$ecosystem · ${addon.manifest?.version ?: "Version unavailable"}")
                                addon.errorMessage?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                                if (addon.isRefreshing) Text("Refreshing…")
                                if (updating) OutlinedButton(enabled = !addon.isRefreshing, onClick = { AddonRepository.refreshAddon(addon.manifestUrl,true) }) { Text("Refresh manifest") }
                                else {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text("Enabled", modifier = Modifier.weight(1f))
                                        Switch(checked = addon.enabled, onCheckedChange = { AddonRepository.setAddonEnabled(addon.manifestUrl,it) })
                                    }
                                    TextButton(onClick = { remove = addon.manifestUrl to false }) { Text("Uninstall") }
                                }
                            }
                        }
                    }
                }
                if (plugins.repositories.isNotEmpty()) {
                    Text("Nuvio · ${plugins.repositories.size} repositories", style = MaterialTheme.typography.titleMedium)
                }
                plugins.repositories.forEach { repo ->
                    NuvioSurfaceCard {
                        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            Text(repo.name, style = MaterialTheme.typography.titleMedium)
                            Text("Plugin repository · ${repo.version ?: "Version unavailable"}")
                            repo.errorMessage?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                            if (repo.isRefreshing) Text("Refreshing…")
                            if (updating) OutlinedButton(enabled = !repo.isRefreshing, onClick = { PluginRepository.refreshRepository(repo.manifestUrl,true) }) { Text("Update repository") }
                            else {
                                plugins.scrapers.filter { it.repositoryUrl == repo.manifestUrl }.forEach { scraper ->
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(scraper.name, modifier = Modifier.weight(1f))
                                        Switch(checked = scraper.enabled, onCheckedChange = { PluginRepository.toggleScraper(scraper.id,it) })
                                    }
                                }
                                TextButton(onClick = { remove = repo.manifestUrl to true }) { Text("Uninstall repository") }
                            }
                        }
                    }
                }
            }
            "Import Source" -> {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    FilterChip(selected = !pluginImport,onClick = { pluginImport = false },label = { Text("Add-on / Branch extension") })
                    if (AppFeaturePolicy.pluginsEnabled) FilterChip(selected = pluginImport,onClick = { pluginImport = true },label = { Text("Nuvio plugin repo") })
                }
                if (pluginImport && AppFeaturePolicy.pluginsEnabled) {
                    NuvioInputField(value = repositoryInput, onValueChange = { repositoryInput = it }, placeholder = "Plugin repository manifest URL")
                    Button(enabled = !installBusy && repositoryInput.isNotBlank(), onClick = {
                        val url = repositoryInput.trim()
                        review = BranchStoreEntry("Plugin repository", url, "Nuvio", listOf("Repositories"), format = "nuvio-repository")
                    }) { Text("Review and install") }
                } else {
                    key(importFormat,importUrl) {
                        AddonsPageHeader(modifier = Modifier.fillMaxWidth(), storeImportOnly = true,
                            initialFormat = importFormat, initialUrl = importUrl)
                    }
                }
            }
        }
    }
    if (tab != "Import Source" || pluginImport) tracking?.let { manifest ->
        TrackingAddonConsentDialog(manifest = manifest, onInstall = {
            if (!installBusy) {
                installBusy = true
                scope.launch {
                    try { message = when (val result = AddonRepository.installWithTrackingConsent(manifest)) {
                        is AddAddonResult.Success -> "Installed: ${result.manifest.name}"
                        is AddAddonResult.Error -> result.message
                        is AddAddonResult.TrackingConsentRequired -> "Consent is still required"
                    } }
                    finally { installBusy = false }
                }
            }
        }, onDismiss = AddonRepository::dismissTrackingConsent)
    }
    review?.let { entry ->
        AlertDialog(onDismissRequest = { review = null }, title = { Text("Review plugin repository") },
            text = { Text("This repository may execute third-party code. Install only from a publisher you trust.\n${entry.url}") },
            confirmButton = { TextButton(onClick = { review = null; install(entry) }) { Text("Install") } },
            dismissButton = { TextButton(onClick = { review = null }) { Text("Cancel") } })
    }
    remove?.let { (url,isPlugin) ->
        AlertDialog(onDismissRequest = { remove = null }, title = { Text("Uninstall source?") },
            confirmButton = { TextButton(onClick = {
                if (isPlugin) PluginRepository.removeRepository(url) else AddonRepository.removeAddon(url)
                remove = null
            }) { Text("Uninstall") } }, dismissButton = { TextButton(onClick = { remove = null }) { Text("Cancel") } })
    }
}
'''

def integrate_extension_store(m):
    """Use the existing per-profile repositories, signed importer and runtime."""
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    p=common/'features/addons/BranchExtensionStore.kt'
    p.write_text(STORE_SOURCE,encoding='utf-8')
    p=common/'features/addons/AddonsScreen.kt'
    change(p,'''private fun AddonsPageHeader(
    modifier: Modifier = Modifier,
)''','''internal fun AddonsPageHeader(
    modifier: Modifier = Modifier,
    storeImportOnly: Boolean = false,
    initialFormat: String = "",
    initialUrl: String = "",
)''')
    change(p,'var addonUrl by rememberSaveable { mutableStateOf("") }','var addonUrl by rememberSaveable { mutableStateOf(initialUrl) }')
    change(p,'var branchFormat by rememberSaveable { mutableStateOf("") }','var branchFormat by rememberSaveable { mutableStateOf(initialFormat) }')
    change(p,'''        SectionHeader(stringResource(Res.string.addons_section_overview))
        OverviewCard(overview = overview)''','''        if (!storeImportOnly) {
            SectionHeader(stringResource(Res.string.addons_section_overview))
            OverviewCard(overview = overview)
        }''')
    change(p,'''        SectionHeader(stringResource(Res.string.addons_section_installed))
        if (uiState.addons.isEmpty()) {
            EmptyStateCard(usePersonalMediaCopy = usePersonalMediaCopy)
        }''','''        if (!storeImportOnly) {
            SectionHeader(stringResource(Res.string.addons_section_installed))
            if (uiState.addons.isEmpty()) {
                EmptyStateCard(usePersonalMediaCopy = usePersonalMediaCopy)
            }
        }''')
    # A reviewed package must not survive closing a store import view.
    change(p,'    val pickBranchPackage = rememberBranchPackagePicker { bytes -> signedBytes = bytes }','''    val pickBranchPackage = rememberBranchPackagePicker { bytes -> signedBytes = bytes }
    androidx.compose.runtime.DisposableEffect(Unit) {
        onDispose { cancelBranchSigned() }
    }''')
    p=common/'features/settings/SettingsModels.kt'
    change(p,'    Addons(\n', '''    BranchExtensionStore(
        titleRes = Res.string.branch_extension_store_title,
        category = SettingsCategory.Watch,
        parentPage = ContentDiscovery,
    ),
    BranchStore(
        titleRes = Res.string.branch_store_title,
        category = SettingsCategory.Watch,
        parentPage = ContentDiscovery,
    ),
    Addons(
''')
    change(p,'        SettingsPage.Addons -> Icons.Default.Extension','''        SettingsPage.BranchExtensionStore -> Icons.Default.Extension
        SettingsPage.BranchStore -> Icons.Default.GridView
        SettingsPage.Addons -> Icons.Default.Extension''')
    p=common/'features/settings/ContentDiscoverySettingsPage.kt'
    change(p,'    onAddonsClick: () -> Unit,','''    onExtensionStoreClick: () -> Unit,
    onBranchStoreClick: () -> Unit,
    onAddonsClick: () -> Unit,''')
    change(p,'''                SettingsNavigationRow(
                    title = stringResource(Res.string.compose_settings_page_addons),''','''                SettingsNavigationRow(
                    title = "Extension Store",
                    description = "Discover, install and manage sources",
                    isTablet = isTablet,
                    onClick = onExtensionStoreClick,
                )
                SettingsNavigationRow(
                    title = "Branch Store",
                    description = "Coming Soon",
                    isTablet = isTablet,
                    onClick = onBranchStoreClick,
                )
                SettingsNavigationRow(
                    title = stringResource(Res.string.compose_settings_page_addons),''')
    p=common/'features/settings/SettingsScreen.kt'
    change(p,'''                SettingsPage.ContentDiscovery -> contentDiscoveryContent(
                    isTablet = false,
                    showPluginsEntry = AppFeaturePolicy.pluginsEnabled,''','''                SettingsPage.BranchExtensionStore -> com.nuvio.app.features.addons.branchExtensionStoreContent()
                SettingsPage.BranchStore -> com.nuvio.app.features.addons.branchComingSoonContent()
                SettingsPage.ContentDiscovery -> contentDiscoveryContent(
                    isTablet = false,
                    showPluginsEntry = AppFeaturePolicy.pluginsEnabled,
                    onExtensionStoreClick = { onPageChange(SettingsPage.BranchExtensionStore) },
                    onBranchStoreClick = { onPageChange(SettingsPage.BranchStore) },''')
    change(p,'''                    SettingsPage.ContentDiscovery -> contentDiscoveryContent(
                        isTablet = true,
                        showPluginsEntry = AppFeaturePolicy.pluginsEnabled,''','''                    SettingsPage.BranchExtensionStore -> com.nuvio.app.features.addons.branchExtensionStoreContent()
                    SettingsPage.BranchStore -> com.nuvio.app.features.addons.branchComingSoonContent()
                    SettingsPage.ContentDiscovery -> contentDiscoveryContent(
                        isTablet = true,
                        showPluginsEntry = AppFeaturePolicy.pluginsEnabled,
                        onExtensionStoreClick = { openInlinePage(SettingsPage.BranchExtensionStore) },
                        onBranchStoreClick = { openInlinePage(SettingsPage.BranchStore) },''')
    # Kotlin extensions are imported and called on the current LazyListScope.
    s=p.read_text()
    s=s.replace('import com.nuvio.app.features.whatsnew.WhatsNewSettingsScreen','''import com.nuvio.app.features.whatsnew.WhatsNewSettingsScreen
import com.nuvio.app.features.addons.branchExtensionStoreContent
import com.nuvio.app.features.addons.branchComingSoonContent''')
    s=s.replace('-> com.nuvio.app.features.addons.branchExtensionStoreContent()', '-> branchExtensionStoreContent()')
    s=s.replace('-> com.nuvio.app.features.addons.branchComingSoonContent()', '-> branchComingSoonContent()')
    p.write_text(s)
    p=m/'composeApp/src/commonMain/composeResources/values/strings.xml'
    change(p,'</resources>','''    <string name="branch_extension_store_title">Extension Store</string>
    <string name="branch_store_title">Branch Store</string>
</resources>''')
    p=common/'features/settings/SettingsSearch.kt'
    change(p,'''    addPage(
        page = SettingsPage.Addons,
        key = "addons",''','''    addPage(
        page = SettingsPage.BranchExtensionStore,
        key = "branch-extension-store",
        title = "Extension Store",
        description = "Discover, install and manage sources",
    )
    addPage(
        page = SettingsPage.BranchStore,
        key = "branch-store",
        title = "Branch Store",
        description = "Coming Soon",
    )
    addPage(
        page = SettingsPage.Addons,
        key = "addons",''')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/addons/BranchSourceDiscoveryTest.kt'
    tests.parent.mkdir(parents=True,exist_ok=True)
    tests.write_text('''package com.nuvio.app.features.addons

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import kotlin.test.assertFails

class BranchSourceDiscoveryTest {
    @Test fun githubRepositoryLinksResolveExactOwnerAndRepository() {
        assertEquals("owner/repo", BranchSourceDiscovery.githubRepoName("https://github.com/owner/repo.git"))
        assertEquals("owner/repo", BranchSourceDiscovery.githubRepoName(" https://github.com/owner/repo/ "))
        assertEquals(null, BranchSourceDiscovery.githubRepoName("https://github.com.example.invalid/owner/repo"))
        assertEquals(null, BranchSourceDiscovery.githubRepoName("https://github.com/owner/repo/blob/main/manifest.json"))
        assertEquals(null, BranchSourceDiscovery.githubRepoName("https://github.com/owner/.."))
        assertEquals(null, BranchSourceDiscovery.githubRepoName("https://github.com/owner/repo?token=secret"))
    }

    @Test fun pastedLinksReuseExistingImportWithoutGuessingUnknownFormats() {
        val url = "https://example.invalid/manifest.json"
        val formats = listOf("miru" to "Miru", "mangayomi" to "Mangayomi JS", "syncler" to "Syncler Express")
        assertEquals(BranchStoreImportTarget(url), branchStoreImportTarget(" $url ", "All", formats, true))
        assertEquals(BranchStoreImportTarget(url, "miru"), branchStoreImportTarget(url, "Miru", formats, true))
        assertEquals(BranchStoreImportTarget(url, "mangayomi"), branchStoreImportTarget(url, "Mangayomi JS", formats, true))
        assertEquals(BranchStoreImportTarget(url, "syncler"), branchStoreImportTarget(url, "Syncler Express", formats, true))
        assertEquals(BranchStoreImportTarget(url, plugin = true), branchStoreImportTarget(url, "Nuvio", formats, true))
        assertEquals(BranchStoreImportTarget(url), branchStoreImportTarget(url, "CloudStream", formats, true))
        assertEquals(BranchStoreImportTarget(url), branchStoreImportTarget(url, "Nuvio", formats, false))
        assertEquals(BranchStoreImportTarget("stremio://example.invalid/manifest.json"), branchStoreImportTarget("stremio://example.invalid/manifest.json", "Stremio", formats, true))
        assertEquals(null, branchStoreImportTarget("Miru extension", "Miru", formats, true))
        assertEquals(null, branchStoreImportTarget("https://", "Miru", formats, true))
    }

    @Test fun directoryDeduplicatesAndCategorizes() {
        val entry = """{"transportUrl":"https://example.org/manifest.json","manifest":{"name":"Example","version":"1.0","resources":["catalog",{"name":"meta"}]}}"""
        val results = BranchSourceDiscovery.parseDirectory("[$entry,$entry]")
        assertEquals(1, results.size)
        assertEquals(listOf("Catalogs","Metadata"), results.single().categories)
    }

    @Test fun rejectsUnsafeUrlsAndUnknownResources() {
        assertFalse(BranchSourceDiscovery.httpsManifest("http://example.org/manifest.json"))
        assertFalse(BranchSourceDiscovery.httpsManifest("https://user@example.org/manifest.json"))
        assertFalse(BranchSourceDiscovery.httpsManifest("https://127.0.0.1/manifest.json"))
        assertFalse(BranchSourceDiscovery.httpsManifest("https://localhost/manifest.json"))
        assertFalse(BranchSourceDiscovery.httpsManifest("https://example.org/other.json"))
        assertTrue(BranchSourceDiscovery.httpsManifest("https://example.org/manifest.json"))
        assertEquals(0, BranchSourceDiscovery.parseDirectory("""[{"transportUrl":"https://example.org/manifest.json","manifest":{"name":"Unknown","resources":["unknown"]}}]""").size)
        assertFails { BranchSourceDiscovery.parseDirectory("{}") }
    }
}
''',encoding='utf-8')


def integrate_repository_store(m):
    """Expose the existing repository parser and signed updater to Branch Mobile."""
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'
    ios=m/'composeApp/src/iosMain/kotlin/com/nuvio/app'
    host=m/'branchEngine/src/main/java/com/nuvio/tv/core/universal/BranchMobileHost.kt'
    # Network work must not hold the monitor that UI cancellation uses.
    change(host,'    @Synchronized fun clearReview() { signedReview = null }','''    data class RepositoryCandidate(val index: Int, val name: String, val format: String)
    data class RepositoryPreview(val token: String, val candidates: List<RepositoryCandidate>)
    private var generation = 0L
    private var repositoryReview: Pair<String,BranchRepositoryImport.Preview>? = null
    @Synchronized fun clearReview() {
        generation++
        signedReview = null
        repositoryReview = null
    }
    private fun newReview(): Long = synchronized(this) {
        clearReview()
        generation
    }
    private fun current(epoch: Long, active: () -> Boolean): Boolean =
        active() && synchronized(this) { generation == epoch }

    fun availableLegacyFormats(): List<Pair<String,String>> =
        BranchNativeFormat.entries.mapNotNull { format ->
            val legacy = format.importFormat ?: return@mapNotNull null
            if (engine.signedRuntimePlan(format)?.unavailable?.isEmpty() == true) format.key to legacy.label else null
        }

    fun discoverRepository(profile: Int, url: String, active: () -> Boolean): RepositoryPreview {
        val epoch = newReview()
        val preview = engine.discoverRepository(profile,url) { current(epoch,active) }
        val token = java.util.UUID.randomUUID().toString()
        synchronized(this) {
            check(current(epoch,active))
            repositoryReview = token to preview
        }
        return RepositoryPreview(token,preview.candidates.mapIndexedNotNull { index, candidate ->
            if (engine.signedRuntimePlan(candidate.draft.format)?.unavailable?.isEmpty() == true)
                RepositoryCandidate(index,candidate.name,candidate.draft.format.key) else null
        })
    }

    fun prepareCandidate(profile: Int, token: String, index: Int, active: () -> Boolean): SignedPreview {
        val (epoch, preview) = synchronized(this) {
            val (stored, preview) = repositoryReview ?: error("Reopen the repository")
            require(stored == token && preview.profile == profile && index in preview.candidates.indices)
            generation to preview
        }
        val review = engine.prepareRepositoryCandidate(preview,index) { current(epoch,active) }
        return publishReview(epoch,review,active)
    }

    fun checkSignedUpdate(profile: Int, provider: String, active: () -> Boolean): String =
        engine.checkSignedUpdate(profile,provider,active).state.name

    fun signedUpdateAvailable(profile: Int, provider: String): Boolean =
        engine.signedPlugins(profile).any { it.provider == provider && it.updateUrl != null && it.enabled }

    private fun publishReview(epoch: Long, review: BranchPluginReview, active: () -> Boolean): SignedPreview {
        val token = java.util.UUID.randomUUID().toString()
        synchronized(this) {
            check(current(epoch,active))
            signedReview = token to review
        }
        val manifest = review.manifest
        return SignedPreview(token, listOf(
            "Provider: ${manifest.providerId}  ${manifest.version}",
            "Runtime: ${manifest.runtime.label}",
            "Format: ${manifest.format.key}",
            "Signer fingerprint: ${review.fingerprint}",
            "New signer: ${review.newSigner}",
            "Operations: ${manifest.operations.joinToString()}",
            "Allowed origins: ${manifest.origins.joinToString()}",
            "Source: ${review.directSource ?: "Publisher signed package"}",
            "Artifact SHA-256: ${manifest.artifactSha256}",
            if (review.directSource != null) "Locally sealed source; publisher identity is not certified" else ""
        ).filter { it.isNotBlank() }.joinToString("\\n"), review.updateCandidate != null)
    }''')
    change(host,'data class SignedPreview(val token: String, val details: String)','data class SignedPreview(val token: String, val details: String, val canUpdate: Boolean)')
    s=host.read_text()
    start=s.index('    @Synchronized fun prepareSigned(')
    end=s.index('    suspend fun approveSigned(',start)
    s=s[:start]+'''    fun prepareSigned(profile: Int, url: String, bytes: ByteArray?, key: String, fingerprint: String, active: () -> Boolean): SignedPreview {
        val epoch = newReview()
        val review = engine.prepareSignedPackage(profile,bytes ?: engine.downloadSignedPackage(url),key,fingerprint,url.takeIf { bytes == null }) { current(epoch,active) }
        return publishReview(epoch,review,active)
    }
'''+s[end:]
    host.write_text(s)
    change(host,'suspend fun approveSigned(profile: Int, token: String, active: () -> Boolean, register: suspend (String) -> Boolean)','suspend fun approveSigned(profile: Int, token: String, allowUpdates: Boolean, active: () -> Boolean, register: suspend (String) -> Boolean)')
    change(host,'engine.approveSignedPackage(review,false,active,register)','engine.approveSignedPackage(review,allowUpdates && review.updateCandidate != null,active,register)')
    bridge=common/'features/addons/BranchSourceBridge.kt'
    change(bridge,'internal data class BranchSignedReview(val token: String, val details: String)','internal data class BranchSignedReview(val token: String, val details: String, val canUpdate: Boolean = false)')
    change(bridge,'internal expect suspend fun approveBranchSigned(token: String): AddAddonResult','internal expect suspend fun approveBranchSigned(token: String, allowUpdates: Boolean = false): AddAddonResult')
    with bridge.open('a') as f:f.write('''
internal data class BranchRepositoryCandidate(val index: Int, val name: String, val format: String)
internal data class BranchRepositoryPreview(val token: String, val candidates: List<BranchRepositoryCandidate>)
internal expect suspend fun discoverBranchRepository(url: String): BranchRepositoryPreview
internal expect suspend fun prepareBranchCandidate(token: String,index: Int): BranchSignedReview
internal expect suspend fun checkBranchSignedUpdate(manifestUrl: String): String
''')
    bridge=android/'features/addons/BranchSourceBridge.kt'
    change(bridge,'BranchNativeFormat.entries.mapNotNull { f -> f.importFormat?.let { f.key to it.label } } + ("branch-signed" to "Signed Branch plugin (.branchpkg)")','BranchMobileRuntime.sourceFormats()')
    change(bridge,'internal actual suspend fun approveBranchSigned(token: String): AddAddonResult = BranchMobileRuntime.approveSigned(token)','internal actual suspend fun approveBranchSigned(token: String, allowUpdates: Boolean): AddAddonResult = BranchMobileRuntime.approveSigned(token,allowUpdates)')
    with bridge.open('a') as f:f.write('''
internal actual suspend fun discoverBranchRepository(url: String): BranchRepositoryPreview =
    BranchMobileRuntime.discoverRepository(url)
internal actual suspend fun prepareBranchCandidate(token: String,index: Int): BranchSignedReview =
    BranchMobileRuntime.prepareCandidate(token,index)
internal actual suspend fun checkBranchSignedUpdate(manifestUrl: String): String =
    BranchMobileRuntime.checkSignedUpdate(manifestUrl)
''')
    bridge=ios/'features/addons/BranchSourceBridge.kt'
    change(bridge,'internal actual suspend fun approveBranchSigned(token: String): AddAddonResult','internal actual suspend fun approveBranchSigned(token: String, allowUpdates: Boolean): AddAddonResult')
    with bridge.open('a') as f:f.write('''
internal actual suspend fun discoverBranchRepository(url: String): BranchRepositoryPreview = error("Android source runtime required")
internal actual suspend fun prepareBranchCandidate(token: String,index: Int): BranchSignedReview = error("Android source runtime required")
internal actual suspend fun checkBranchSignedUpdate(manifestUrl: String): String = "Android source runtime required"
''')
    runtime=android/'core/network/BranchMobileRuntime.kt'
    change(runtime,'import com.nuvio.app.features.addons.BranchSignedReview','''import com.nuvio.app.features.addons.BranchSignedReview
import com.nuvio.app.features.addons.BranchRepositoryPreview
import com.nuvio.app.features.addons.BranchRepositoryCandidate
import kotlinx.coroutines.Job
import kotlin.coroutines.coroutineContext''')
    change(runtime,'BranchSignedReview(review.token,review.details)','BranchSignedReview(review.token,review.details,review.canUpdate)')
    change(runtime,'suspend fun approveSigned(token: String): AddAddonResult','suspend fun approveSigned(token: String, allowUpdates: Boolean): AddAddonResult')
    change(runtime,'engine.approveSigned(id,token,{ profile()==id })','engine.approveSigned(id,token,allowUpdates,{ profile()==id })')
    change(runtime,'    fun cancelSigned() { host?.clearReview() }','''    fun sourceFormats(): List<Pair<String,String>> = host?.let {
        it.availableLegacyFormats() + ("branch-signed" to "Signed Branch plugin (.branchpkg)")
    } ?: emptyList()

    private fun writableProfile(): Int {
        val active = ProfileRepository.state.value.activeProfile ?: error("Choose a profile first")
        require(active.profileIndex == 1 || !active.usesPrimaryAddons) { "Install from the primary profile" }
        return profile(true) ?: error("Sign in and select a profile first")
    }

    suspend fun discoverRepository(url: String): BranchRepositoryPreview = installMutex.withLock {
        val engine = host ?: error("Branch Giant Engine not ready")
        val id = writableProfile()
        val job = coroutineContext[Job]
        val review = withContext(Dispatchers.IO) {
            engine.discoverRepository(id,url.trim()) { profile() == id && job?.isActive != false }
        }
        BranchRepositoryPreview(review.token,review.candidates.map {
            BranchRepositoryCandidate(it.index,it.name,it.format)
        })
    }

    suspend fun prepareCandidate(token: String,index: Int): BranchSignedReview = installMutex.withLock {
        val engine = host ?: error("Branch Giant Engine not ready")
        val id = writableProfile()
        val job = coroutineContext[Job]
        val review = withContext(Dispatchers.IO) {
            engine.prepareCandidate(id,token,index) { profile() == id && job?.isActive != false }
        }
        BranchSignedReview(review.token,review.details,review.canUpdate)
    }

    suspend fun checkSignedUpdate(manifestUrl: String): String = installMutex.withLock {
        val engine = host ?: return@withLock "Engine unavailable"
        val id = profile() ?: return@withLock "Choose a profile first"
        val prefix = "https://branch-local.invalid/signed/"
        if (!manifestUrl.startsWith(prefix) || !manifestUrl.endsWith("/manifest.json"))
            return@withLock "Not a signed Branch provider"
        val provider = manifestUrl.removePrefix(prefix).removeSuffix("/manifest.json")
        if (!provider.matches(Regex("[A-Za-z0-9_.-]{1,160}"))) return@withLock "Invalid provider identity"
        if (!registered(manifestUrl.removeSuffix("/manifest.json"))) return@withLock "Enable the installed provider first"
        val active = ProfileRepository.state.value.activeProfile ?: return@withLock "Choose a profile first"
        if (active.profileIndex != 1 && active.usesPrimaryAddons) return@withLock "Update from the primary profile"
        val job = coroutineContext[Job]
        val state = withContext(Dispatchers.IO) {
            if (!engine.signedUpdateAvailable(id,provider)) "NO_FEED"
            else engine.checkSignedUpdate(id,provider) { profile() == id && job?.isActive != false }
        }
        if (state == "UPDATED" && profile() == id) AddonRepository.refreshAddon(manifestUrl,true)
        when (state) {
            "UPDATED" -> "Verified update installed"
            "CURRENT" -> "Already up to date"
            "REVIEW_REQUIRED" -> "New version requires manual signature or permission review"
            "NO_FEED" -> "No approved update feed; import the new signed package manually"
            else -> "Update not installed: $state"
        }
    }
    fun cancelSigned() { host?.clearReview() }''')
    # The legacy importer retains its layout and security review.
    screen=common/'features/addons/AddonsScreen.kt'
    change(screen,'    signedReview?.let { review ->','''    signedReview?.let { review ->
        var allowUpdates by remember(review.token) { mutableStateOf(false) }''')
    change(screen,'text = { Text(review.details) },','''text = {
                Column {
                    Text(review.details)
                    if (review.canUpdate) Row(verticalAlignment = Alignment.CenterVertically) {
                        androidx.compose.material3.Checkbox(checked = allowUpdates, onCheckedChange = { allowUpdates = it })
                        Text("Allow verified updates from this package URL")
                    }
                }
            },''')
    change(screen,'approveBranchSigned(review.token)','approveBranchSigned(review.token,allowUpdates)')
    store=common/'features/addons/BranchExtensionStore.kt'
    change(store,'import androidx.compose.foundation.layout.padding','''import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import coil3.compose.AsyncImage''')
    change(store,'private val bundledSources = listOf','''// Publisher-owned app icon resources, referenced for identification only.
private val appIcons = mapOf(
    "Stremio" to "https://raw.githubusercontent.com/Stremio/stremio-web/e5a556f9b4b08bdcc61583029b44ae2835f7e5dd/assets/images/stremio_symbol.png",
    "Nuvio" to "https://raw.githubusercontent.com/NuvioMedia/NuvioMobile/e0fe0adc41050bce3c66bd90e6e314f49c80a2ca/composeApp/src/androidMain/res/mipmap-hdpi/ic_launcher.webp",
    "Miru" to "https://raw.githubusercontent.com/miru-project/miru-app/b252133227750d0a5b9f1f24d28fcc581df9c860/assets/icon/logo.png",
    "CloudStream" to "https://raw.githubusercontent.com/recloudstream/cloudstream/4db8283008cabc08a001db4d5d2735051cd3fd9c/app/src/main/res/mipmap-hdpi/ic_launcher.png",
    "Flixclusive" to "https://raw.githubusercontent.com/flixclusiveorg/Flixclusive/38b4d87ef7e38b717bcdd4f368a756c9583c7063/core/presentation/mobile/src/main/res/mipmap-hdpi/ic_launcher.png",
    "Vega" to "https://raw.githubusercontent.com/vega-org/vega-app/a826886bfc3f803d578a11b1c1ac914444abcddf/assets/adaptive_icon.png",
)

private val bundledSources = listOf''')
    change(store,'    suspend fun discover(): List<BranchStoreEntry> {','''    // The official Miru index describes source files but is not itself executable.
    // Only individual video modules with matching package/file identity are offered.
    internal fun parseMiruDirectory(payload: String): List<BranchStoreEntry> {
        require(payload.length <= 1_000_000)
        val rows = Json.parseToJsonElement(payload) as? JsonArray ?: error("Invalid Miru directory")
        return rows.take(1000).mapNotNull { value ->
            val row = obj(value) ?: return@mapNotNull null
            if (str(row["type"]) != "bangumi" || str(row["nsfw"]) == "true") return@mapNotNull null
            val id = str(row["package"])
            val name = str(row["name"]).trim().take(120)
            val file = str(row["url"])
            if (name.isBlank() || !id.matches(Regex("[A-Za-z0-9._-]{1,100}")) ||
                id == "." || id == ".." || file != "$id.js") return@mapNotNull null
            BranchStoreEntry(name,"https://raw.githubusercontent.com/miru-project/repo/main/repo/$file",
                "Miru",listOf("Extensions","Providers"),
                str(row["description"]).take(500),str(row["version"]).take(80),"branch-repository")
        }.distinctBy { it.url }.sortedBy { it.title.lowercase() }
    }

    suspend fun discoverMiru(): List<BranchStoreEntry> = parseMiruDirectory(
        fetchAddonResponseText("https://raw.githubusercontent.com/miru-project/repo/main/index.json",true)
    )

    suspend fun discover(): List<BranchStoreEntry> {''')
    change(store,'    var remote by remember { mutableStateOf(emptyList<BranchStoreEntry>()) }','''    var remote by remember { mutableStateOf(emptyList<BranchStoreEntry>()) }
    var miru by remember { mutableStateOf(emptyList<BranchStoreEntry>()) }
    var nativeRepository by remember { mutableStateOf<BranchRepositoryPreview?>(null) }
    var nativeReview by remember { mutableStateOf<BranchSignedReview?>(null) }
    var nativeRepositoryInput by rememberSaveable { mutableStateOf("") }
    var nativeImport by rememberSaveable { mutableStateOf(false) }''')
    change(store,'    fun install(entry: BranchStoreEntry) {','''    fun openNativeRepository(url: String, selectSingle: Boolean = false) {
        if (installBusy) return
        installBusy = true
        nativeRepository = null
        nativeReview = null
        scope.launch {
            try {
                val preview = discoverBranchRepository(url)
                nativeRepository = preview
                if (selectSingle && preview.candidates.size == 1) {
                    nativeReview = prepareBranchCandidate(preview.token,preview.candidates.single().index)
                }
                message = "Found ${preview.candidates.size} format-eligible source(s); review required"
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { message = "Repository could not be validated for Branch Engine" }
            finally { installBusy = false }
        }
    }
    fun selectNativeCandidate(preview: BranchRepositoryPreview, candidate: BranchRepositoryCandidate) {
        if (installBusy) return
        installBusy = true
        scope.launch {
            try { nativeReview = prepareBranchCandidate(preview.token,candidate.index) }
            catch (e: CancellationException) { throw e }
            catch (_: Exception) { message = "Source failed Branch ABI or integrity validation" }
            finally { installBusy = false }
        }
    }
    fun install(entry: BranchStoreEntry) {''')
    change(store,'        if (installBusy) return\n        if (entry.configure) {','''        if (installBusy) return
        if (entry.format == "branch-repository") {
            openNativeRepository(entry.url,selectSingle = true)
            return
        }
        if (entry.configure) {''')
    change(store,'''            try { remote = BranchSourceDiscovery.discover(); message = "Discovered ${remote.size} directory entries" }
            catch (e: CancellationException) { throw e }
            catch (_: Exception) { message = "Directory unavailable. Existing sources remain available." }
            finally { discoveryBusy = false }''','''            try {
                val errors = mutableListOf<String>()
                try { remote = BranchSourceDiscovery.discover() }
                catch (e: CancellationException) { throw e }
                catch (_: Exception) { errors.add("Stremio") }
                try { miru = BranchSourceDiscovery.discoverMiru() }
                catch (e: CancellationException) { throw e }
                catch (_: Exception) { errors.add("Miru") }
                message = "Discovered ${remote.size + miru.size} entries" +
                    if (errors.isEmpty()) "" else "; unavailable directories: ${errors.joinToString()}"
            } finally { discoveryBusy = false }''')
    change(store,'                                Icon(Icons.Rounded.Extension, contentDescription = null)','''                                val logo = appIcons[name]
                                if (logo == null) Icon(Icons.Rounded.Extension, contentDescription = null)
                                else AsyncImage(model = logo, contentDescription = null, modifier = Modifier.size(22.dp))''')
    change(store,'(bundledSources + github + remote).distinctBy','(bundledSources + github + remote + miru).distinctBy')
    change(store,'else if (entry.configure) "Configure / Import" else "Install"','else if (entry.configure) "Configure / Import" else if (entry.format == "branch-repository") "Review & install" else "Install"')
    change(store,'Text("Refreshes live add-on manifests and plugin repositories. Signed packages require re-import of the new signed version.")','Text("Refresh manifests or check signed providers with an approved update feed.")')
    change(store,'''                            if (updating) OutlinedButton(enabled = !addon.isRefreshing, onClick = { AddonRepository.refreshAddon(addon.manifestUrl,true) }) { Text("Refresh manifest") }''','''                            if (updating) {
                                if (addon.manifestUrl.startsWith("https://branch-local.invalid/signed/")) {
                                    OutlinedButton(enabled = !installBusy, onClick = {
                                        installBusy = true
                                        scope.launch {
                                            try { message = checkBranchSignedUpdate(addon.manifestUrl) }
                                            catch (e: CancellationException) { throw e }
                                            catch (_: Exception) { message = "Signed update failed validation" }
                                            finally { installBusy = false }
                                        }
                                    }) { Text("Check signed update") }
                                } else OutlinedButton(enabled = !addon.isRefreshing, onClick = {
                                    AddonRepository.refreshAddon(addon.manifestUrl,true)
                                }) { Text("Refresh manifest") }
                            }''')
    change(store,'FilterChip(selected = !pluginImport,onClick = { pluginImport = false },label = { Text("Add-on / Branch extension") })','''FilterChip(selected = !pluginImport && !nativeImport,onClick = { pluginImport = false; nativeImport = false },label = { Text("Add-on / Branch extension") })
                    FilterChip(selected = nativeImport,onClick = { nativeImport = true; pluginImport = false },label = { Text("Provider repository / JS") })''')
    change(store,'if (AppFeaturePolicy.pluginsEnabled) FilterChip(selected = pluginImport,onClick = { pluginImport = true },','if (AppFeaturePolicy.pluginsEnabled) FilterChip(selected = pluginImport,onClick = { pluginImport = true; nativeImport = false },')
    change(store,'                if (pluginImport && AppFeaturePolicy.pluginsEnabled) {','''                if (nativeImport) {
                    NuvioInputField(value = nativeRepositoryInput, onValueChange = { nativeRepositoryInput = it }, placeholder = "Explicit HTTPS repository JSON or JS file")
                    Button(enabled = !installBusy && nativeRepositoryInput.isNotBlank(),onClick = {
                        openNativeRepository(nativeRepositoryInput)
                    }) { Text("Find providers") }
                } else if (pluginImport && AppFeaturePolicy.pluginsEnabled) {''')
    change(store,'importFormat = format; importUrl = ""; pluginImport = false; tab = "Import Source"','importFormat = format; importUrl = ""; pluginImport = false; nativeImport = false; tab = "Import Source"')
    change(store,'pluginImport = true; tab = "Import Source"','pluginImport = true; nativeImport = false; tab = "Import Source"')
    change(store,'    if (tab != "Import Source" || pluginImport) tracking?.let','    if (tab != "Import Source" || pluginImport || nativeImport) tracking?.let')
    change(store,'    review?.let { entry ->','''    nativeRepository?.takeIf { nativeReview == null && !installBusy }?.let { preview ->
        AlertDialog(onDismissRequest = { nativeRepository = null; cancelBranchSigned() },
            title = { Text("Repository providers") },
            text = {
                androidx.compose.foundation.lazy.LazyColumn {
                    items(preview.candidates.size) { index ->
                        val candidate = preview.candidates[index]
                        TextButton(onClick = { selectNativeCandidate(preview,candidate) }) {
                            Text("${candidate.name} · ${candidate.format}")
                        }
                    }
                    if (preview.candidates.isEmpty()) item { Text("No supported provider metadata found") }
                }
            },
            confirmButton = { TextButton(onClick = { nativeRepository = null; cancelBranchSigned() }) { Text("Close") } },
            dismissButton = if (preview.candidates.size > 1) {
                {
                    TextButton(enabled = !installBusy, onClick = {
                        nativeRepository = null; installBusy = true
                        scope.launch {
                            var registered = 0
                            var failed = 0
                            var consent = 0
                            try {
                                for (candidate in preview.candidates) {
                                    try {
                                        val review = prepareBranchCandidate(preview.token, candidate.index)
                                        when (approveBranchSigned(review.token, false)) {
                                            is AddAddonResult.Success -> registered++
                                            is AddAddonResult.TrackingConsentRequired -> consent++
                                            is AddAddonResult.Error -> failed++
                                        }
                                    } catch (e: CancellationException) { throw e }
                                    catch (_: Exception) { failed++ }
                                }
                                message = "Registered $registered of ${preview.candidates.size} provider(s)" +
                                    (if (failed > 0) "; $failed failed validation" else "") +
                                    (if (consent > 0) "; $consent need tracking consent review" else "")
                            } finally {
                                cancelBranchSigned()
                                installBusy = false
                            }
                        }
                    }) { Text("Register All (${preview.candidates.size})") }
                }
            } else null)
    }
    nativeReview?.let { candidate ->
        var allowUpdates by remember(candidate.token) { mutableStateOf(false) }
        AlertDialog(onDismissRequest = { nativeReview = null; nativeRepository = null; cancelBranchSigned() },
            title = { Text("Review provider") },
            text = { Column {
                Text(candidate.details)
                if (candidate.canUpdate) Row(verticalAlignment = Alignment.CenterVertically) {
                    androidx.compose.material3.Checkbox(checked = allowUpdates,onCheckedChange = { allowUpdates = it })
                    Text("Allow verified updates")
                }
            } },
            confirmButton = { TextButton(enabled = !installBusy,onClick = {
                nativeReview = null; nativeRepository = null; installBusy = true
                scope.launch {
                    try {
                        message = when (val result = approveBranchSigned(candidate.token,allowUpdates)) {
                            is AddAddonResult.Success -> "Installed: ${result.manifest.name}"
                            is AddAddonResult.Error -> result.message
                            is AddAddonResult.TrackingConsentRequired -> {
                                AddonRepository.requestTrackingConsent(result.manifest)
                                "Review tracking consent"
                            }
                        }
                    } catch (e: CancellationException) { throw e }
                    catch (_: Exception) { message = "Provider installation failed" }
                    finally { installBusy = false }
                }
            }) { Text("Approve and install") } },
            dismissButton = { TextButton(onClick = { nativeReview = null; nativeRepository = null; cancelBranchSigned() }) { Text("Cancel") } })
    }
    review?.let { entry ->''')
    change(store,'import androidx.compose.foundation.layout.size','''import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll''')
    change(store,'androidx.compose.foundation.lazy.LazyColumn {','androidx.compose.foundation.lazy.LazyColumn(modifier = Modifier.heightIn(max = 300.dp)) {')
    change(store,'text = { Column {\n                Text(candidate.details)','text = { Column(modifier = Modifier.heightIn(max = 320.dp).verticalScroll(rememberScrollState())) {\n                Text(candidate.details)')
    change(store,'                if (sources.isEmpty() && native.isEmpty()) Text("No matching verified-format listing. Search a repository or import a source.")','''                if (group in listOf("All","Vega","Miru","Seanime","Sora","Luna","Mangayomi JS","Branch")) {
                    OutlinedButton(onClick = {
                        nativeImport = true; pluginImport = false; tab = "Import Source"
                    }) { Text("Browse compatible repository / JS") }
                }
                if (sources.isEmpty() && native.isEmpty()) Text("No matching verified-format listing. Search a repository or import a source.")''')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/addons/BranchSourceDiscoveryTest.kt'
    change(tests,'    @Test fun rejectsUnsafeUrlsAndUnknownResources() {','''    @Test fun miruDirectoryChecksPackageAndVideoType() {
        val input = """[
            {"name":"Example","package":"example.org","url":"example.org.js","type":"bangumi","version":"1.0","nsfw":"false"},
            {"name":"Manga","package":"manga.org","url":"manga.org.js","type":"manga"},
            {"name":"Bad path","package":"example.org","url":"../example.org.js","type":"bangumi"},
            {"name":"Adult","package":"adult.org","url":"adult.org.js","type":"bangumi","nsfw":"true"}
        ]"""
        val results = BranchSourceDiscovery.parseMiruDirectory(input)
        assertEquals(1,results.size)
        assertEquals("Miru",results.single().ecosystem)
        assertEquals("branch-repository",results.single().format)
        assertTrue(results.single().url.endsWith("/repo/example.org.js"))
    }

    @Test fun rejectsUnsafeUrlsAndUnknownResources() {''')


# Preserve the original seven component class names for installed app updates.
# Internal enum names remain stable for existing theme references; public names are Branch colors.
BRANCH_LOGOS = (
    ('ORIGINAL', 'original', 'AppIconDefault', 'Mint Green', 'mint', 'Branch_01_Mint_Green.png'),
    ('ARCTIC_BLUE', 'branch_electric_blue', 'AppIconArcticBlue', 'Electric Blue', 'electric_blue', 'Branch_02_Electric_Blue.png'),
    ('GRAPHITE', 'branch_violet', 'AppIconGraphite', 'Violet', 'violet', 'Branch_03_Violet.png'),
    ('RED', 'branch_red', 'AppIconRed', 'Red', 'red', 'Branch_04_Red.png'),
    ('COPPER', 'branch_orange', 'AppIconCopper', 'Orange', 'orange', 'Branch_05_Orange.png'),
    ('GOLD', 'branch_gold', 'AppIconGold', 'Gold', 'gold', 'Branch_06_Gold.png'),
    ('CYAN', 'branch_cyan', 'AppIconCyan', 'Cyan', 'cyan', 'Branch_07_Cyan.png'),
    ('ROSE_GOLD', 'branch_purple_pink', 'AppIconRoseGold', 'Purple Pink', 'purple_pink', 'Branch_08_Purple_Pink.png'),
    ('EMERALD', 'branch_teal', 'AppIconEmerald', 'Teal', 'teal', 'Branch_09_Teal.png'),
)

def integrate_branch_logos(m, logo_dir):
    import re
    common=m/'composeApp/src/commonMain'
    settings=common/'kotlin/com/nuvio/app/features/settings'
    android=m/'composeApp/src/androidMain'
    android_res=android/'res/mipmap-xxxhdpi'
    android_res.mkdir(parents=True,exist_ok=True)
    drawable=common/'composeResources/drawable'
    drawable.mkdir(parents=True,exist_ok=True)
    for enum,key,cls,label,color,file in BRANCH_LOGOS:
        source=logo_dir/file
        assert source.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'), file
        shutil.copyfile(source,drawable/f'branch_icon_{color}.png')
        shutil.copyfile(source,android_res/f'branch_icon_{color}.png')
    shutil.copyfile(logo_dir/BRANCH_LOGOS[0][-1],drawable/'branch_mobile_symbol.png')
    shutil.copyfile(logo_dir/BRANCH_LOGOS[0][-1],android/'res/drawable-nodpi/branch_splash_logo.png')
    # Existing enum symbols are kept so app theme and unrelated callers still compile.
    opt=settings/'AppIconOption.kt'
    s=opt.read_text()
    start=s.index('    ORIGINAL('); end=s.index('    ;',start)
    entries=[]
    for enum,key,cls,label,color,file in BRANCH_LOGOS:
        platform='null' if enum=='ORIGINAL' else f'"{cls}"'
        entries.append(f'    {enum}(key = "{key}", platformName = {platform}),\n')
    opt.write_text(s[:start]+''.join(entries)+s[end:])
    # Every Branch icon is free and selectable. No upstream membership request in picker.
    picker=settings/'AppIconPicker.kt'
    s=picker.read_text()
    start=s.index('    val access by remember {'); end=s.index('    val horizontalPadding',start)
    s=s[:start]+'    val icons = AppIconOption.entries\n'+s[end:]
    s=s.replace('import com.nuvio.app.features.membership.MemberAccessRepository\n','').replace('import androidx.lifecycle.compose.collectAsStateWithLifecycle\n','')
    picker.write_text(s)
    # All icon labels are unique and use the same keys across localizations.
    strings=common/'composeResources/values/strings.xml'
    s=strings.read_text()
    labels=''.join(f'    <string name="branch_icon_{color}">{label}</string>\n' for _,_,_,label,color,_ in BRANCH_LOGOS)
    assert s.count('</resources>')==1
    strings.write_text(s.replace('</resources>',labels+'</resources>'))
    resources=settings/'AppIconResources.kt'
    resources.write_text('''package com.nuvio.app.features.settings

import com.nuvio.app.core.ui.AppTheme
import nuvio.composeapp.generated.resources.*
import org.jetbrains.compose.resources.DrawableResource
import org.jetbrains.compose.resources.StringResource

internal val AppIconOption.labelResource: StringResource
    get() = when (this) {
'''+''.join(f'        AppIconOption.{enum} -> Res.string.branch_icon_{color}\n' for enum,_,_,_,color,_ in BRANCH_LOGOS)+'''    }

internal val AppIconOption.previewResource: DrawableResource
    get() = when (this) {
'''+''.join(f'        AppIconOption.{enum} -> Res.drawable.branch_icon_{color}\n' for enum,_,_,_,color,_ in BRANCH_LOGOS)+'''    }

internal val AppIconOption.wordmarkResource: DrawableResource
    get() = previewResource

internal fun AppTheme.wordmarkResource(fallback: AppIconOption): DrawableResource =
    fallback.wordmarkResource
''')
    # The existing picker/confirmation and persistent repository remain in place.
    brand=settings/'AppBrandWordmark.kt'
    change(brand,'return Res.drawable.branch_mobile_symbol','return (icon ?: state.selected).wordmarkResource')
    launch=common/'kotlin/com/nuvio/app/LaunchAnimation.kt'
    change(launch,'import com.nuvio.app.features.settings.AppIconOption','''import com.nuvio.app.features.settings.AppIconOption
import com.nuvio.app.features.settings.AppIconRepository
import com.nuvio.app.features.settings.previewResource
import androidx.compose.runtime.remember
import androidx.lifecycle.compose.collectAsStateWithLifecycle''')
    change(launch,'    val finish by rememberUpdatedState(onFinished)','''    val finish by rememberUpdatedState(onFinished)
    val iconState by remember {
        AppIconRepository.ensureLoaded()
        AppIconRepository.state
    }.collectAsStateWithLifecycle()''')
    change(launch,'painterResource(Res.drawable.branch_mobile_symbol)','painterResource(iconState.selected.previewResource)')
    # Keep one enabled launcher component; preserve choice across restarts and upgrade
    # from legacy upstream selections to the new default, never to an unrelated color.
    platform=android/'kotlin/com/nuvio/app/features/settings/AppIconPlatform.android.kt'
    change(platform,'        restoreDefaultIfNeeded(appContext)','''        val selected = AppIconOption.entries.firstOrNull { it.key == loadSelectedIconKey() }
            ?: AppIconOption.ORIGINAL
        if (setLauncherIcon(appContext, selected.platformName)) {
            saveSelectedIconKey(selected.key)
        }''')
    s=platform.read_text()
    start=s.index('    fun currentLauncherIconResource(context: Context): Int {')
    end=s.index('    fun currentLauncherComponent(',start)
    s=s[:start]+'''    fun currentLauncherIconResource(context: Context): Int =
        when (AppIconOption.fromPlatformName(currentIconName(context))) {
'''+''.join(f'            AppIconOption.{enum} -> com.nuvio.app.R.mipmap.branch_icon_{color}\n' for enum,_,_,_,color,_ in BRANCH_LOGOS)+'''        }

'''+s[end:]
    start=s.index('    private fun restoreDefaultIfNeeded(')
    end=s.index('    private fun component(',start)
    s=s[:start]+'''    actual suspend fun activateIcon(name: String?): Boolean {
        val appContext = context ?: return false
        if (!setLauncherIcon(appContext, name)) return false
        saveSelectedIconKey(AppIconOption.fromPlatformName(name).key)
        return true
    }

    private fun setLauncherIcon(context: Context, name: String?): Boolean {
        val selected = launcherComponents.firstOrNull { it.first == name }?.second ?: return false
        val pm = context.packageManager
        val changes = launcherComponents.sortedBy { it.second != selected }.mapNotNull { (_, className) ->
            val component = component(context, className)
            val target = if (className == selected) PackageManager.COMPONENT_ENABLED_STATE_ENABLED
                else PackageManager.COMPONENT_ENABLED_STATE_DISABLED
            if (pm.getComponentEnabledSetting(component) == target) null else component to target
        }
        if (changes.isEmpty()) return true
        return runCatching {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                pm.setComponentEnabledSettings(changes.map { (component, target) ->
                    PackageManager.ComponentEnabledSetting(component, target, PackageManager.DONT_KILL_APP)
                })
            } else {
                val before = changes.associate { (component, _) -> component to pm.getComponentEnabledSetting(component) }
                try {
                    // Enable first, so an interrupted switch never removes the only launcher.
                    changes.forEach { (component, target) ->
                        pm.setComponentEnabledSetting(component, target, PackageManager.DONT_KILL_APP)
                    }
                } catch (failure: Exception) {
                    before.forEach { (component, previous) ->
                        runCatching { pm.setComponentEnabledSetting(component, previous, PackageManager.DONT_KILL_APP) }
                    }
                    throw failure
                }
            }
        }.isSuccess
    }

'''+s[end:]
    platform.write_text(s)
    manifest=m/'androidApp/src/main/AndroidManifest.xml'
    s=manifest.read_text()
    s=s.replace('@mipmap/branch_mobile','@mipmap/branch_icon_mint') # application and all initial launcher entries
    for enum,key,cls,label,color,file in BRANCH_LOGOS:
        if enum in ('RED','CYAN'): continue
        pattern=rf'(<activity\s+android:name="com\.nuvio\.app\.launcher\.{cls}"[\s\S]*?android:icon=")@mipmap/branch_icon_mint(")'
        s,n=re.subn(pattern,rf'\g<1>@mipmap/branch_icon_{color}\g<2>',s)
        assert n==1,cls
    additions=''
    for cls,color in [('AppIconRed','red'),('AppIconCyan','cyan')]:
        additions+=f'''        <activity
            android:name="com.nuvio.app.launcher.{cls}"
            android:configChanges="screenSize|smallestScreenSize|screenLayout|orientation|uiMode"
            android:enabled="false"
            android:exported="true"
            android:icon="@mipmap/branch_icon_{color}"
            android:label="Branch Mobile"
            android:supportsPictureInPicture="true"
            android:theme="@style/Theme.Nuvio.Splash.{color.title()}">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>

'''
    marker='        <service\n            android:name="com.nuvio.app.features.player.PlayerNowPlayingService"'
    assert s.count(marker)==1
    manifest.write_text(s.replace(marker,additions+marker))
    activities=m/'androidApp/src/main/kotlin/com/nuvio/app/launcher/AppIconActivities.kt'
    with activities.open('a') as f:
        f.write('\nclass AppIconRed : MainActivity()\n\nclass AppIconCyan : MainActivity()\n')
    theme=android/'res/values/themes.xml'
    s=theme.read_text()
    for cls,color in [('ArcticBlue','electric_blue'),('Emerald','teal'),('RoseGold','purple_pink'),('Copper','orange'),('Graphite','violet'),('Gold','gold')]:
        regex=rf'(<style name="Theme\.Nuvio\.Splash\.{cls}"[^>]*>\s*<item name="windowSplashScreenAnimatedIcon">)@drawable/branch_splash_logo(</item>)'
        s,n=re.subn(regex,rf'\g<1>@mipmap/branch_icon_{color}\g<2>',s)
        assert n==1,cls
    newstyles=''.join(f'    <style name="Theme.Nuvio.Splash.{color.title()}" parent="@style/Theme.Nuvio.Splash">\n        <item name="windowSplashScreenAnimatedIcon">@mipmap/branch_icon_{color}</item>\n    </style>\n' for color in ('red','cyan'))
    theme.write_text(s.replace('</resources>',newstyles+'</resources>'))
    # Update upstream tests that formerly asserted seven icons and theme-driven wordmarks.
    option_test=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/settings/AppIconOptionTest.kt'
    s=option_test.read_text().replace('app_logo_wordmark_gold','branch_icon_orange').replace('shortlistedCatalogueContainsSevenIcons','branchCatalogueContainsNineIcons').replace('assertEquals(7,','assertEquals(9,').replace('goldThemeUsesGoldWordmark','selectedLogoOverridesTheme')
    option_test.write_text(s)
    host_test=m/'composeApp/src/androidHostTest/kotlin/com/nuvio/app/features/settings/AppIconRepositoryTest.kt'
    change(host_test,'fun selectedIconsRestoreWhenThePlatformReportsOriginal()', 'fun selectedIconsPersistAcrossRepositoryAndPlatformRestart()')
    change(host_test,'            assertTrue(AppIconPlatform.activateIcon(null))\n            assertNull(AppIconPlatform.currentIconName())\n            reloadRepository()', '            reloadRepository()\n            assertEquals(icon.platformName, AppIconPlatform.currentIconName())')
    change(host_test,'        assertTrue(AppIconPlatform.activateIcon(AppIconOption.COPPER.platformName))\n        reloadRepository()', '        assertTrue(AppIconPlatform.activateIcon(AppIconOption.COPPER.platformName))\n        AppIconPlatform.saveSelectedIconKey(AppIconOption.ORIGINAL.key)\n        reloadRepository()')
    change(host_test,'fun invalidSavedIconFallsBackToThePlatform()', 'fun invalidLegacySavedIconMigratesToMintGreen()')
    change(host_test,'        AppIconPlatform.saveSelectedIconKey("unknown")\n        assertTrue(AppIconPlatform.activateIcon(AppIconOption.EMERALD.platformName))\n        AppIconRepository.ensureLoaded()\n        assertEquals(AppIconOption.EMERALD, AppIconRepository.state.value.selected)\n        assertEquals(AppIconOption.EMERALD.key, AppIconPlatform.loadSelectedIconKey())','        assertTrue(AppIconPlatform.activateIcon(AppIconOption.EMERALD.platformName))\n        AppIconPlatform.saveSelectedIconKey("unknown")\n        reloadRepository()\n        assertEquals(AppIconOption.ORIGINAL, AppIconRepository.state.value.selected)\n        assertEquals(AppIconOption.ORIGINAL.key, AppIconPlatform.loadSelectedIconKey())')


def integrate_mobile_video_splash(m, video):
    """Use the supplied silent Branch intro on Android mobile only."""
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    android=m/'composeApp/src/androidMain'
    ios=m/'composeApp/src/iosMain/kotlin/com/nuvio/app'
    raw=android/'res/raw'
    raw.mkdir(parents=True,exist_ok=True)
    assert video.is_file() and video.read_bytes()[4:8]==b'ftyp'
    shutil.copyfile(video,raw/'branch_mobile_splash.mp4')
    launch=common/'LaunchAnimation.kt'
    change(launch,'''    val finish by rememberUpdatedState(onFinished)
    val iconState by remember {''','''    val iconState by remember {''')
    change(launch,'''    LaunchedEffect(Unit) {
        delay(500)
        finish()
    }
    Column(horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Image(painterResource(iconState.selected.previewResource), "Branch",
            modifier = Modifier.size(144.dp))
        Text("BRANCH", style = MaterialTheme.typography.headlineMedium)
        Text("Powered by Branch Giant Engine", style = MaterialTheme.typography.bodySmall)
    }
''','''    BranchLaunchVideo(onFinished = onFinished) {
        Column(horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Image(painterResource(iconState.selected.previewResource), "Branch",
                modifier = Modifier.size(144.dp))
            Text("BRANCH", style = MaterialTheme.typography.headlineMedium)
            Text("Powered by Branch Giant Engine", style = MaterialTheme.typography.bodySmall)
        }
    }
''')
    # The platform abstraction leaves the common startup coordinator and TV untouched.
    (common/'BranchLaunchVideo.kt').write_text('''package com.nuvio.app

import androidx.compose.runtime.Composable

@Composable
internal expect fun BranchLaunchVideo(
    onFinished: () -> Unit,
    fallback: @Composable () -> Unit,
)
''')
    ios.mkdir(parents=True,exist_ok=True)
    (ios/'BranchLaunchVideo.ios.kt').write_text('''package com.nuvio.app

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.rememberUpdatedState
import kotlinx.coroutines.delay

@Composable
internal actual fun BranchLaunchVideo(onFinished: () -> Unit, fallback: @Composable () -> Unit) {
    val finish by rememberUpdatedState(onFinished)
    fallback()
    LaunchedEffect(Unit) {
        delay(500)
        finish()
    }
}
''')
    (android/'kotlin/com/nuvio/app/BranchLaunchVideo.android.kt').write_text('''package com.nuvio.app

import android.content.Context
import android.graphics.SurfaceTexture
import android.media.MediaPlayer
import android.net.Uri
import android.view.Surface
import android.view.TextureView
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.delay

@Composable
internal actual fun BranchLaunchVideo(
    onFinished: () -> Unit,
    fallback: @Composable () -> Unit,
) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val finish by rememberUpdatedState(onFinished)
    var finished by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }
    var firstFrame by remember { mutableStateOf(false) }
    val complete: () -> Unit = {
        if (!finished) {
            finished = true
            finish()
        }
    }
    val controller = remember(context) {
        BranchSplashPlayer(
            context.applicationContext,
            onFirstFrame = { firstFrame = true },
            onComplete = complete,
            onFailure = { failed = true },
        )
    }
    DisposableEffect(lifecycle, controller) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> controller.setResumed(true)
                Lifecycle.Event.ON_PAUSE, Lifecycle.Event.ON_STOP -> controller.setResumed(false)
                else -> Unit
            }
        }
        lifecycle.addObserver(observer)
        controller.setResumed(lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED))
        onDispose {
            lifecycle.removeObserver(observer)
            controller.close()
        }
    }
    // Never allow decoder/resource errors to leave the app stuck on its intro.
    LaunchedEffect(failed) {
        if (failed) {
            controller.close()
            delay(400)
            complete()
        }
    }
    // Independent guard, including a decoder that never calls onPrepared.
    // The original app gate also retains its existing five-second deadline.
    LaunchedEffect(Unit) {
        delay(4900)
        complete()
    }

    BoxWithConstraints(
        modifier = Modifier.fillMaxSize().background(Color.Black),
        contentAlignment = Alignment.Center,
    ) {
        // Preserve the complete 16:9 logo animation in portrait and landscape.
        // No rotation lock, cropping, stretching, network stream or audio.
        val videoWidth = minOf(maxWidth, maxHeight * (16f / 9f))
        if (!firstFrame || failed) {
            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { fallback() }
        }
        if (!failed) {
            AndroidView(
                modifier = Modifier.width(videoWidth).aspectRatio(16f / 9f),
                factory = { viewContext ->
                    TextureView(viewContext).apply {
                        isOpaque = false
                        surfaceTextureListener = controller
                    }
                },
            )
        }
    }
}

private class BranchSplashPlayer(
    private val context: Context,
    private val onFirstFrame: () -> Unit,
    private val onComplete: () -> Unit,
    private val onFailure: () -> Unit,
) : TextureView.SurfaceTextureListener {
    private var player: MediaPlayer? = null
    private var surface: Surface? = null
    private var prepared = false
    private var resumed = false
    private var ended = false
    private var closed = false

    fun setResumed(value: Boolean) {
        resumed = value
        val active = player ?: return
        if (!prepared || ended || closed) return
        runCatching {
            if (value && !active.isPlaying) active.start()
            if (!value && active.isPlaying) active.pause()
        }.onFailure { fail() }
    }

    override fun onSurfaceTextureAvailable(texture: SurfaceTexture, width: Int, height: Int) {
        if (closed || ended) return
        releaseMedia()
        runCatching {
            val output = Surface(texture)
            surface = output
            val media = MediaPlayer()
            player = media
            media.setSurface(output)
            media.setVolume(0f, 0f)
            media.isLooping = false
            media.setOnPreparedListener { ready ->
                if (player === ready && !closed && !ended) {
                    prepared = true
                    setResumed(resumed)
                }
            }
            media.setOnInfoListener { active, what, _ ->
                if (player === active && !closed && what == MediaPlayer.MEDIA_INFO_VIDEO_RENDERING_START) {
                    onFirstFrame()
                }
                false
            }
            media.setOnCompletionListener { active ->
                if (player === active && !closed && !ended) {
                    ended = true
                    onComplete()
                }
            }
            media.setOnErrorListener { active, _, _ ->
                if (player === active && !closed) fail()
                true
            }
            val uri = Uri.parse("android.resource://" + context.packageName + "/" + R.raw.branch_mobile_splash)
            media.setDataSource(context, uri)
            media.prepareAsync()
        }.onFailure { fail() }
    }

    override fun onSurfaceTextureSizeChanged(texture: SurfaceTexture, width: Int, height: Int) = Unit
    override fun onSurfaceTextureUpdated(texture: SurfaceTexture) = Unit
    override fun onSurfaceTextureDestroyed(texture: SurfaceTexture): Boolean {
        releaseMedia()
        return true
    }

    private fun fail() {
        if (closed || ended) return
        ended = true
        releaseMedia()
        onFailure()
    }

    private fun releaseMedia() {
        prepared = false
        val active = player
        player = null
        runCatching { active?.release() }
        runCatching { surface?.release() }
        surface = null
    }

    fun close() {
        closed = true
        releaseMedia()
    }
}
''')


def integrate_supabase_config(m, b, copy_fn):
    """Configure the public Nuvio Cloud auth backend and publishable key without breaking overrides."""
    official = b/'gradle/official-nuvio-client.properties'
    assert official.is_file(), official
    parsed = {}
    for line in official.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        parsed[k.strip()] = v.strip()
    official_url = parsed.get('NUVIO_SUPABASE_URL', '').rstrip('/')
    official_key = parsed.get('NUVIO_SUPABASE_ANON_KEY', '')
    assert official_url == 'https://api.nuvio.tv', official_url
    assert official_key.startswith('sb_publishable_') and 'sb_secret_' not in official_key
    copy_fn(official, m/'gradle/official-nuvio-client.properties')

    gradle = m/'composeApp/build.gradle.kts'
    change(gradle, r'''                |object SupabaseConfig {
                |    const val URL = "${supabaseUrl.get()}"
                |    const val ANON_KEY = "${supabaseAnonKey.get()}"
                |    const val FALLBACK_URL = "${supabaseFallbackUrl.get()}"
                |}''', r'''                |object SupabaseConfig {
                |    const val URL = "${supabaseUrl.get().replace("\\", "\\\\").replace("\"", "\\\"").replace("$", "\\$")}"
                |    const val ANON_KEY = "${supabaseAnonKey.get().replace("\\", "\\\\").replace("\"", "\\\"").replace("$", "\\$")}"
                |    const val FALLBACK_URL = "${supabaseFallbackUrl.get().replace("\\", "\\\\").replace("\"", "\\\"").replace("$", "\\$")}"
                |}''')
    change(gradle, '''val generateRuntimeConfigs = tasks.register<GenerateRuntimeConfigsTask>("generateRuntimeConfigs") {
    outputDir.set(generatedRuntimeConfigDir)
    localPropertiesFile.set(rootProject.layout.projectDirectory.file("local.properties"))
    appVersionName.set(releaseAppVersionName)
    appVersionCode.set(releaseAppVersionCode)
    supabaseUrl.set(runtimeConfigValue("NUVIO_SUPABASE_URL"))
    supabaseAnonKey.set(runtimeConfigValue("NUVIO_SUPABASE_ANON_KEY"))
    supabaseFallbackUrl.set(runtimeConfigValue("NUVIO_SUPABASE_FALLBACK_URL"))''', '''val officialBackendProperties = Properties().apply {
    val file = rootProject.file("gradle/official-nuvio-client.properties")
    require(file.isFile) { "Missing ${file.path}" }
    file.inputStream().use(::load)
}

fun backendLayerValue(properties: Properties, name: String): String =
    listOf("NUVIO_$name", name).firstNotNullOfOrNull { spelling ->
        properties.getProperty(spelling)?.trim()
            ?.takeIf { it.isNotBlank() && !it.startsWith("your_supabase_") }
    }.orEmpty()

fun resolveSupabaseBackendPair(local: Properties, official: Properties): Pair<String, String> {
    val officialUrl = backendLayerValue(official, "SUPABASE_URL").trimEnd('/')
    val officialKey = backendLayerValue(official, "SUPABASE_ANON_KEY")
    require(officialUrl == "https://api.nuvio.tv" && officialKey.startsWith("sb_publishable_")) {
        "Invalid public Nuvio Cloud client defaults"
    }
    val environment = Properties().apply {
        for (name in listOf("SUPABASE_URL", "SUPABASE_ANON_KEY")) {
            for (spelling in listOf("NUVIO_$name", name)) {
                providers.environmentVariable(spelling).orNull?.let { setProperty(spelling, it) }
            }
        }
    }
    val layer = listOf(local, environment).firstOrNull {
        backendLayerValue(it, "SUPABASE_URL").isNotBlank() ||
            backendLayerValue(it, "SUPABASE_ANON_KEY").isNotBlank()
    } ?: return officialUrl to officialKey
    val rawUrl = backendLayerValue(layer, "SUPABASE_URL").trimEnd('/')
    val rawKey = backendLayerValue(layer, "SUPABASE_ANON_KEY")
    val url = rawUrl.ifBlank { if (rawKey == officialKey) officialUrl else "" }
    val key = rawKey.ifBlank { if (url == officialUrl) officialKey else "" }
    require(url.isNotBlank() && key.isNotBlank()) {
        "Set NUVIO_SUPABASE_URL and NUVIO_SUPABASE_ANON_KEY together for a custom backend."
    }
    require(!key.startsWith("sb_secret_") && (key != officialKey || url == officialUrl)) {
        "Use the backend's own public client key, never a secret or another backend's key."
    }
    return url to key
}

fun resolveSupabaseFallbackUrl(local: Properties, official: Properties): String {
    val environment = Properties().apply {
        for (spelling in listOf("NUVIO_SUPABASE_FALLBACK_URL", "SUPABASE_FALLBACK_URL")) {
            providers.environmentVariable(spelling).orNull?.let { setProperty(spelling, it) }
        }
    }
    return listOf(local, environment, official)
        .firstNotNullOfOrNull { layer ->
            backendLayerValue(layer, "SUPABASE_FALLBACK_URL").trimEnd('/').takeIf { it.isNotBlank() }
        }.orEmpty()
}

val resolvedSupabaseBackend = resolveSupabaseBackendPair(runtimeLocalProperties, officialBackendProperties)
val resolvedSupabaseFallbackUrl = resolveSupabaseFallbackUrl(runtimeLocalProperties, officialBackendProperties)

val generateRuntimeConfigs = tasks.register<GenerateRuntimeConfigsTask>("generateRuntimeConfigs") {
    outputDir.set(generatedRuntimeConfigDir)
    localPropertiesFile.set(rootProject.layout.projectDirectory.file("local.properties"))
    appVersionName.set(releaseAppVersionName)
    appVersionCode.set(releaseAppVersionCode)
    supabaseUrl.set(resolvedSupabaseBackend.first)
    supabaseAnonKey.set(resolvedSupabaseBackend.second)
    supabaseFallbackUrl.set(resolvedSupabaseFallbackUrl)''')


def integrate_genesis_scheduler(m):
    """Install the mobile-only first Genesis module over the existing real stream execution paths."""
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app/features/streams'
    scheduler=common/'BranchGenesisScheduler.kt'
    assert not scheduler.exists()
    scheduler.write_text('''package com.nuvio.app.features.streams

import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withTimeoutOrNull

/** Shared provider admission control. Existing sessions own result caching and cancellation.
 * No independent background service, credentials, or network client is introduced.
 */
internal class GenesisProviderScheduler(maxConcurrent: Int) {
    private val permits = Semaphore(maxConcurrent)
    suspend fun <T> execute(block: suspend () -> T): T = permits.withPermit { block() }
}

internal object BranchGenesisScheduler {
    // Shared across current, next-episode and player source searches.
    private val providers = GenesisProviderScheduler(maxConcurrent = 6)
    suspend fun <T : Any> execute(
        failure: (String) -> T,
        timeoutMs: Long = 30_000L,
        block: suspend () -> T,
    ): T = providers.execute {
        // Queue time and plugin pause time do not spend the execution budget.
        try {
            withTimeoutOrNull(timeoutMs) { block() } ?: failure("Source timed out")
        } catch (error: Exception) {
            currentCoroutineContext().ensureActive()
            failure("Source unavailable")
        }
    }
}
''',encoding='utf-8')
    sessions=common/'StreamSearchSessions.kt'
    change(sessions,'            val url = buildAddonResourceUrl(','''            val result = BranchGenesisScheduler.execute(
                failure = { reason ->
                    AddonStreamGroup(addon.addonName, addon.addonId, emptyList(), isLoading = false, error = reason)
                },
            ) {
            val url = buildAddonResourceUrl(''')
    change(sessions,'            log.d { "Fetching streams from: $url" }','            log.d { "Fetching streams from enabled add-on" }')
    change(sessions,'            onCompletion(StreamLoadCompletion.Addon(group.withDebridAvailability()))','''            group.withDebridAvailability()
            }
            onCompletion(StreamLoadCompletion.Addon(result))''')
    change(sessions,'        launch { onCompletion(StreamLoadCompletion.Addon(source.load())) }','''        launch {
            val result = BranchGenesisScheduler.execute(
                failure = { reason -> source.loadingGroup().copy(isLoading = false, error = reason) },
            ) { source.load() }
            onCompletion(StreamLoadCompletion.Addon(result))
        }''')
    change(sessions,'                    PluginRepository.executeScraper(','''                    BranchGenesisScheduler.execute(
                        failure = { reason ->
                            StreamLoadCompletion.PluginScraper(
                                addonId = providerGroup.addonId, streams = emptyList(), error = reason,
                            )
                        },
                    ) {
                    PluginRepository.executeScraper(''')
    change(sessions,'                    )\n                }\n                onCompletion(completion)','''                    )
                    }
                }
                onCompletion(completion)''')
    change(sessions,'        launch { source.search().collect { group -> onCompletion(StreamLoadCompletion.Addon(group)) } }','''        launch {
            var latest = source.loadingGroup()
            val failure = BranchGenesisScheduler.execute<String>(
                failure = { it }, timeoutMs = 60_000L,
            ) {
                source.search().collect { group ->
                    latest = group
                    onCompletion(StreamLoadCompletion.Addon(group))
                }
                ""
            }
            if (failure.isNotEmpty()) {
                onCompletion(StreamLoadCompletion.Addon(latest.copy(isLoading = false, error = failure)))
            }
        }''')
    change(sessions,'            val reusable = hasResults && !session.abandoned','''            val failed = session.progress.value.completions.any { result ->
                when (result) {
                    is StreamLoadCompletion.Addon -> result.group.error != null
                    is StreamLoadCompletion.PluginScraper -> result.error != null
                }
            }
            val reusable = hasResults && !session.abandoned && !failed''')
    change(common/'StreamsRepository.kt', '            activeRequestKey == requestKey &&',
           '''            currentState.groups.none { it.error != null } &&
            activeRequestKey == requestKey &&''')
    # A previous provider remains available for resume/ranking, but does not hide
    # other sources when opening the existing Stream Selection screen.
    screen=common/'StreamsScreen.kt'
    change(screen,'    var preferredFilterApplied by remember(videoId) { mutableStateOf(false) }\n','')
    change(screen,'''    val storedProgress = if (startFromBeginning) {
        null
    } else {
        episodeProgress
    }
''','')
    change(screen,'''        StreamsRepository.load(
            type = type,''','''        StreamsRepository.selectFilter(null)
        StreamsRepository.load(
            type = type,''')
    change(screen,'''    LaunchedEffect(uiState.groups, storedProgress?.providerAddonId, preferredFilterApplied) {
        if (preferredFilterApplied) return@LaunchedEffect
        val preferredAddonId = storedProgress?.providerAddonId ?: return@LaunchedEffect
        if (uiState.groups.any { it.addonId == preferredAddonId }) {
            StreamsRepository.selectFilter(preferredAddonId)
            preferredFilterApplied = true
        }
    }

''','')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/streams'
    tests.mkdir(parents=True,exist_ok=True)
    (tests/'GenesisProviderSchedulerTest.kt').write_text('''package com.nuvio.app.features.streams

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

@OptIn(ExperimentalCoroutinesApi::class)
class GenesisProviderSchedulerTest {
    @Test fun isolatesTimeoutAndFailure() = runTest {
        val timeout = BranchGenesisScheduler.execute<String>({ it }, 10L) { awaitCancellation() }
        assertEquals("Source timed out", timeout)
        val failed = BranchGenesisScheduler.execute<String>({ it }) { error("private URL") }
        assertEquals("Source unavailable", failed)
        assertEquals("ok", BranchGenesisScheduler.execute({ it }) { "ok" })
    }

    @Test fun parentCancellationDoesNotPublishFailure() = runTest {
        var failed = false
        val work = launch {
            BranchGenesisScheduler.execute<String>({ failed = true; it }) { awaitCancellation() }
        }
        runCurrent()
        work.cancelAndJoin()
        assertEquals(false, failed)
    }

    @Test fun boundsAndCompletesAllQueuedJobs() = runTest {
        val scheduler = GenesisProviderScheduler(2)
        val release = CompletableDeferred<Unit>()
        var active = 0
        var peak = 0
        var finished = 0
        val jobs = List(8) {
            launch {
                scheduler.execute {
                    active++
                    peak = maxOf(peak, active)
                    try { release.await(); finished++ } finally { active-- }
                }
            }
        }
        runCurrent()
        assertEquals(2, active)
        release.complete(Unit)
        jobs.forEach { it.join() }
        assertEquals(2, peak)
        assertEquals(8, finished)
        assertEquals(0, active)
    }

    @Test fun releasesPermitAfterCancellationAndFailure() = runTest {
        val scheduler = GenesisProviderScheduler(1)
        val started = CompletableDeferred<Unit>()
        val holding = launch {
            scheduler.execute { started.complete(Unit); awaitCancellation() }
        }
        started.await()
        holding.cancelAndJoin()
        assertFailsWith<IllegalStateException> { scheduler.execute { error("test") } }
        assertEquals(7, scheduler.execute { 7 })
    }
}
''',encoding='utf-8')

def integrate_genesis_sources(m):
    root=m/'composeApp/src/commonMain/kotlin/com/nuvio/app/features/streams'
    repo=root/'StreamsRepository.kt'
    screen=root/'StreamsScreen.kt'
    change(root/'StreamModels.kt','    val smartAutoPlaySearch: SmartAutoPlaySearch? = null,',
           '''    val smartAutoPlaySearch: SmartAutoPlaySearch? = null,
    val branchOrigins: Map<String, String> = emptyMap(),''')
    (root/'BranchGenesisSources.kt').write_text('''package com.nuvio.app.features.streams

internal object BranchGenesisSources {
    private val publicTitle = Regex("tt[0-9]+(:[0-9]+:[0-9]+)?")
    fun expandEmbedded(id: String, nativeServer: Boolean) = !nativeServer && publicTitle.matches(id)

    fun addonOrigin(url: String) =
        if (url.startsWith("https://branch-local.invalid/")) "Branch" else "Stremio"

    private fun origin(state: StreamsUiState, group: AddonStreamGroup) =
        state.branchOrigins[group.addonId] ?: when {
            group.isLocalDownload -> "Downloads"
            group.addonId == "embedded" -> "Embedded"
            else -> "Other"
        }

    fun sourceLabel(stream: StreamItem): String =
        stream.sourceName?.trim()?.takeIf { it.isNotEmpty() } ?: stream.addonName

    fun sourceNames(state: StreamsUiState): List<String> =
        state.allStreams.map(::sourceLabel).distinct().sorted()

    fun bySource(state: StreamsUiState, label: String?): StreamsUiState {
        if (label == null) return state
        val groups = state.groups.map { group ->
            group.copy(streams = group.streams.filter { sourceLabel(it) == label })
        }
        return state.copy(groups = groups)
    }

    fun counts(state: StreamsUiState): Map<String, Int> {
        val result = linkedMapOf<String, Int>()
        for (group in state.groups) {
            val key = origin(state, group)
            result[key] = (result[key] ?: 0) + group.streams.size
        }
        return result
    }

    fun summary(state: StreamsUiState): String =
        counts(state).entries.filter { it.value > 0 }.joinToString(" · ") { "${it.key}: ${it.value}" }

    fun select(state: StreamsUiState, app: String?): StreamsUiState {
        if (app == null) return state
        val subset = state.groups.filter { origin(state, it) == app }
        return state.copy(
            groups = subset,
            activeAddonIds = subset.mapTo(mutableSetOf()) { it.addonId },
            isAnyLoading = subset.any { it.isLoading },
            selectedFilter = state.selectedFilter?.takeIf { id ->
                subset.chipGroups().any { it.addonId == id }
            },
        )
    }
}
''',encoding='utf-8')
    change(repo,'    private var activeRequestKey: String? = null',
           '''    private var activeRequestKey: String? = null
    private var activeSources: Pair<List<*>, PluginsUiState>? = null''')
    key, = [line for line in repo.read_text().splitlines() if line.startswith('        val requestKey = ')]
    change(repo,key,'''        val profileAtLoad = ProfileRepository.activeProfileId
        val addonSnapshot = AddonRepository.uiState.value.addons
        val sources = addonSnapshot to pluginUiState
        val requestKey = "$profileAtLoad::$requestToken::$parentMetaId"''')
    change(repo,'            activeRequestKey == requestKey &&',
           '            activeRequestKey == requestKey && activeSources == sources &&')
    change(repo,'        activeRequestKey = requestKey',
           '''        val refreshSources = forceRefresh || (activeSources != null && activeSources != sources)
        activeSources = sources
        activeRequestKey = requestKey''')
    change(repo,'        val embeddedStreams = MetaDetailsRepository.findEmbeddedStreams(videoId)',
           '''        var embeddedGroup: AddonStreamGroup? = null
        val embeddedStreams = MetaDetailsRepository.findEmbeddedStreams(videoId)''')
    s=repo.read_text()
    start=s.index('            val finalGroups = listOfNotNull(downloadedGroup, cloudGroup, presentedGroup)')
    old=s[start:s.index('\n        }\n\n        val isNativeServerRequest',start)]
    change(repo,old,'''            if (!BranchGenesisSources.expandEmbedded(videoId, ServerStreams.isNativeRequest(videoId))) {
''' + '\n'.join('    '+line for line in old.splitlines()) + '''
            }
            embeddedGroup = presentedGroup''')
    change(repo,'else AddonRepository.uiState.value.addons.enabledAddons()', 'else addonSnapshot.enabledAddons()')
    change(repo,'val localGroups = listOfNotNull(downloadedGroup, cloudGroup)',
           'val localGroups = listOfNotNull(downloadedGroup, cloudGroup, embeddedGroup)')
    change(repo,'val initialGroups = listOfNotNull(downloadedGroup, cloudGroup) + placeholderGroups',
           '''val initialGroups = listOfNotNull(downloadedGroup, cloudGroup, embeddedGroup) + placeholderGroups
        val origins = buildMap<String, String> {
            streamAddons.forEach { put(it.addonId, BranchGenesisSources.addonOrigin(it.manifestUrl)) }
            pluginProviderGroups.forEach { put(it.addonId, "Nuvio") }
            serverSources.forEach { put(it.addonId, "Servers") }
            usenetSource?.let { put(it.addonId, "Usenet") }
            cloudGroup?.let { put(it.addonId, "Cloud") }
        }''')
    change(repo,'            groups = initialGroups,','            groups = initialGroups,\n            branchOrigins = origins,')
    change(repo,'''                profileId = ProfileRepository.activeProfileId,
                targets = searchTargets,
                forceRefresh = forceRefresh,''','''                profileId = profileAtLoad,
                targets = searchTargets,
                forceRefresh = refreshSources,''')
    change(repo,'    fun clear() {','    fun clear() {\n        activeSources = null')
    change(screen,'                    ProviderFilterRow(\n                        groups = uiState.groups,',
           '''                    var chosenApp by remember(uiState.requestToken) { mutableStateOf<String?>(null) }
                    val counts = remember(uiState.groups, uiState.branchOrigins) {
                        BranchGenesisSources.counts(uiState)
                    }
                    val activeApp = chosenApp?.takeIf { it in counts }
                    val scoped = remember(uiState, activeApp) { BranchGenesisSources.select(uiState, activeApp) }
                    if (counts.isNotEmpty()) {
                        androidx.compose.foundation.lazy.LazyRow(
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            val apps = listOf<String?>(null) + counts.keys
                            items(count = apps.size) { index ->
                                val app = apps[index]
                                val number = if (app == null) counts.values.sum() else counts[app] ?: 0
                                androidx.compose.material3.FilterChip(
                                    selected = activeApp == app,
                                    onClick = {
                                        StreamsRepository.selectFilter(null)
                                        chosenApp = app
                                    },
                                    label = { Text((app ?: "All Apps") + " · " + number) },
                                )
                            }
                            if (activeApp != null || scoped.selectedFilter != null) {
                                item {
                                    androidx.compose.material3.AssistChip(
                                        onClick = {
                                            StreamsRepository.selectFilter(null)
                                            chosenApp = null
                                        },
                                        label = { Text("Reset") },
                                    )
                                }
                            }
                        }
                    }
                    ProviderFilterRow(
                        groups = scoped.groups,''')
    change(screen,'                        selectedFilter = uiState.selectedFilter,',
           '                        selectedFilter = scoped.selectedFilter,')
    change(screen,'                    val smartSettings by SmartStreamSettingsRepository.state.collectAsStateWithLifecycle()',
           '''                    var chosenSource by remember(uiState.requestToken, activeApp, scoped.selectedFilter) {
                        mutableStateOf<String?>(null)
                    }
                    val sourceNames = remember(scoped.groups, scoped.selectedFilter) {
                        BranchGenesisSources.sourceNames(scoped)
                    }
                    val selectedSource = chosenSource?.takeIf { it in sourceNames }
                    if (sourceNames.size > 1) {
                        androidx.compose.foundation.lazy.LazyRow(
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            items(count = sourceNames.size + 1) { index ->
                                val name = sourceNames.getOrNull(index - 1)
                                androidx.compose.material3.FilterChip(
                                    selected = selectedSource == name,
                                    onClick = { chosenSource = name },
                                    label = { Text(name ?: "All sources", maxLines = 1) },
                                )
                            }
                        }
                    }
                    val selectedSources = remember(scoped, selectedSource) {
                        BranchGenesisSources.bySource(scoped, selectedSource)
                    }
                    val smartSettings by SmartStreamSettingsRepository.state.collectAsStateWithLifecycle()''')
    # Show provenance only inside the mobile picker. Other StreamCard callers retain their layout.
    card=root/'StreamCard.kt'
    change(card,'        Column(modifier = Modifier.weight(1f)) {','''        Column(modifier = Modifier.weight(1f)) {
            val origins = LocalBranchOrigins.current
            if (origins != null) {
                val path = listOfNotNull(origins[stream.addonId], stream.addonName, stream.sourceName)
                    .map { it.trim() }
                    .filter { it.isNotBlank() && !it.contains("://") && !it.contains('?') }
                    .distinctBy { it.lowercase() }
                    .joinToString(" › ")
                if (path.isNotEmpty()) {
                    Text(
                        text = path,
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.primary,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }''')
    with card.open('a',encoding='utf-8') as out:
        out.write('''

internal val LocalBranchOrigins =
    androidx.compose.runtime.compositionLocalOf<Map<String, String>?> { null }
''')
    s=screen.read_text(encoding='utf-8')
    start=s.index('                    StreamList(\n                        uiState = smartStreams')
    end=s.index('\n                    )',start)+len('\n                    )')
    block=s[start:end]
    change(screen,block,'''                    androidx.compose.runtime.CompositionLocalProvider(
                        LocalBranchOrigins provides selectedSources.branchOrigins,
                    ) {
'''+'\n'.join('    '+line for line in block.splitlines())+'\n                    }')
    for prefix in ('listState = ', 'val listUiState = '):
        change(screen,prefix+'rememberStreamSearchResult(uiState, searchQuery, showSearchField)',
               prefix+'rememberStreamSearchResult(selectedSources, searchQuery, showSearchField)')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/streams'
    (tests/'BranchGenesisSourcesTest.kt').write_text('''package com.nuvio.app.features.streams

import kotlin.test.*

class BranchGenesisSourcesTest {
    @Test fun siteChoicesWorkWithAllAppsAndWithProviderFilters() {
        val a = StreamItem(addonId = "a", addonName = "Plugin A", sourceName = "Site A")
        val b = StreamItem(addonId = "b", addonName = "Plugin B", sourceName = "Site B")
        val state = StreamsUiState(
            groups = listOf(AddonStreamGroup("Plugin A", "a", listOf(a)), AddonStreamGroup("Plugin B", "b", listOf(b))),
            branchOrigins = mapOf("a" to "Nuvio", "b" to "Stremio"),
        )
        assertEquals(listOf("Site A", "Site B"), BranchGenesisSources.sourceNames(state))
        assertEquals(listOf("Site A"), BranchGenesisSources.sourceNames(state.copy(selectedFilter = "a")))
        assertEquals(listOf("Site B"), BranchGenesisSources.sourceNames(BranchGenesisSources.select(state, "Stremio")))
        assertEquals(listOf(b), BranchGenesisSources.bySource(state, "Site B").allStreams)
    }

    @Test fun serverSelectionKeepsProviderAndOriginalStreams() {
        val first = StreamItem(addonId = "a", addonName = "Plugin", sourceName = "Server A")
        val second = first.copy(sourceName = "Server B")
        val state = StreamsUiState(groups = listOf(AddonStreamGroup("Plugin", "a", listOf(first, second))))
        assertEquals(listOf(second), BranchGenesisSources.bySource(state, "Server B").allStreams)
        assertSame(state, BranchGenesisSources.bySource(state, null))
        assertEquals(2, state.allStreams.size)
    }

    @Test fun publicTitlesOnly() {
        assertTrue(BranchGenesisSources.expandEmbedded("tt0123456:1:3", false))
        assertFalse(BranchGenesisSources.expandEmbedded("tt0123456", true))
        assertFalse(BranchGenesisSources.expandEmbedded("private:server:123", false))
    }

    @Test fun filterByOriginWithoutLosingTheOriginalGroups() {
        val state = StreamsUiState(
            groups = listOf(
                AddonStreamGroup("Same", "one", emptyList(), isLoading = true),
                AddonStreamGroup("Same", "two", emptyList()),
            ),
            selectedFilter = "one",
            branchOrigins = mapOf("one" to "Branch", "two" to "Stremio"),
        )
        val subset = BranchGenesisSources.select(state, "Stremio")
        assertEquals(listOf("two"), subset.groups.map { it.addonId })
        assertNull(subset.selectedFilter)
        assertFalse(subset.isAnyLoading)
        assertEquals(2, BranchGenesisSources.counts(state).size)
        assertSame(state, BranchGenesisSources.select(state, null))
    }
}
''',encoding='utf-8')

    # Rejoin the shared search when returning from playback with unfinished groups.
    change(repo, '    fun cancelLoading() {', '''    fun cancelLoading() {
        if (_uiState.value.isAnyLoading) activeRequestKey = null''')
    # Reject stale source completions after a switch.
    change(repo,'            ).collect { completion ->','''            ).collect { completion ->
                if (profileAtLoad != ProfileRepository.activeProfileId || kotlin.coroutines.coroutineContext[kotlinx.coroutines.Job]?.isActive == false) return@collect''')

def integrate_genesis_media(m):
    features=m/'composeApp/src/commonMain/kotlin/com/nuvio/app/features'
    tracks=features/'player/PlayerTrackSelection.kt'
    ranking=features/'streams/SmartStreamRanking.kt'
    (features/'streams/BranchGenesisMedia.kt').write_text('''package com.nuvio.app.features.streams

import com.nuvio.app.features.player.PlayerSettingsRepository
import com.nuvio.app.features.player.preferredSubtitleTargetsForSettings

/** Reads only declared track metadata. No probing, cross-release attachment or URL rewriting. */
internal object BranchGenesisMedia {
    fun language(value: String): String {
        val tag = value.trim().lowercase().replace('_', '-')
        return when (tag.substringBefore('-')) {
            "hi", "hin", "hindi", "हिंदी", "हिन्दी" -> "hi"
            "mr", "mar", "marathi", "मराठी" -> "mr"
            "en", "eng", "english" -> "en"
            else -> tag
        }
    }

    fun subtitleTargets(): List<String> =
        preferredSubtitleTargetsForSettings(PlayerSettingsRepository.uiState.value)
            .map(::language).filter { it.isNotBlank() }.distinct()

    fun subtitleBonus(stream: StreamItem, wanted: List<String>): Double {
        if (wanted.isEmpty() || stream.externalSubtitles.isEmpty()) return 0.0
        for ((index, code) in wanted.withIndex()) {
            if (stream.externalSubtitles.any { it.url.isNotBlank() && language(it.language) == code }) {
                return if (index == 0) 2.0 else 1.0
            }
        }
        return 0.0
    }

    // Restrict automatic picks only if an eligible alternative exists. Keep manual options visible.
    fun <T> forDevice(items: List<T>, target: SmartTarget, lines: (T) -> Int?): List<T> {
        val limit = target.explicitLimit ?: if (target.saveData) target.lines else return items
        return items.filter { item -> lines(item)?.let { it <= limit } == true }.ifEmpty { items }
    }
}
''',encoding='utf-8')
    # Data Saver must cap automatic quality even when a 4K maximum is configured.
    change(ranking,'        val lines = when (settings.resolutionLimit) {','        val requestedLines = when (settings.resolutionLimit) {')
    change(ranking,'                if (saveData) min(aim, 1080) else aim','                aim')
    change(ranking,'        val explicitLimit = if (settings.resolutionLimit == SmartResolutionLimit.P1080) 1080 else null',
           '''        val lines = if (saveData) min(requestedLines, 1080) else requestedLines
        val explicitLimit = if (settings.resolutionLimit == SmartResolutionLimit.P1080) 1080 else null''')
    change(ranking,'    val languages: List<String> = emptyList(),',
           '    val languages: List<String> = emptyList(),\n    val subtitleTargets: List<String> = emptyList(),')
    change(ranking,'            languages = runCatching { SmartLanguageReader.preferredLanguages() }.getOrDefault(emptyList()),',
           '''            languages = runCatching { SmartLanguageReader.preferredLanguages() }.getOrDefault(emptyList()),
            subtitleTargets = BranchGenesisMedia.subtitleTargets(),''')
    change(ranking,'''        val primary = preferred.firstOrNull() ?: return 0.0
        val secondary = preferred.drop(1).toSet()
        val codes = if (primary == "en" && languages.codes.isEmpty() && !languages.multiAudio) setOf("en") else languages.codes''',
           '''        val primary = preferred.firstOrNull()?.let(BranchGenesisMedia::language) ?: return 0.0
        val secondary = preferred.drop(1).map(BranchGenesisMedia::language).toSet()
        val codes = languages.codes.map(BranchGenesisMedia::language).toSet()''')
    change(ranking,'        preferred.firstOrNull { it in languages.codes }',
           '''        preferred.firstOrNull { pref ->
            languages.codes.any { BranchGenesisMedia.language(it) == BranchGenesisMedia.language(pref) }
        }''')
    for suffix in (' + bingeBonus', ''):
        change(ranking,'score(info, device, target, runtimeSeconds)'+suffix+', index)',
               'score(info, device, target, runtimeSeconds) + BranchGenesisMedia.subtitleBonus(stream, target.subtitleTargets)'+suffix+', index)')
    change(ranking,'            .let { all -> all.filter { it.info.instant != SmartInstant.NO }.ifEmpty { all } }',
           '''            .let { all -> all.filter { it.info.instant != SmartInstant.NO }.ifEmpty { all } }
            .let { candidates ->
                val preferred = BranchGenesisMedia.forDevice(candidates, target) { it.info.resolution?.lines }
                if (preferred.size == candidates.size) candidates else {
                    val preferredIndexes = preferred.mapTo(mutableSetOf()) { it.index }
                    preferred + candidates.filterNot { it.index in preferredIndexes }
                }
            }''')
    change(ranking,'        val best = playable.minWithOrNull(bestMatchOrder)?.let {',
           '''        val picks = BranchGenesisMedia.forDevice(playable, target) { it.info.resolution?.lines }
        val best = picks.minWithOrNull(bestMatchOrder)?.let {''')
    change(tracks,'            subtitle.id == id && (','''            subtitle.id == id &&
                (preference.subtitleLanguage.isNullOrBlank() ||
                    addonSubtitleMatchesLanguage(subtitle, preference.subtitleLanguage.orEmpty())) && (''')
    # IDs can be reused for a different language or subtitle type on another server.
    change(tracks,'    val languageCandidates = tracks.filter { languageMatchesPreference(it.language, targetLanguage) }',
           '''    val languageCandidates = tracks.filter {
        languageMatchesPreference(it.language, targetLanguage) ||
            (it.language.isNullOrBlank() || it.language.equals("und", true)) &&
                audioTrackMatchesLanguage(it, targetLanguage)
    }''')
    change(tracks,'        tracks.firstOrNull { it.id == trackId }?.let { return it.index }',
           '''        tracks.firstOrNull { track ->
            track.id == trackId &&
                (preference.subtitleIsForced == null || preference.subtitleIsForced == track.isForced) &&
                (preference.subtitleLanguage.isNullOrBlank() ||
                    subtitleTrackMatchesLanguage(track, preference.subtitleLanguage.orEmpty()))
        }?.let { return it.index }''')
    change(tracks,'''    val forcedFiltered = if (preference.subtitleIsForced == true) {
        languageCandidates.filter { index -> tracks[index].isForced }
    } else {
        languageCandidates
    }''','''    val forcedFiltered = languageCandidates.filter { index ->
        preference.subtitleIsForced == null || tracks[index].isForced == preference.subtitleIsForced
    }''')
    change(tracks,'''        val forcedNameMatches = if (preference.subtitleIsForced == true) {
            nameMatches.filter { it.isForced }
        } else {
            nameMatches
        }''','''        val forcedNameMatches = nameMatches.filter {
            (preference.subtitleIsForced == null || it.isForced == preference.subtitleIsForced) &&
                (preference.subtitleLanguage.isNullOrBlank() ||
                    subtitleTrackMatchesLanguage(it, preference.subtitleLanguage.orEmpty()))
        }''')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/streams'
    (tests/'BranchGenesisMediaTest.kt').write_text('''package com.nuvio.app.features.streams

import kotlin.test.Test
import kotlin.test.assertEquals

class BranchGenesisMediaTest {
    @Test fun matchingTracksOnly() {
        val stream = StreamItem(addonName = "A", addonId = "1", externalSubtitles = listOf(
            StreamSubtitle("", "en"), StreamSubtitle("https://example.invalid/sub", "mar"),
        ))
        assertEquals("hi", BranchGenesisMedia.language("hi_IN"))
        assertEquals("mr", BranchGenesisMedia.language("मराठी"))
        assertEquals("en", BranchGenesisMedia.language("eng"))
        assertEquals(2.0, BranchGenesisMedia.subtitleBonus(stream, listOf("mr")))
        assertEquals(1.0, BranchGenesisMedia.subtitleBonus(stream, listOf("en", "mr")))
        assertEquals(0.0, BranchGenesisMedia.subtitleBonus(stream, emptyList()))
        assertEquals(0.0, BranchGenesisMedia.subtitleBonus(stream, listOf("en")))
    }

    @Test fun dataSaverCapsAutomatic4kButWifiKeeps4k() {
        val device = SmartDeviceProfile(
            screen = SmartScreenInfo(
                longSidePx = 3840, shortSidePx = 2160, hdrFormats = emptySet(),
                hevcHardware = true, av1Hardware = true, decodes4k = true,
                externalDisplay = false, isTablet = false,
            ),
            onWifi = false, memoryMb = 7680,
        )
        val settings = SmartStreamSettings(resolutionLimit = SmartResolutionLimit.P4K, mobileData = SmartMobileData.SAVE_DATA)
        val cellular = SmartStreamRanking.target(device, settings)
        val wifi = SmartStreamRanking.target(device.copy(onWifi = true), settings)
        assertEquals(1080, cellular.lines)
        assertEquals(2160, wifi.lines)
        assertEquals(listOf(720, 1080), BranchGenesisMedia.forDevice(listOf(2160, 720, 1080), cellular) { it })
        assertEquals(listOf(2160, 720, 1080), BranchGenesisMedia.forDevice(listOf(2160, 720, 1080), wifi) { it })
    }

    @Test fun fallbackAndManualChoices() {
        val target = SmartTarget(1080, null, 2.5, 6.0, true)
        val all = listOf<Int?>(2160, 720, null, 1080)
        assertEquals(listOf<Int?>(720, 1080), BranchGenesisMedia.forDevice(all, target) { it })
        assertEquals(all, BranchGenesisMedia.forDevice(all, target.copy(saveData = false)) { it })
        val high = listOf(2160)
        assertEquals(high, BranchGenesisMedia.forDevice(high, target) { it })
    }
}
''',encoding='utf-8')


def integrate_genesis_origins(m):
    # Reuse the format already validated by the installer. Never infer support from a plugin name.
    host=m/'branchEngine/src/main/java/com/nuvio/tv/core/universal/BranchMobileHost.kt'
    android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'
    runtime=android/'core/network/BranchMobileRuntime.kt'
    change(host,'    fun runtimeCapabilities() = engine.runtimeCapabilities()','''    /** Display format from the canonical local route or the persisted signed provider.
     * This does not authorize execution or fetch a manifest.
     */
    fun installedFormat(profile: Int, base: String): String? {
        if (profile <= 0) return null
        BranchUniversalCore.baseIdentity(base)?.first?.let { return it.key }
        val provider = BranchSignedCatalogRouter.providerFromBase(base) ?: return null
        return vault.store.lifecycle(profile, provider)?.format?.key
    }
    fun runtimeCapabilities() = engine.runtimeCapabilities()''')
    change(host,'register: suspend (String) -> Boolean','register: suspend (String, String) -> Boolean')
    change(host,'engine.approveSignedPackage(review,allowUpdates && review.updateCandidate != null,active,register)',
           '''engine.approveSignedPackage(review,allowUpdates && review.updateCandidate != null,active,
            { base -> register(base, review.manifest.format.key) })''')
    change(runtime,'    private val installMutex = Mutex()', '''    private val installMutex = Mutex()

    // Store a format key only, scoped to the existing account/profile ID.
    private fun originStore(id: Int) = app?.getSharedPreferences("branch_origins_v1_$id", Context.MODE_PRIVATE)
    private fun originKey(base: String): String = MessageDigest.getInstance("SHA-256")
        .digest(base.trimEnd('/').toByteArray()).joinToString("") { "%02x".format(it) }
    private fun rememberFormat(id: Int, base: String, format: String) {
        if (base.startsWith("https://branch-local.invalid/")) {
            originStore(id)?.edit()?.putString(originKey(base), format)?.apply()
        }
    }
    fun registeredFormat(manifestUrl: String): String? {
        if (!manifestUrl.startsWith("https://branch-local.invalid/")) return null
        val id = profile() ?: return null
        val base = manifestUrl.trimEnd('/').removeSuffix("/manifest.json")
        // Read display metadata for disabled installed add-ons too; execution still uses allowed().
        if (AddonRepository.uiState.value.addons.none { it.manifestUrl.trimEnd('/') == "$base/manifest.json" }) return null
        return host?.installedFormat(id, base)?.takeIf { profile() == id }
    }''')
    change(runtime,'            keep = result is AddAddonResult.Success',
           '''            keep = result is AddAddonResult.Success
            if (keep) rememberFormat(id, source, native.key)''')
    change(runtime,'        var registration: AddAddonResult? = null',
           '''        var registration: AddAddonResult? = null
        var origin: Pair<String,String>? = null''')
    change(runtime,'engine.approveSigned(id,token,allowUpdates,{ profile()==id }) { base ->',
           '''engine.approveSigned(id,token,allowUpdates,{ profile()==id }) { base, format ->
                origin = base to format''')
    change(runtime,'            if (success) registration ?:',
           '''            if (success) origin?.let { (base, format) -> rememberFormat(id, base, format) }
            if (success) registration ?:''')
    change(runtime,'        runCatching { host?.remove(id,manifestUrl.removeSuffix("/manifest.json")) }',
           '''        val base = manifestUrl.trimEnd('/').removeSuffix("/manifest.json")
        runCatching { host?.remove(id,base) }.onSuccess {
            originStore(id)?.edit()?.remove(originKey(base))?.apply()
        }''')
    change(runtime,'        runCatching { engine.removeProfile(id) }.onSuccess {',
           '''        runCatching { engine.removeProfile(id) }.onSuccess {
            originStore(id)?.edit()?.clear()?.apply()''')
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app/features/streams'
    change(common/'BranchGenesisSources.kt','if (url.startsWith("https://branch-local.invalid/")) "Branch" else "Stremio"',
           '''if (url.startsWith("https://branch-local.invalid/")) formatName(branchRegisteredFormat(url)) else "Stremio"

    fun formatName(key: String?): String = when (key?.lowercase()?.replace("_", "-")) {
        "miru", "miru-js" -> "Miru"
        "vega", "vega-js" -> "Vega"
        "seanime", "seanime-js" -> "Seanime"
        "sora", "sora-js" -> "Sora"
        "luna", "luna-js" -> "Luna"
        "mangayomi", "mangayomi-js" -> "Mangayomi JS"
        "mangayomi-dart" -> "Mangayomi Dart"
        "syncler", "syncler-express" -> "Syncler Express"
        "syncler-kosmos" -> "Syncler Kosmos"
        "moviebox", "moviebox-tv" -> "MovieBox"
        "cloudstream", "cloudstream-cs3" -> "CloudStream"
        "flixclusive" -> "Flixclusive"
        "m3u", "m3u8" -> "M3U"
        else -> "Branch"
    }''')
    for source,body in [
        ('commonMain','expect fun branchRegisteredFormat(url: String): String?'),
        ('androidMain','actual fun branchRegisteredFormat(url: String): String? = com.nuvio.app.core.network.BranchMobileRuntime.registeredFormat(url)'),
        ('iosMain','actual fun branchRegisteredFormat(url: String): String? = null'),
    ]:
        path=m/'composeApp/src'/source/'kotlin/com/nuvio/app/features/streams/BranchRegisteredFormat.kt'
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text('package com.nuvio.app.features.streams\n\ninternal '+body+'\n',encoding='utf-8')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/streams'
    change(tests/'BranchGenesisSourcesTest.kt','    @Test fun publicTitlesOnly() {','''    @Test fun formatsUseOnlyKnownKeys() {
        assertEquals("Branch", BranchGenesisSources.formatName(null))
        assertEquals("Branch", BranchGenesisSources.formatName("untrusted-miru-name"))
        assertEquals("Mangayomi JS", BranchGenesisSources.formatName("MANGAYOMI_JS"))
        assertEquals("Mangayomi JS", BranchGenesisSources.formatName("mangayomi"))
        assertEquals("Syncler Express", BranchGenesisSources.formatName("syncler"))
        assertEquals("Syncler Kosmos", BranchGenesisSources.formatName("syncler-kosmos"))
        assertEquals("Branch", BranchGenesisSources.formatName("branch-dart"))
        assertEquals("CloudStream", BranchGenesisSources.formatName("cloudstream-native"))
        assertEquals("Flixclusive", BranchGenesisSources.formatName("flixclusive-native"))
        assertEquals("Stremio", BranchGenesisSources.addonOrigin("https://example.invalid/manifest.json"))
    }

    @Test fun summaryFormatsNonEmptyOrigins() {
        val a = StreamItem(addonId = "a", addonName = "CS", sourceName = "S1")
        val b = StreamItem(addonId = "b", addonName = "FX", sourceName = "S2")
        val state = StreamsUiState(
            groups = listOf(AddonStreamGroup("CS", "a", listOf(a)), AddonStreamGroup("FX", "b", listOf(b))),
            branchOrigins = mapOf("a" to "CloudStream", "b" to "Flixclusive"),
        )
        assertEquals("CloudStream: 1 · Flixclusive: 1", BranchGenesisSources.summary(state))
    }

    @Test fun publicTitlesOnly() {''')


def integrate_genesis_catalog_keys(m):
    root=m/'composeApp/src/commonMain/kotlin/com/nuvio/app/features'
    (root/'catalog/BranchCatalogKeys.kt').write_text('''package com.nuvio.app.features.catalog

/** Preserve the first catalog's legacy preference key and give every separately
 * configured source its own key. The URL itself is never embedded in a key.
 */
internal fun branchCatalogInstanceKeys(identities: List<Pair<String, String>>): List<String> {
    val reserved = identities.mapTo(mutableSetOf()) { it.first }
    val used = mutableSetOf<String>()
    val allocated = mutableMapOf<Pair<String, String>, String>()
    return identities.map { identity ->
        allocated.getOrPut(identity) {
            val (base, url) = identity
            if (used.add(base)) base else {
                // Same stable 64-bit signature style as existing catalog cache descriptors.
                var hash = -3750763034362895579L
                url.forEach { hash = (hash xor it.code.toLong()) * 1099511628211L }
                val prefix = "$base:branch:${hash.toULong().toString(16)}"
                var candidate = prefix
                var suffix = 1
                while (candidate in reserved || candidate in used) candidate = "$prefix:${suffix++}"
                used.add(candidate)
                candidate
            }
        }
    }
}
''',encoding='utf-8')
    home=root/'home/HomeCatalogDefinitions.kt'
    change(home,'import com.nuvio.app.features.catalog.supportsPagination','''import com.nuvio.app.features.catalog.supportsPagination
import com.nuvio.app.features.catalog.branchCatalogInstanceKeys''')
    change(home,'    }.distinctBy(HomeCatalogDefinition::key) + ServerCatalog.homeDefinitions()','''    }.let { definitions ->
        val keys = branchCatalogInstanceKeys(definitions.map { it.key to it.manifestUrl })
        definitions.mapIndexed { index, definition -> definition.copy(key = keys[index]) }
            .distinctBy(HomeCatalogDefinition::key)
    } + ServerCatalog.homeDefinitions()''')
    search=root/'search/SearchRepository.kt'
    change(search,'import com.nuvio.app.features.catalog.supportsPagination','''import com.nuvio.app.features.catalog.supportsPagination
import com.nuvio.app.features.catalog.branchCatalogInstanceKeys''')
    change(search,'''                    SearchCatalogRequest(
                        addon = addon,
                        catalogId = catalog.id,''','''                    SearchCatalogRequest(
                        addon = addon,
                        sectionKey = "${manifest.id}:search:${catalog.type}:${catalog.id}:${query.lowercase()}",
                        catalogId = catalog.id,''')
    change(search,'''        }

    private fun buildDiscoverSources''','''        }.let { requests ->
            val keys = branchCatalogInstanceKeys(requests.map { it.sectionKey to it.addon.manifestUrl })
            requests.mapIndexed { index, request -> request.copy(sectionKey = keys[index]) }
                .distinctBy { it.sectionKey }
        }

    private fun buildDiscoverSources''')
    change(search,'''        }

    private suspend fun SearchCatalogRequest.toSection''','''        }.let { catalogs ->
            val keys = branchCatalogInstanceKeys(catalogs.map { it.key to it.manifestUrl })
            catalogs.mapIndexed { index, catalog -> catalog.copy(key = keys[index]) }
                .distinctBy { it.key }
        }

    private suspend fun SearchCatalogRequest.toSection''')
    change(search,'            key = "${manifest.id}:search:$type:$catalogId:${query.lowercase()}",','            key = sectionKey,')
    change(search,'''private data class SearchCatalogRequest(
    val addon: ManagedAddon,''','''private data class SearchCatalogRequest(
    val addon: ManagedAddon,
    val sectionKey: String,''')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/catalog'
    tests.mkdir(parents=True,exist_ok=True)
    (tests/'BranchCatalogKeysTest.kt').write_text('''package com.nuvio.app.features.catalog

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNotEquals

class BranchCatalogKeysTest {
    @Test fun preservesLegacyKeyAndSeparatesConfiguredSources() {
        val base = "same:movie:popular"
        val first = base to "https://one.invalid/manifest.json?token=private-one"
        val second = base to "https://two.invalid/manifest.json?token=private-two"
        val input = listOf(first, second, first, "different:series:new" to first.second)
        val keys = branchCatalogInstanceKeys(input)
        assertEquals(base, keys[0])
        assertNotEquals(keys[0], keys[1])
        assertEquals(keys[0], keys[2])
        assertEquals("different:series:new", keys[3])
        assertEquals(keys, branchCatalogInstanceKeys(input))
        assertFalse(keys.any { it.contains("private-") || it.contains("https://") })
    }

    @Test fun collisionWithReservedLegacyKeyDoesNotHideAnotherCatalog() {
        val input = listOf("same" to "one", "same" to "two")
        val extraKey = branchCatalogInstanceKeys(input)[1]
        val keys = branchCatalogInstanceKeys(input + (extraKey to "three"))
        assertEquals(3, keys.toSet().size)
        assertEquals(extraKey, keys[2])
    }
}
''',encoding='utf-8')


def integrate_genesis_signed_pagination(m):
    root=m/'composeApp/src/commonMain/kotlin/com/nuvio/app/features/catalog'
    data=root/'CatalogData.kt'
    change(data,'''    val nextSkip = if (parsed.rawItemCount > 0) {
        (skip ?: 0) + parsed.rawItemCount
    } else {
        null
    }''','''    val nextSkip = branchCatalogNextSkip(manifestUrl, skip, parsed.rawItemCount)''')
    change(data,'private data class CatalogFetchKey(','''// The signed Branch router uses page numbers translated from 50-item skip units.
// Advance by one router page even when a provider returns fewer than 50 rows.
private val branchSignedCatalogManifest =
    Regex("https://branch-local[.]invalid/signed/[a-z0-9][a-z0-9._-]{2,95}/manifest[.]json")

internal fun branchCatalogNextSkip(manifestUrl: String, skip: Int?, rawItemCount: Int): Int? {
    if (rawItemCount <= 0) return null
    val signed = branchSignedCatalogManifest.matches(manifestUrl)
    val next = (skip ?: 0) + if (signed) 50 else rawItemCount
    return next.takeIf { !signed || it <= 5000 }
}

private data class CatalogFetchKey(''')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/catalog'
    tests.mkdir(parents=True,exist_ok=True)
    (tests/'BranchSignedCatalogPaginationTest.kt').write_text('''package com.nuvio.app.features.catalog

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class BranchSignedCatalogPaginationTest {
    private val signed = "https://branch-local.invalid/signed/provider-123/manifest.json"

    @Test fun shortSignedPagesStillAdvanceTheRouterPage() {
        assertEquals(50, branchCatalogNextSkip(signed, null, 12))
        assertEquals(100, branchCatalogNextSkip(signed, 50, 1))
        assertEquals(50, branchCatalogNextSkip(signed, 0, 50))
        assertNull(branchCatalogNextSkip(signed, 100, 0))
        assertEquals(5000, branchCatalogNextSkip(signed, 4950, 12))
        assertNull(branchCatalogNextSkip(signed, 5000, 12))
    }

    @Test fun ordinaryAddonsKeepTheirOriginalItemOffset() {
        val remote = "https://example.invalid/manifest.json"
        assertEquals(12, branchCatalogNextSkip(remote, null, 12))
        assertEquals(17, branchCatalogNextSkip(remote, 12, 5))
        assertNull(branchCatalogNextSkip(remote, 12, 0))
        val otherLocal = "https://branch-local.invalid/m3u/id/manifest.json"
        assertEquals(12, branchCatalogNextSkip(otherLocal, null, 12))
        val fake = "https://example.invalid/signed/provider-123/manifest.json"
        assertEquals(12, branchCatalogNextSkip(fake, null, 12))
    }
}
''',encoding='utf-8')


def integrate_genesis_playback(m):
    app = m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    root = app/'features/streams'
    ranking = root/'SmartStreamRanking.kt'
    repo = root/'StreamsRepository.kt'
    screen = root/'StreamsScreen.kt'
    tablet = root/'StreamsTabletLayout.kt'
    dest = app/'StreamDestination.kt'
    # The queue contains only currently filtered, selectable, device-eligible streams.
    change(ranking, '    val emptyBecauseOfFilters: Boolean,\n)', '    val emptyBecauseOfFilters: Boolean,\n    val bestCandidates: List<StreamItem> = emptyList(),\n)')
    change(ranking, '            emptyBecauseOfFilters = total > 0 && shown == 0,', '            emptyBecauseOfFilters = total > 0 && shown == 0,\n            bestCandidates = picks.sortedWith(bestMatchOrder).map { it.stream }.distinct(),')
    (root/'BranchPlaybackQueue.kt').write_text("""package com.nuvio.app.features.streams

internal fun <T> branchPlaybackCandidates(first: T, ranked: List<T>): List<T> =
    (listOf(first) + ranked).distinct()

internal fun <T> branchAutoPlayRemaining(candidates: List<T>, failed: T): List<T> {
    val index = candidates.indexOf(failed)
    return (if (index >= 0) candidates.drop(index + 1) else candidates)
        .filterNot { it == failed }.distinct()
}
""", encoding='utf-8')
    change(repo, '''            val failedIndex = current.autoPlayCandidates.indexOf(stream)
            val remaining = if (failedIndex >= 0) {
                current.autoPlayCandidates.drop(failedIndex + 1)
            } else {
                current.autoPlayCandidates.drop(1)
            }''','''            // Ignore an old result after the active candidate has already advanced.
            if (current.autoPlayStream != stream) {
                hasNext = current.autoPlayStream != null
                return@update current
            }
            val remaining = branchAutoPlayRemaining(current.autoPlayCandidates, stream)''')
    callback = '    onBestStreamsSelected: (List<StreamItem>, Long?, Float?) -> Unit,\n'
    change(screen, '    onBack: () -> Unit,\n    modifier: Modifier = Modifier,\n) {\n    LaunchedEffect(Unit)', '''    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    onBestStreamsSelected: (List<StreamItem>, Long?, Float?) -> Unit = { streams, position, fraction ->
        streams.firstOrNull()?.let { onStreamSelected(it, position, fraction) }
    },
) {
    LaunchedEffect(Unit)''')
    s = screen.read_text()
    old = '                onStreamSelected = onStreamSelected,\n                onStreamLongPress = { stream -> streamActionsTarget = stream },'
    assert s.count(old) == 2
    screen.write_text(s.replace(old, old.replace('                onStreamLongPress', '                onBestStreamsSelected = onBestStreamsSelected,\n                onStreamLongPress')), encoding='utf-8')
    for file in (screen, tablet):
        s = file.read_text()
        start = s.index('fun MobileStreamsLayout(' if file == screen else 'fun TabletStreamsLayout(')
        end = s.index(') {', start)
        head = s[start:end]
        assert head.count('    onStreamLongPress:') == 1
        s = s[:start] + head.replace('    onStreamLongPress:', callback + '    onStreamLongPress:') + s[end:]
        old = 'onPlay = { stream -> onStreamSelected(stream, resumePositionMs, resumeProgressFraction) },'
        assert s.count(old) == 1
        file.write_text(s.replace(old, 'onPlay = { stream -> onBestStreamsSelected(branchPlaybackCandidates(stream, state.result?.bestCandidates.orEmpty()), resumePositionMs, resumeProgressFraction) },'), encoding='utf-8')

    # Use the original preparation pipeline. A failed candidate may advance; a consent prompt never does.
    s = dest.read_text()
    start = s.index('    fun openSelectedStream(')
    end = s.index('    LaunchedEffect(reuseNavigated)', start)
    block = s[start:end]
    def sub(old, new, count=1):
        nonlocal block
        assert block.count(old) == count, old
        block = block.replace(old, new)
    sub('        saveForReuse: Boolean = true,\n    ) {', '''        saveForReuse: Boolean = true,
        onPreparationFailure: (() -> Boolean)? = null,
        isCurrent: () -> Boolean = { true },
    ) {
        if (!isCurrent()) return
        fun advance(): Boolean = !isCurrent() || onPreparationFailure?.invoke() == true''')
    sub('                    saveForReuse = false,\n', '                    saveForReuse = false,\n                    onPreparationFailure = onPreparationFailure,\n                    isCurrent = isCurrent,\n', 3)
    sub('                    forceInternal = true,\n                )\n            }\n            return\n        }\n        if (DirectDebrid', '                    forceInternal = true,\n                    onPreparationFailure = onPreparationFailure,\n                    isCurrent = isCurrent,\n                )\n            }\n            return\n        }\n        if (DirectDebrid')
    sub('                        forceInternal = forceInternal,\n                    )\n                    else -> {', '                        forceInternal = forceInternal,\n                        onPreparationFailure = onPreparationFailure,\n                        isCurrent = isCurrent,\n                    )\n                    else -> {\n                        if (advance()) return@launch')
    sub('                    CloudStreamSource.resolve(stream)\n                } finally {', '''                    CloudStreamSource.resolve(stream)
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    null
                } finally {''')
    sub('                    NuvioToastController.show(getString(Res.string.cloud_library_play_failed))', '                    if (!advance()) NuvioToastController.show(getString(Res.string.cloud_library_play_failed))')
    sub('UsenetPlayback.fallbackSession(stream, streamsUiState.allStreams)', 'UsenetPlayback.fallbackSession(stream, if (onPreparationFailure == null) streamsUiState.allStreams else listOf(stream))')
    sub('                    NuvioToastController.show(UsenetPlayback.failureMessage(error))', '                    if (!advance()) NuvioToastController.show(UsenetPlayback.failureMessage(error))')
    sub('                        NuvioToastController.show(error.serverPlaybackMessage())', '                        if (!advance()) NuvioToastController.show(error.serverPlaybackMessage())')
    sub('                val prepared = runCatching { ServerPlayback.prepare(stream) }\n                    .onFailure { if (it is CancellationException) throw it }\n                    .getOrElse { error ->\n                        preparingServerStream = false\n                        if (!advance()) NuvioToastController.show(error.serverPlaybackMessage())\n                        return@launch\n                    }\n                val serverResumeMs = serverResumePositionMs(prepared)\n                preparingServerStream = false',
        '                val prepared = try {\n                    ServerPlayback.prepare(stream)\n                } catch (cancelled: CancellationException) {\n                    throw cancelled\n                } catch (error: Exception) {\n                    if (!advance()) NuvioToastController.show(error.serverPlaybackMessage())\n                    return@launch\n                } finally {\n                    preparingServerStream = false\n                }\n                val serverResumeMs = serverResumePositionMs(prepared)')
    sub('''                val resolved = DirectDebridPlaybackResolver.resolveToPlayableStream(
                    stream = stream,
                    season = launch.seasonNumber,
                    episode = launch.episodeNumber,
                )
                resolvingDebridStream = false''','''                val resolved = try {
                    DirectDebridPlaybackResolver.resolveToPlayableStream(
                        stream = stream,
                        season = launch.seasonNumber,
                        episode = launch.episodeNumber,
                    )
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    if (!advance()) NuvioToastController.show("Unable to prepare this stream")
                    return@launch
                } finally {
                    resolvingDebridStream = false
                }''')
    sub('''                val resolved = YouTubeStreamResolver.Default.resolve(stream)
                resolvingYouTubeStream = false''','''                val resolved = try {
                    YouTubeStreamResolver.Default.resolve(stream)
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    null
                } finally {
                    resolvingYouTubeStream = false
                }''')
    sub('                    NuvioToastController.show(getString(Res.string.youtube_resolution_failed))', '                    if (!advance()) NuvioToastController.show(getString(Res.string.youtube_resolution_failed))')
    sub('''            if (opened) {
                StreamsRepository.cancelLoading()
            }
            return
        }
        val sourceUrl = stream.playableDirectUrl ?: return''','''            if (opened) {
                StreamsRepository.cancelLoading()
            } else {
                advance()
            }
            return
        }
        val sourceUrl = stream.playableDirectUrl ?: run {
            advance()
            return
        }''')
    sub('''                openExternalPlayback(playerLaunch)
                StreamsRepository.cancelLoading()''','''                if (!isCurrent()) return@launch
                val opened = openExternalPlayback(playerLaunch)
                if (opened || !advance()) StreamsRepository.cancelLoading()''')
    # A new selection invalidates callbacks from the previous selection.
    block += '''    var branchBestGeneration by remember(route.launchId, effectiveVideoId) { mutableStateOf(0L) }
    fun openBestStreams(candidates: List<StreamItem>, position: Long?, fraction: Float?) {
        if (preparingServerStream || resolvingDebridStream || resolvingYouTubeStream) return
        val items = candidates.distinct()
        val generation = ++branchBestGeneration
        fun attempt(index: Int) {
            if (generation != branchBestGeneration) return
            val candidate = items.getOrNull(index) ?: return
            openSelectedStream(
                stream = candidate,
                resolvedResumePositionMs = position,
                resolvedResumeProgressFraction = fraction,
                forceExternal = launch.forceExternalPlayer,
                forceInternal = false,
                isCurrent = { generation == branchBestGeneration },
                onPreparationFailure = {
                    if (generation != branchBestGeneration || index + 1 >= items.size) {
                        false
                    } else {
                        streamRouteScope.launch {
                            kotlinx.coroutines.yield()
                            attempt(index + 1)
                        }
                        true
                    }
                },
            )
        }
        attempt(0)
    }

'''
    s = s[:start] + block + s[end:]
    dest.write_text(s, encoding='utf-8')
    change(dest, '''        } else {
            selectedStream
        }
        val sourceUrl = stream.playableDirectUrl''','''        } else if (selectedStream.youTubeIdToResolve != null) {
            val resolved = try {
                YouTubeStreamResolver.Default.resolve(selectedStream)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                null
            }
            resolved ?: run {
                if (!StreamsRepository.skipAutoPlayStream(selectedStream)) {
                    NuvioToastController.show(getString(Res.string.youtube_resolution_failed))
                }
                return@LaunchedEffect
            }
        } else {
            selectedStream
        }
        val sourceUrl = stream.playableDirectUrl''')
    change(dest, '                onStreamSelected = { stream, resolvedResumePositionMs, resolvedResumeProgressFraction ->\n                    openSelectedStream(', '                onStreamSelected = { stream, resolvedResumePositionMs, resolvedResumeProgressFraction ->\n                    branchBestGeneration++\n                    openSelectedStream(')
    change(dest, '                onStreamActionOpen = { stream, openExternally, resolvedResumePositionMs, resolvedResumeProgressFraction ->\n                    openSelectedStream(', '''                onBestStreamsSelected = { candidates, position, fraction ->
                    openBestStreams(candidates, position, fraction)
                },
                onStreamActionOpen = { stream, openExternally, resolvedResumePositionMs, resolvedResumeProgressFraction ->
                    branchBestGeneration++
                    openSelectedStream(''')
    tests = m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/streams'
    (tests/'BranchPlaybackQueueTest.kt').write_text("""package com.nuvio.app.features.streams

import kotlin.test.Test
import kotlin.test.assertEquals

class BranchPlaybackQueueTest {
    @Test fun preferredFirstWithoutDuplicates() {
        assertEquals(listOf("a", "b", "c"), branchPlaybackCandidates("a", listOf("b", "a", "b", "c")))
    }
    @Test fun failureDoesNotRepeatCandidate() {
        assertEquals(listOf("b", "c"), branchAutoPlayRemaining(listOf("a", "b", "a", "c", "b"), "a"))
    }
    @Test fun unknownFailureDoesNotDiscardNextCandidate() {
        assertEquals(listOf("b", "c"), branchAutoPlayRemaining(listOf("b", "c"), "a"))
    }
    @Test fun queueExhaustion() {
        assertEquals(emptyList(), branchAutoPlayRemaining(listOf("a"), "a"))
    }
}
""", encoding='utf-8')


def integrate_genesis_recovery(m):
    app=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    player=app/'features/player'
    destination=app/'StreamDestination.kt'
    # Carry only the remaining filtered "Play best" queue, not a fresh unfiltered search.
    change(destination, '        isCurrent: () -> Boolean = { true },\n    ) {', '        isCurrent: () -> Boolean = { true },\n        branchRecoveryCandidates: List<StreamItem> = emptyList(),\n    ) {')
    s=destination.read_text()
    start=s.index('    fun openSelectedStream(')
    end=s.index('    LaunchedEffect(reuseNavigated)', start)
    block=s[start:end]
    old='isCurrent = isCurrent,'
    assert block.count(old)==5
    import re
    block=re.sub(r'(?m)^( +)isCurrent = isCurrent,$',r'\1isCurrent = isCurrent,\n\1branchRecoveryCandidates = branchRecoveryCandidates,',block)
    old='            stream = stream,\n        )\n\n        // External players'
    assert block.count(old)==1
    block=block.replace(old,'            stream = stream,\n            branchRecoveryCandidates = com.nuvio.app.features.player.branchDirectRecoveryCandidates(sourceUrl, branchRecoveryCandidates),\n        )\n\n        // External players')
    old='                isCurrent = { generation == branchBestGeneration },'
    assert block.count(old)==1
    block=block.replace(old,old+'\n                branchRecoveryCandidates = items.drop(index + 1),')
    destination.write_text(s[:start]+block+s[end:],encoding='utf-8')
    field='    val branchRecoveryCandidates: List<com.nuvio.app.features.streams.StreamItem> = emptyList(),\n'
    for name in ('PlayerModels.kt','PlayerScreenArgs.kt'):
        p=player/name
        change(p,'    val sourceAutoSelected: Boolean = false,\n)', '    val sourceAutoSelected: Boolean = false,\n'+field+')')
    change(player/'PlayerScreen.kt','    sourceAutoSelected: Boolean = false,\n)', '    sourceAutoSelected: Boolean = false,\n    branchRecoveryCandidates: List<com.nuvio.app.features.streams.StreamItem> = emptyList(),\n)')
    change(player/'PlayerScreen.kt','            sourceAutoSelected = sourceAutoSelected,','            sourceAutoSelected = sourceAutoSelected,\n            branchRecoveryCandidates = branchRecoveryCandidates,')
    change(app/'PlayerDestination.kt','        sourceAutoSelected = launch.sourceAutoSelected,','        sourceAutoSelected = launch.sourceAutoSelected,\n        branchRecoveryCandidates = launch.branchRecoveryCandidates,')
    state=player/'PlayerScreenRuntimeState.kt'
    change(state,'    var sourceFallbackAttempts = 0','    var branchRecoveryCandidates by mutableStateOf(args.branchRecoveryCandidates)\n    var sourceFallbackAttempts = 0')
    # Disarm immediately when a person chooses any other source or episode.
    actions=player/'PlayerScreenRuntimeSourceActions.kt'
    change(actions,'''internal fun PlayerScreenRuntime.switchToSource(
    stream: StreamItem,
    saveForReuse: Boolean = true,
) {''','''internal fun PlayerScreenRuntime.switchToSource(
    stream: StreamItem,
    saveForReuse: Boolean = true,
) {
    branchRecoveryCandidates = emptyList()''')
    change(actions,'''    autoSelection: PlayerSourceFallbackTried? = null,
) {
    if (''','''    autoSelection: PlayerSourceFallbackTried? = null,
) {
    branchRecoveryCandidates = emptyList()
    if (''')
    change(actions,'internal fun PlayerScreenRuntime.switchToLiveChannel(channel: LiveTvChannel) {','internal fun PlayerScreenRuntime.switchToLiveChannel(channel: LiveTvChannel) {\n    branchRecoveryCandidates = emptyList()')
    change(actions,'internal fun PlayerScreenRuntime.switchToP2pSourceStream(stream: StreamItem) {','internal fun PlayerScreenRuntime.switchToP2pSourceStream(stream: StreamItem) {\n    branchRecoveryCandidates = emptyList()')
    change(player/'PlayerSourceFallbackRun.kt','    sourceFallbackJob?.cancel()\n    autoSelectedSourceUrl', '    sourceFallbackJob?.cancel()\n    branchRecoveryCandidates = emptyList()\n    autoSelectedSourceUrl')
    # Keep remaining candidates, not the original queue, across configuration changes.
    change(player/'PlayerScreenRuntimePlaybackActions.kt','        initialProgressFraction = activeInitialProgressFraction.takeIf { positionMs == null },','        initialProgressFraction = activeInitialProgressFraction.takeIf { positionMs == null },\n        branchRecoveryCandidates = branchRecoveryCandidates,\n        stream = activeStream,\n        subtitleExtras = activeSubtitleExtras,')
    (player/'BranchPlaybackRecovery.kt').write_text('''package com.nuvio.app.features.player

import com.nuvio.app.features.streams.StreamItem

private const val BRANCH_MAX_RECOVERY_SOURCES = 3
internal const val BRANCH_BUFFER_TIMEOUT_MS = 20_000L

// Recovery in an active player only uses already-resolved HTTP media. No external intents,
// torrent consent, server-session creation or new provider fetch is triggered by a stall.
internal fun branchDirectRecoveryCandidates(currentUrl: String, candidates: List<StreamItem>): List<StreamItem> {
    val currentHost = currentUrl.substringAfter("://", "").substringBefore('/').lowercase()
    val eligible = candidates.asSequence().filter { stream ->
        val url = stream.playableDirectUrl
        url != null && url != currentUrl &&
            (url.startsWith("https://", true) || url.startsWith("http://", true)) &&
            !stream.shouldOpenExternally && !stream.needsUsenetPreparation &&
            stream.serverTarget == null && !stream.needsLocalDebridResolve
    }.distinctBy { it.playableDirectUrl }.toList()
    val (otherHosts, sameHost) = eligible.partition {
        val h = it.playableDirectUrl.orEmpty().substringAfter("://", "").substringBefore('/').lowercase()
        currentHost.isNotEmpty() && h.isNotEmpty() && h != currentHost
    }
    return (otherHosts + sameHost).take(BRANCH_MAX_RECOVERY_SOURCES)
}

internal fun PlayerScreenRuntime.tryBranchRecoveryAfterError(): Boolean {
    if (branchRecoveryCandidates.isEmpty() || !shouldPlay || isNetworkOffline()) return false
    if (isLiveSource || isLiveTvPlayback || isPartySynced || sportsSession != null || activeTorrentInfoHash != null) return false
    if (isScrubbingTimeline || isTouchingTimeline || playbackSnapshot.isEnded) return false
    val videoId = activeVideoId ?: return false
    val remaining = branchDirectRecoveryCandidates(activeSourceUrl, branchRecoveryCandidates)
    val next = remaining.firstOrNull() ?: run {
        branchRecoveryCandidates = emptyList()
        return false
    }
    val url = next.playableDirectUrl ?: return false
    branchRecoveryCandidates = remaining.drop(1)
    removeFailedStreamFromCache()
    errorMessage = null
    com.nuvio.app.core.ui.NuvioToastController.show("Switching source: ${next.addonName}")
    // Existing switch logic preserves playback position, request/response headers, subtitles and identity.
    playReplacementSource(next, url, videoId)
    return true
}
''',encoding='utf-8')
    fallback=player/'PlayerScreenRuntimeSourceFallback.kt'
    change(fallback,'    if (trySportsFallbackAfterError(message)) return\n    errorMessage = message','    if (trySportsFallbackAfterError(message)) return\n    if (tryBranchRecoveryAfterError()) return\n    errorMessage = message')
    ui=player/'PlayerScreenRuntimeUi.kt'
    change(ui,'''                        errorMessage = message
                        if (message != null) {
                            scrubbingPositionMs = null''','''                        if (message != null && tryBranchRecoveryAfterError()) {
                            return@PlatformPlayerSurface
                        }
                        errorMessage = message
                        if (message != null) {
                            scrubbingPositionMs = null''')
    effects=player/'PlayerScreenRuntimeEffects.kt'
    change(effects,'            if (!tryFallbackToNextSourceAfterError(message)) trySportsFallbackAfterError(message)','            if (!tryFallbackToNextSourceAfterError(message) && !trySportsFallbackAfterError(message)) tryBranchRecoveryAfterError()')
    change(effects, '    BindSportsFallbackEffects(isLoading = snapshotSignals.isLoading)\n', '''    BindSportsFallbackEffects(isLoading = snapshotSignals.isLoading)

    // Restart the timer when playback advances, buffering ends, the user seeks/pauses,
    // connectivity changes or a new source is opened.
    val branchNetworkCondition = rememberNetworkCondition()
    LaunchedEffect(
        activePlaybackKey, snapshotSignals.isLoading, snapshotSignals.positionSeconds,
        initialLoadCompleted, shouldPlay, isScrubbingTimeline, isTouchingTimeline,
        branchNetworkCondition, errorMessage, branchRecoveryCandidates.isNotEmpty(),
    ) {
        if (branchRecoveryCandidates.isEmpty() || !initialLoadCompleted || !shouldPlay ||
            !snapshotSignals.isLoading || errorMessage != null || isScrubbingTimeline ||
            isTouchingTimeline || branchNetworkCondition == NetworkCondition.NoInternet) return@LaunchedEffect
        delay(BRANCH_BUFFER_TIMEOUT_MS)
        if (playbackSnapshot.isLoading && shouldPlay && errorMessage == null &&
            credentialRefreshJob?.isActive != true && sourceFallbackJob?.isActive != true &&
            usenetFallbackJob?.isActive != true) {
            tryBranchRecoveryAfterError()
        }
    }
''')
    # Regression fixtures are compiled by the existing mobile test workflow when requested.
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/player'
    tests.mkdir(parents=True,exist_ok=True)
    (tests/'BranchPlaybackRecoveryTest.kt').write_text('''package com.nuvio.app.features.player

import com.nuvio.app.features.streams.StreamItem
import kotlin.test.Test
import kotlin.test.assertEquals

class BranchPlaybackRecoveryTest {
    private fun stream(url: String) = StreamItem(addonName = "Test", addonId = "test", url = url)

    @Test fun boundedOrderedDirectRecovery() {
        val current = "https://example.invalid/current"
        val a = stream("https://example.invalid/a")
        val b = stream("https://example.invalid/b")
        val c = stream("https://example.invalid/c")
        val d = stream("https://example.invalid/d")
        assertEquals(listOf(a,b,c), branchDirectRecoveryCandidates(current, listOf(
            stream(current), a, a, stream("file:///private/video"), b, c, d,
        )))
    }

    @Test fun externalAndUnresolvedLinksDoNotTriggerRecovery() {
        val external = StreamItem(addonName = "Test", addonId = "test", externalUrl = "https://example.invalid/page")
        val torrent = stream("magnet:?xt=urn:btih:fake")
        assertEquals(emptyList(), branchDirectRecoveryCandidates("https://example.invalid/current", listOf(external, torrent)))
    }

    @Test fun prioritizesAlternateHostBeforeRetryingFailingHost() {
        val current = "https://down.invalid/video.mp4"
        val sameHost = stream("https://down.invalid/mirror.mp4")
        val altHost = stream("https://backup.invalid/video.mp4")
        assertEquals(listOf(altHost, sameHost), branchDirectRecoveryCandidates(current, listOf(sameHost, altHost)))
    }
}
''',encoding='utf-8')


def integrate_genesis_network(m):
    app=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    streams=app/'features/streams'
    player=app/'features/player'
    # Reuse existing device, metered-transport and playback state. No polling service or extra requests.
    (streams/'BranchNetworkBudget.kt').write_text('''package com.nuvio.app.features.streams

import com.nuvio.app.core.memory.PlaybackActivity
import com.nuvio.app.core.network.NetworkCondition
import com.nuvio.app.core.network.NetworkStatusRepository
import com.nuvio.app.features.downloads.DownloadNetworkGuard
import com.nuvio.app.features.player.PlaybackMemoryInfo

internal object BranchNetworkBudget {
    val memoryMb: Int by lazy { runCatching { PlaybackMemoryInfo.deviceMemoryMb() }.getOrDefault(4096) }

    fun providerConcurrency(memoryMb: Int, saveData: Boolean, playing: Boolean, offline: Boolean): Int {
        val deviceLimit = when {
            memoryMb < SmartDeviceProfile.LOW_MEMORY_MB -> 2
            memoryMb < SmartDeviceProfile.AMPLE_MEMORY_MB -> 4
            else -> 6
        }
        return minOf(deviceLimit, if (saveData) 2 else 6, if (playing) 2 else 6, if (offline) 1 else 6)
    }

    fun saveData(): Boolean = !DownloadNetworkGuard.transportState.value &&
        SmartStreamSettingsRepository.state.value.mobileData == SmartMobileData.SAVE_DATA

    fun providerLimit(): Int = providerConcurrency(
        memoryMb, saveData(), PlaybackActivity.isActive,
        NetworkStatusRepository.uiState.value.condition == NetworkCondition.NoInternet,
    )

    fun cacheSessionLimit(memoryMb: Int): Int = when {
        memoryMb < SmartDeviceProfile.LOW_MEMORY_MB -> 4
        memoryMb < SmartDeviceProfile.AMPLE_MEMORY_MB -> 8
        else -> 12
    }

    fun qualityCacheLimit(memoryMb: Int): Int = when {
        memoryMb < SmartDeviceProfile.LOW_MEMORY_MB -> 600
        memoryMb < SmartDeviceProfile.AMPLE_MEMORY_MB -> 1500
        else -> 3000
    }

    fun qualityHeightLimit(): Int? =
        if (saveData() || memoryMb < SmartDeviceProfile.LOW_MEMORY_MB ||
            SmartStreamSettingsRepository.state.value.resolutionLimit == SmartResolutionLimit.P1080) 1080 else null
}
''',encoding='utf-8')
    scheduler=streams/'BranchGenesisScheduler.kt'
    change(scheduler,'''import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit''','''import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock''')
    change(scheduler,'''internal class GenesisProviderScheduler(maxConcurrent: Int) {
    private val permits = Semaphore(maxConcurrent)
    suspend fun <T> execute(block: suspend () -> T): T = permits.withPermit { block() }
}''','''internal class GenesisProviderScheduler(
    private val maxConcurrent: Int,
    private val currentLimit: () -> Int = { maxConcurrent },
) {
    init { require(maxConcurrent > 0) }
    private val active = MutableStateFlow(0)
    // Only the head of the queue listens for free capacity; waiting providers do not all wake.
    private val admission = Mutex()
    private fun limit() = currentLimit().coerceIn(1, maxConcurrent)

    suspend fun <T> execute(block: suspend () -> T): T {
        admission.withLock {
            while (true) {
                currentCoroutineContext().ensureActive()
                val count = active.value
                if (count < limit()) {
                    if (active.compareAndSet(count, count + 1)) break
                } else {
                    // A lower budget never cancels in-flight work; new work waits for capacity.
                    active.first { it < limit() }
                }
            }
        }
        try {
            currentCoroutineContext().ensureActive()
            return block()
        } finally {
            active.update { it - 1 }
        }
    }
}''')
    change(scheduler,'    private val providers = GenesisProviderScheduler(maxConcurrent = 6)',
        '    private val providers = GenesisProviderScheduler(maxConcurrent = 6, currentLimit = BranchNetworkBudget::providerLimit)')
    sessions=streams/'StreamSearchSessions.kt'
    change(sessions,'    private const val MAX_SESSIONS = 12\n','')
    change(sessions,'                    if (key !in recent && session.idleSinceMs != null) {','                    if (key !in recent && session.idleSinceMs != null && session.progress.subscriptionCount.value == 0) {')
    change(sessions,'''                    log.d { "Joining source search for ${key.type} ${key.videoId}" }
                    return@withLock existing''','''                    // Reuse updates recency, but not the original TTL of potentially expiring links.
                    sessions.remove(key)
                    sessions[key] = existing
                    log.d { "Joining source search for ${key.type} ${key.videoId}" }
                    return@withLock existing''')
    change(sessions,'            if (reusable) session.completedAtMs = epochMs() else sessions.remove(key)',
        '            if (reusable) session.completedAtMs = epochMs() else sessions.remove(key)\n            trimLocked()')
    change(sessions,'            if (now - idleSince >= COMPLETED_TTL_MS) {','            if (now - idleSince >= COMPLETED_TTL_MS && session.progress.subscriptionCount.value == 0) {')
    change(sessions,'''        while (sessions.size > MAX_SESSIONS) {
            val oldest = sessions.entries.iterator()
            if (!oldest.hasNext()) return
            val session = oldest.next().value
            oldest.remove()
            session.cancel()
        }''','''        val maxSessions = BranchNetworkBudget.cacheSessionLimit(BranchNetworkBudget.memoryMb)
        while (sessions.size > maxSessions) {
            // The cap is soft while searches have viewers. Never cancel an active search to shrink a cache.
            val oldest = sessions.entries.firstOrNull { (_, session) ->
                session !== latestSession && session.idleSinceMs != null &&
                    session.progress.subscriptionCount.value == 0
            } ?: return
            val session = oldest.value
            sessions.remove(oldest.key)
            session.cancel()
        }''')
    quality=streams/'SmartStreamQuality.kt'
    change(quality,'    private const val CACHE_LIMIT = 3000','    private val cacheLimit by lazy { BranchNetworkBudget.qualityCacheLimit(BranchNetworkBudget.memoryMb) }')
    change(quality,'            if (cache.size >= CACHE_LIMIT) cache.remove(cache.keys.first())',
        '            while (cache.size >= cacheLimit) cache.remove(cache.keys.first())')
    change(quality,'    private fun cacheKey(stream: StreamItem): String = buildString {','    fun clearCache() { synchronized(cacheLock) { cache.clear() } }\n\n    private fun cacheKey(stream: StreamItem): String = buildString {')
    memory=app/'core/memory/AppMemoryRelief.kt'
    change(memory,'import com.nuvio.app.features.streams.StreamSearchSessions','import com.nuvio.app.features.streams.StreamSearchSessions\nimport com.nuvio.app.features.streams.SmartStreamQuality')
    change(memory,'        StreamSearchSessions.releaseIdleSessions()\n        platformRelease?.invoke()','        StreamSearchSessions.releaseIdleSessions()\n        SmartStreamQuality.clearCache()\n        platformRelease?.invoke()')
    # The network might have changed between ranking and the retry. Do not automatically open
    # a known 4K direct stream on a metered save-data connection.
    recovery=player/'BranchPlaybackRecovery.kt'
    change(recovery,'import com.nuvio.app.features.streams.StreamItem','''import com.nuvio.app.features.streams.StreamItem
import com.nuvio.app.features.streams.BranchNetworkBudget
import com.nuvio.app.features.streams.SmartStreamQuality''')
    change(recovery,'    val remaining = branchDirectRecoveryCandidates(activeSourceUrl, branchRecoveryCandidates)','''    val remaining = branchDirectRecoveryCandidates(activeSourceUrl, branchRecoveryCandidates).filter {
        !BranchNetworkBudget.saveData() || (SmartStreamQuality.cached(it).resolution?.lines ?: 0) <= 1080
    }''')
    # HLS Auto defaults honor the same budget while keeping all manual variants available.
    selector=player/'PlayerQualitySelector.kt'
    change(selector,'import co.touchlab.kermit.Logger','import co.touchlab.kermit.Logger\nimport com.nuvio.app.features.streams.BranchNetworkBudget')
    change(selector,'''        val recommended = chooseRecommendedVariant(variants)''','''        val recommended = chooseBranchRecommendedVariant(
            variants, BranchNetworkBudget.qualityHeightLimit(),
            if (BranchNetworkBudget.saveData()) 6_000_000L else null,
        )''')
    change(selector,'''    private fun chooseRecommendedVariant(variants: List<PlayerQualityVariant>): PlayerQualityVariant? {
        val compatible = variants.filter { it.isLikelyHardwareDecodable }
        val pool = compatible.ifEmpty { variants }
        return pool.maxWithOrNull(compareBy<PlayerQualityVariant> { it.sortHeight }.thenBy { it.bandwidth ?: 0L })
    }
}''','''}

internal fun chooseBranchRecommendedVariant(
    variants: List<PlayerQualityVariant>,
    maxHeight: Int?,
    maxBandwidth: Long?,
): PlayerQualityVariant? {
    val compatible = variants.filter { it.isLikelyHardwareDecodable }
    val pool = compatible.ifEmpty { variants }
    if (pool.isEmpty()) return null
    val known = pool.filter { it.sortHeight > 0 }
    val withinHeight = if (maxHeight == null) pool else known.filter { it.sortHeight <= maxHeight }
    if (withinHeight.isEmpty()) {
        // A source with only high-quality variants remains playable at its lowest known quality.
        return (known.ifEmpty { pool }).minWithOrNull(
            compareBy<PlayerQualityVariant> { it.sortHeight }.thenBy { it.bandwidth ?: Long.MAX_VALUE },
        )
    }
    val withinBudget = if (maxBandwidth == null) withinHeight else withinHeight.filter {
        it.bandwidth?.let { rate -> rate in 1L..maxBandwidth } == true
    }
    if (withinBudget.isEmpty()) {
        return withinHeight.minWithOrNull(compareBy<PlayerQualityVariant> { it.bandwidth ?: Long.MAX_VALUE }.thenBy { it.sortHeight })
    }
    return withinBudget.maxWithOrNull(compareBy<PlayerQualityVariant> { it.sortHeight }.thenBy { it.bandwidth ?: 0L })
}''')
    tests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/streams'
    schedTest=tests/'GenesisProviderSchedulerTest.kt'
    change(schedTest, '    @Test fun releasesPermitAfterCancellationAndFailure() = runTest {','''    @Test fun lowerBudgetWaitsWithoutCancellingActiveWork() = runTest {
        var limit = 3
        val scheduler = GenesisProviderScheduler(3) { limit }
        val gates = List(3) { CompletableDeferred<Unit>() }
        var waitingStarted = false
        val holders = gates.map { gate -> launch { scheduler.execute { gate.await() } } }
        runCurrent()
        limit = 1
        val waiting = launch { scheduler.execute { waitingStarted = true } }
        runCurrent()
        gates[0].complete(Unit)
        gates[1].complete(Unit)
        runCurrent()
        assertEquals(false, waitingStarted)
        gates[2].complete(Unit)
        waiting.join()
        holders.forEach { it.join() }
        assertEquals(true, waitingStarted)
    }

    @Test fun releasesPermitAfterCancellationAndFailure() = runTest {''')
    (tests/'BranchNetworkBudgetTest.kt').write_text('''package com.nuvio.app.features.streams

import kotlin.test.Test
import kotlin.test.assertEquals

class BranchNetworkBudgetTest {
    @Test fun parallelWorkFollowsDeviceNetworkAndPlayback() {
        assertEquals(2, BranchNetworkBudget.providerConcurrency(2048, false, false, false))
        assertEquals(4, BranchNetworkBudget.providerConcurrency(4096, false, false, false))
        assertEquals(6, BranchNetworkBudget.providerConcurrency(8192, false, false, false))
        assertEquals(2, BranchNetworkBudget.providerConcurrency(8192, true, false, false))
        assertEquals(2, BranchNetworkBudget.providerConcurrency(8192, false, true, false))
        assertEquals(1, BranchNetworkBudget.providerConcurrency(8192, false, false, true))
    }

    @Test fun memoryCacheBudget() {
        assertEquals(4, BranchNetworkBudget.cacheSessionLimit(2048))
        assertEquals(8, BranchNetworkBudget.cacheSessionLimit(4096))
        assertEquals(12, BranchNetworkBudget.cacheSessionLimit(8192))
        assertEquals(600, BranchNetworkBudget.qualityCacheLimit(2048))
    }
}
''',encoding='utf-8')
    ptests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/player'
    (ptests/'BranchHlsBudgetTest.kt').write_text('''package com.nuvio.app.features.player

import kotlin.test.Test
import kotlin.test.assertEquals

class BranchHlsBudgetTest {
    private fun variant(height: Int, rate: Long) = PlayerQualityVariant(
        id = "$height-$rate", name = "$height", width = null, height = height,
        bandwidth = rate, codecs = "avc1", audioGroupId = null,
        absoluteUri = "https://example.invalid/video", playbackUrl = "https://example.invalid/video",
    )

    @Test fun picksSuitableQualityWithoutRemovingManualVariants() {
        val low = variant(720, 2_000_000)
        val medium = variant(1080, 5_000_000)
        val heavy = variant(1080, 12_000_000)
        val ultra = variant(2160, 20_000_000)
        val all = listOf(low, medium, heavy, ultra)
        assertEquals(medium, chooseBranchRecommendedVariant(all, 1080, 6_000_000))
        assertEquals(ultra, chooseBranchRecommendedVariant(all, null, null))
        assertEquals(heavy, chooseBranchRecommendedVariant(all, 1080, null))
        assertEquals(4, all.size)
    }
    @Test fun overBudgetOnlyUsesLowestAvailableVariant() {
        val low = variant(1440, 8_000_000)
        val high = variant(2160, 20_000_000)
        assertEquals(low, chooseBranchRecommendedVariant(listOf(high, low), 1080, 6_000_000))
    }
}
''',encoding='utf-8')


def integrate_genesis_provider_bridges(m):
    """Install explicit, locally reviewed HTTP bridges in Mobile's copied engine only."""
    core=m/'branchEngine/src/main/java/com/nuvio/tv/core/universal'
    app=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    forms=core/'BranchUniversalCore.kt'
    change(forms,'    BRANCH_EXTENSION("branch-extension",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series","tv","music"),null);','''    CLOUDSTREAM_HTTP("cloudstream-http",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series"),null),
    FLIXCLUSIVE_HTTP("flixclusive-http",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series"),null),
    LUNA_HTTP("luna-http",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series"),null),
    BRANCH_EXTENSION("branch-extension",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series","tv","music"),null);''')
    # One explicit capability list is shared by loader, repository and runtime. No name guessing.
    (core/'BranchAuthorizedHttpBridge.kt').write_text('''package com.nuvio.tv.core.universal

internal object BranchAuthorizedHttpBridge {
    val formats = setOf(BranchNativeFormat.CLOUDSTREAM_HTTP, BranchNativeFormat.FLIXCLUSIVE_HTTP, BranchNativeFormat.LUNA_HTTP)

    fun label(format:BranchNativeFormat):String? = when(format) {
        BranchNativeFormat.CLOUDSTREAM_HTTP -> "CloudStream HTTP bridge"
        BranchNativeFormat.FLIXCLUSIVE_HTTP -> "Flixclusive HTTP bridge"
        BranchNativeFormat.LUNA_HTTP -> "Luna HTTP bridge"
        else -> null
    }
}
''',encoding='utf-8')
    extension=core/'BranchExtensionRuntime.kt'
    change(extension,'        fun adapter(type:String)=adapters[type]','        val mediaTypes get()=adapters.keys\n        fun adapter(type:String)=adapters[type]')
    change(extension,'''        if(m.entrypoint!=ENTRYPOINT||m.format!=BranchNativeFormat.BRANCH_EXTENSION||m.runtime!=BranchRuntimeComponent.HTTP_JSON)return false
        val module=parse(bytes)
        return module.operations==m.operations&&m.origins.containsAll(module.origins())''','''        if(m.entrypoint!=ENTRYPOINT||m.format.family!=BranchRuntimeFamily.EXTENSION_PROVIDER||m.runtime!=BranchRuntimeComponent.HTTP_JSON)return false
        val module=parse(bytes)
        if(!m.format.types.containsAll(module.mediaTypes))return false
        if(m.format in BranchAuthorizedHttpBridge.formats && module.mediaTypes.any{module.adapter(it) !is Adapter.Rest})return false
        return module.operations==m.operations&&m.origins.containsAll(module.origins())''')
    change(extension,'        if(lease.format!=BranchNativeFormat.BRANCH_EXTENSION||lease.operation!=request.operation)return BranchTaskResult.Unavailable',
        '        if(lease.format.family!=BranchRuntimeFamily.EXTENSION_PROVIDER||request.type !in lease.format.types||lease.operation!=request.operation)return BranchTaskResult.Unavailable')
    special=core/'BranchSpecialProviderLoader.kt'
    change(special,'            "moviebox"->BranchNativeFormat.MOVIEBOX\n            else->error("Unsupported special loader")','''            "moviebox"->BranchNativeFormat.MOVIEBOX
            "cloudstream-http"->BranchNativeFormat.CLOUDSTREAM_HTTP
            "flixclusive-http"->BranchNativeFormat.FLIXCLUSIVE_HTTP
            "luna-http"->BranchNativeFormat.LUNA_HTTP
            else->error("Unsupported special loader")''')
    change(special,'        val origin=BranchOriginPolicy.origin(BranchOriginPolicy.http(website))','        val origin=BranchOriginPolicy.origin(BranchOriginPolicy.http(website))\n        val approvedOrigins=linkedSetOf(origin)')
    change(special,'''            else->error("Unsupported")
        }
        val hash''','''            in BranchAuthorizedHttpBridge.formats->{
                val required=setOf("schema","name","website","type","format","routes")
                require(row.keys.containsAll(required) && row.keys.all{it in required || it=="mediaOrigins"})
                require(BranchOriginPolicy.http(website).scheme=="https")
                val routes=row["routes"] as? Map<*,*>?:error("Routes required")
                ops=routes.keys.map{BranchProviderOperation.valueOf(it as String)}.toSet()
                require(ops==baseOps||ops==baseOps+BranchProviderOperation.META)
                val mediaOrigins=if("mediaOrigins" in row) row["mediaOrigins"] as? List<*>?:error("Origins must be a list") else emptyList<Any>()
                require(mediaOrigins.size<=7)
                for(value in mediaOrigins){
                    val url=label(value,512)
                    val uri=BranchOriginPolicy.http(url)
                    require(uri.scheme=="https" && url==BranchOriginPolicy.origin(uri))
                    require(approvedOrigins.add(url))
                }
                val lines=routes.entries.sortedBy{it.key.toString()}.map{(k,v)->
                    val target=BranchOriginPolicy.http(v as String)
                    require(target.scheme=="https"&&BranchOriginPolicy.origin(target)==origin&&target.rawQuery==null&&target.normalize()==target)
                    "rest\\t$type\\t$k\\t${target.toASCIIString()}"
                }
                artifact=("BRANCH-EXTENSION-1\\n"+lines.joinToString("\\n")+"\\n").toByteArray(Charsets.US_ASCII)
                entry=BranchExtensionModule.ENTRYPOINT;runtime=BranchRuntimeComponent.HTTP_JSON
            }
            else->error("Unsupported")
        }
        val hash''')
    change(special,'entry,listOf(origin),ops,hash,BranchDirectJsImport.KEY_ID)', 'entry,approvedOrigins.toList(),ops,hash,BranchDirectJsImport.KEY_ID)')
    change(special,'        val m=BranchProviderManifest(1,"${BranchDirectJsImport.ID_PREFIX}${f.key}.$hash",','''        val identityHash=if(f in BranchAuthorizedHttpBridge.formats)
            BranchProviderPackage.sha256((hash+"\\n"+approvedOrigins.sorted().joinToString("\\n")).toByteArray(Charsets.UTF_8)) else hash
        val m=BranchProviderManifest(1,"${BranchDirectJsImport.ID_PREFIX}${f.key}.$identityHash",''')
    change(special,'''            BranchNativeFormat.BRANCH_DART->BranchDartModule.valid(m,artifact);else->BranchSignedHttpRoutes.valid(m,artifact)})''','''            BranchNativeFormat.BRANCH_DART->BranchDartModule.valid(m,artifact)
            in BranchAuthorizedHttpBridge.formats->BranchExtensionModule.valid(m,artifact)
            else->BranchSignedHttpRoutes.valid(m,artifact)})''')
    repository=core/'BranchRepositoryImport.kt'
    change(repository,'val embedded:String?=null,val expectedSha256:String?=null,val specialConfig:String?=null)',
        'val embedded:String?=null,val expectedSha256:String?=null,val specialConfig:String?=null,val descriptor:Boolean=false)')
    change(repository,'''                    require(row.keys.all{it in setOf("name","format","scriptUrl","website","type","seed","sha256")})
                    val format=requireNotNull(BranchNativeFormat.find(str(row,"format")))
                    candidate(str(row,"name"),format,script(u,str(row,"scriptUrl")),str(row,"website"),str(row,"type"),
                        (row["seed"] as? String).orEmpty(),digest=row["sha256"]?.let{it as? String?:error("Invalid digest")})''','''                    val format=requireNotNull(BranchNativeFormat.find(str(row,"format")))
                    if("descriptorUrl" in row){
                        require(row.keys==setOf("name","format","descriptorUrl","website","type","sha256"))
                        require(format in BranchAuthorizedHttpBridge.formats)
                        val target=source(u.resolve(str(row,"descriptorUrl")).toASCIIString())
                        require(target.path.endsWith(".json",true))
                        val website=BranchOriginPolicy.http(str(row,"website")).also{require(it.scheme=="https"&&it.rawQuery==null)}.toASCIIString()
                        val type=str(row,"type");require(type in format.types)
                        val hash=str(row,"sha256");require(hash.matches(Regex("[0-9a-f]{64}")))
                        Candidate(name(row["name"]),BranchDirectJsImport.Draft(format,target.toASCIIString(),website,type),
                            expectedSha256=hash,descriptor=true)
                    }else{
                        require(row.keys.all{it in setOf("name","format","scriptUrl","website","type","seed","sha256")})
                        candidate(str(row,"name"),format,script(u,str(row,"scriptUrl")),str(row,"website"),str(row,"type"),
                            (row["seed"] as? String).orEmpty(),digest=row["sha256"]?.let{it as? String?:error("Invalid digest")})
                    }''')
    change(repository,'''        require(candidate.expectedSha256==null||BranchProviderPackage.sha256(bytes)==candidate.expectedSha256)
        return if(candidate.embedded!=null)''','''        require(candidate.expectedSha256==null||BranchProviderPackage.sha256(bytes)==candidate.expectedSha256)
        if(candidate.descriptor){
            require(candidate.expectedSha256!=null)
            val prepared=BranchSpecialProviderLoader.prepare(candidate.draft.sourceUrl,decode(bytes))
            require(prepared.draft.format==candidate.draft.format&&prepared.draft.type==candidate.draft.type&&
                prepared.draft.website==candidate.draft.website)
            return prepared
        }
        return if(candidate.embedded!=null)''')
    engine=core/'BranchUniversalEngine.kt'
    change(engine,'downloadRepositoryBytes(BranchDirectJsImport.source(url),BranchDirectJsImport.MAX_SOURCE,active)',
        'downloadRepositoryBytes(BranchRepositoryImport.source(url),BranchDirectJsImport.MAX_SOURCE,active)')
    router=core/'BranchSignedCatalogRouter.kt'
    change(router,'access.format.importFormat?.label?:when(access.format)',
        'access.format.importFormat?.label?:BranchAuthorizedHttpBridge.label(access.format)?:when(access.format)')
    change(router,'''                        val urls=raw.mapNotNull{x->allowedUrl(if(x is Map<*,*>)x["url"]else x,lease)}.distinct()
                        payload=mapOf("streams" to urls.map{mapOf("name" to "Branch · ${scope.provider}","title" to t.name,"url" to it)})''','''                        val streams=raw.mapNotNull{x->
                            val fields=x as? Map<*,*>
                            val url=allowedUrl(if(fields!=null)fields["url"]else x,lease)?:return@mapNotNull null
                            // Only bounded display text and approved subtitle origins. Never forward arbitrary headers.
                            buildMap<String,Any>{
                                val provider=BranchAuthorizedHttpBridge.label(access.format)?:"Branch · ${scope.provider}"
                                put("name",safeText(fields?.get("name"),256)?:provider)
                                put("title",safeText(fields?.get("title"),256)?:t.name)
                                put("url",url)
                                safeText(fields?.get("description"),1024)?.let{put("description",it)}
                                val fmt=safeText(fields?.get("format"),16)
                                val audio=safeText(fields?.get("audio"),32)
                                if(fmt!=null || audio!=null){
                                    put("behaviorHints",buildMap<String,Any>{
                                        put("bingeGroup","branch-${scope.provider}-${fmt?:"video"}")
                                        if(fmt in setOf("hls","dash"))put("notWebReady",true)
                                        audio?.let{put("audioLang",it)}
                                    })
                                }
                                val subtitles=(fields?.get("subtitles") as? List<*>)?.take(20).orEmpty().mapNotNull subtitle@{sub->
                                    val entry=sub as? Map<*,*>?:return@subtitle null
                                    val link=allowedUrl(entry["url"],lease)?:return@subtitle null
                                    val lang=safeText(entry["lang"],32)?:return@subtitle null
                                    buildMap<String,Any>{
                                        put("id",PersonalUrl.key(link));put("url",link);put("lang",lang)
                                        safeText(entry["label"],64)?.let{put("label",it)}
                                    }
                                }.distinctBy{it["url"] to it["lang"]}
                                if(subtitles.isNotEmpty())put("subtitles",subtitles)
                            }
                        }.distinctBy{it["url"]}
                        payload=mapOf("streams" to streams)''')
    # Existing source selection filters and store identify the bridge, not a native plugin runtime.
    origins=app/'features/streams/BranchGenesisSources.kt'
    change(origins,'        "luna", "luna-js" -> "Luna"','        "luna", "luna-js", "luna-http" -> "Luna"')
    change(origins,'        "cloudstream", "cloudstream-cs3" -> "CloudStream"','        "cloudstream", "cloudstream-cs3", "cloudstream-http" -> "CloudStream"')
    change(origins,'        "flixclusive" -> "Flixclusive"','        "flixclusive", "flixclusive-http" -> "Flixclusive"')
    store=app/'features/addons/BranchExtensionStore.kt'
    change(store,'                if (group in listOf("All","Vega","Miru","Seanime","Sora","Luna","Mangayomi JS","Branch")) {','''                if (group in listOf("All","CloudStream","Flixclusive","Luna")) {
                    OutlinedButton(onClick = {
                        nativeImport = true; pluginImport = false; tab = "Import Source"
                    }) { Text("Import authorized HTTP bridge") }
                    Text("Requires a publisher-provided Branch JSON descriptor; native APK/CS3/FLX packages are not supported by this bridge.")
                }
                if (group in listOf("All","Vega","Miru","Seanime","Sora","Luna","Mangayomi JS","Branch")) {''')
    change(store,'placeholder = "Explicit HTTPS repository JSON or JS file"','placeholder = "HTTPS provider index, JS file or bridge JSON"')
    change(store,'''                            importUrl = pasted.url
                            importFormat = pasted.format
                            pluginImport = pasted.plugin
                            repositoryInput = if (pasted.plugin) pasted.url else ""
                            tab = "Import Source"
                            message = ""''','''                            val pastedPath = pasted.url.substringBefore('?').lowercase()
                            val nativePackageLink = pastedPath.endsWith(".cs3") || pastedPath.endsWith(".flx")
                            val bridgeDescriptor = !nativePackageLink && pasted.url.startsWith("https://",true) && (
                                (group in listOf("CloudStream","Flixclusive","Luna","Syncler Kosmos","Mangayomi Dart") &&
                                    pastedPath.endsWith(".json") && !pastedPath.endsWith("/manifest.json")) ||
                                (group in listOf("Vega","Miru","Seanime","Sora","Luna","Mangayomi JS","Mangayomi Dart","Syncler Kosmos") &&
                                    (pastedPath.endsWith(".js") || pastedPath.endsWith(".json"))))
                            if (nativePackageLink) {
                                nativeImport = true; pluginImport = false
                                tab = "Import Source"
                                message = "Native .cs3/.flx package link detected. Download the file, then use Inspect native extension (.cs3 / .flx) to review and install it in the isolated runtime."
                            } else if (bridgeDescriptor) {
                                nativeImport = true; pluginImport = false
                                nativeRepositoryInput = pasted.url
                                tab = "Import Source"
                                openNativeRepository(pasted.url,selectSingle = true)
                            } else {
                                nativeImport = false
                                importUrl = pasted.url
                                importFormat = pasted.format
                                pluginImport = pasted.plugin
                                repositoryInput = if (pasted.plugin) pasted.url else ""
                                tab = "Import Source"
                                message = ""
                            }''')
    sourceTests=m/'composeApp/src/commonTest/kotlin/com/nuvio/app/features/streams/BranchGenesisSourcesTest.kt'
    change(sourceTests,'        assertEquals("Syncler Kosmos", BranchGenesisSources.formatName("syncler-kosmos"))','''        assertEquals("Syncler Kosmos", BranchGenesisSources.formatName("syncler-kosmos"))
        assertEquals("CloudStream", BranchGenesisSources.formatName("cloudstream-http"))
        assertEquals("Flixclusive", BranchGenesisSources.formatName("flixclusive-http"))
        assertEquals("Luna", BranchGenesisSources.formatName("luna-http"))''')
    # Pure host-side engine tests, no external API or Android account required.
    gradle=m/'branchEngine/build.gradle.kts'
    change(gradle,'    compileOnly(files("libs/quickjs-api.jar"))','    compileOnly(files("libs/quickjs-api.jar"))\n    testImplementation("junit:junit:4.13.2")')
    tests=m/'branchEngine/src/test/java/com/nuvio/tv/core/universal'
    tests.mkdir(parents=True,exist_ok=True)
    (tests/'BranchAuthorizedHttpBridgeTest.kt').write_text('''package com.nuvio.tv.core.universal

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assert.assertFalse
import org.junit.Test

class BranchAuthorizedHttpBridgeTest {
    private val indexUrl="https://example.invalid/repo/index.json"
    private val descriptorUrl="https://example.invalid/repo/source.json"
    private fun descriptor(format:String) = """{
        "schema":"branch.loader.v1","name":"Test provider","website":"https://api.example.invalid",
        "type":"movie","format":"$format","mediaOrigins":["https://media.example.invalid"],
        "routes":{"CATALOG":"https://api.example.invalid/catalog","SEARCH":"https://api.example.invalid/search",
          "STREAM":"https://api.example.invalid/stream","META":"https://api.example.invalid/meta"}
    }""".trimIndent()

    @Test fun allBridgeFormatsUseRealExtensionAdapterPlan() {
        val registry=BranchRuntimeRegistry(false)
        for(format in BranchAuthorizedHttpBridge.formats){
            val prepared=BranchSpecialProviderLoader.prepare(descriptorUrl,descriptor(format.key))
            val manifest=prepared.manifest
            assertEquals(format,manifest.format)
            assertEquals(BranchRuntimeComponent.HTTP_JSON,manifest.runtime)
            assertTrue(BranchExtensionModule.valid(manifest,prepared.artifact))
            assertNotNull(BranchProviderPackage.canonical(manifest))
            val plan=BranchProviderAdapterRegistry.plan(registry,manifest,prepared.artifact,manifest.origins.toSet(),manifest.operations)
            assertEquals(BranchProviderAdapter.EXTENSION,plan?.adapter)
            assertEquals(listOf("movie"),plan?.catalogTypes)
            assertTrue(BranchOriginPolicy(manifest.origins).permits("https://media.example.invalid/sintel.mp4"))
            assertFalse(BranchOriginPolicy(manifest.origins).permits("https://unapproved.example.invalid/media"))
        }
    }

    @Test fun repositoryIndexChecksDescriptorHashAndIdentity() {
        val bytes=descriptor("cloudstream-http").toByteArray(Charsets.UTF_8)
        val hash=BranchProviderPackage.sha256(bytes)
        val index="""{"branchRepository":1,"providers":[{"name":"Test provider","format":"cloudstream-http",
            "descriptorUrl":"source.json","website":"https://api.example.invalid","type":"movie","sha256":"$hash"}]}"""
        val candidate=BranchRepositoryImport.discover(1,indexUrl,index.toByteArray()).candidates.single()
        assertEquals(BranchNativeFormat.CLOUDSTREAM_HTTP,BranchRepositoryImport.prepare(candidate){
            assertEquals(descriptorUrl,it)
            bytes
        }.manifest.format)
        assertTrue(runCatching{BranchRepositoryImport.prepare(candidate){descriptor("luna-http").toByteArray()}}.isFailure)
    }

    @Test fun changedMediaGrantProducesSeparateReviewedIdentity() {
        val original=BranchSpecialProviderLoader.prepare(descriptorUrl,descriptor("luna-http"))
        val changed=BranchSpecialProviderLoader.prepare(descriptorUrl,descriptor("luna-http")
            .replace("https://media.example.invalid","https://cdn.example.invalid"))
        assertEquals(original.manifest.artifactSha256,changed.manifest.artifactSha256)
        assertTrue(original.manifest.providerId!=changed.manifest.providerId)
    }

    @Test fun refusesCrossOriginRoutesAndMissingOperations() {
        val bad=descriptor("luna-http").replace("https://api.example.invalid/stream","https://other.example.invalid/stream")
        assertTrue(runCatching{BranchSpecialProviderLoader.prepare(descriptorUrl,bad)}.isFailure)
        val series=descriptor("luna-http").replace("movie","series")
        assertTrue(runCatching{BranchSpecialProviderLoader.prepare(descriptorUrl,series)}.isFailure)
    }
}
''',encoding='utf-8')


def integrate_genesis_native_inspection(m):
    """Inspect original native packages, without executing or installing their code."""
    core=m/'branchEngine/src/main/java/com/nuvio/tv/core/universal'
    tests=m/'branchEngine/src/test/java/com/nuvio/tv/core/universal'
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app/features/addons'
    android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app/features/addons'
    ios=m/'composeApp/src/iosMain/kotlin/com/nuvio/app/features/addons'
    for root in (tests,common,android,ios): root.mkdir(parents=True,exist_ok=True)
    (core/'BranchNativePackageInventory.java').write_text('package com.nuvio.tv.core.universal;\n\nimport java.io.ByteArrayInputStream;\nimport java.io.ByteArrayOutputStream;\nimport java.io.IOException;\nimport java.nio.ByteBuffer;\nimport java.nio.ByteOrder;\nimport java.nio.charset.StandardCharsets;\nimport java.security.MessageDigest;\nimport java.util.HashSet;\nimport java.util.Locale;\nimport java.util.Set;\nimport java.util.TreeSet;\nimport java.util.zip.ZipEntry;\nimport java.util.zip.ZipInputStream;\n\n/** Bounded inventory only. Never loads DEX, resources or native libraries. */\npublic final class BranchNativePackageInventory {\n    public static final int MAX_PACKAGE = 8 * 1024 * 1024;\n    private static final int MAX_EXPANDED = 32 * 1024 * 1024;\n    private static final int MAX_DEX = 16 * 1024 * 1024;\n    public final String manifest, sha256;\n    public final Set<String> sdkFamilies;\n    public final int dexCount;\n    public final boolean nativeLibraries, bundledSdk;\n    private final Set<String> classes;\n\n    private BranchNativePackageInventory(String manifest, String sha256, Set<String> families,\n            int dexCount, boolean nativeLibraries, boolean bundledSdk, Set<String> classes) {\n        this.manifest = manifest;\n        this.sha256 = sha256;\n        this.sdkFamilies = java.util.Collections.unmodifiableSet(families);\n        this.dexCount = dexCount;\n        this.nativeLibraries = nativeLibraries;\n        this.bundledSdk = bundledSdk;\n        this.classes = classes;\n    }\n\n    public boolean definesEntrypoint(String name) {\n        return classes.contains("L" + name.replace(\'.\', \'/\') + ";");\n    }\n\n    public static BranchNativePackageInventory inspect(byte[] archive) throws Exception {\n        require(archive != null && archive.length > 0 && archive.length <= MAX_PACKAGE, "Package size out of range");\n        Set<String> names = new HashSet<>(), classes = new HashSet<>(), families = new TreeSet<>();\n        int count = 0, total = 0, dexCount = 0;\n        boolean libs = false, bundled = false;\n        String manifest = null;\n        try (ZipInputStream zip = new ZipInputStream(new ByteArrayInputStream(archive))) {\n            ZipEntry entry;\n            byte[] buf = new byte[8192];\n            while ((entry = zip.getNextEntry()) != null) {\n                String name = entry.getName();\n                require(++count <= 256 && safePath(name) && names.add(name), "Invalid or duplicate archive entry");\n                boolean isManifest = name.equals("manifest.json");\n                boolean isDex = name.matches("classes([2-9]|[1-9][0-9]+)?[.]dex");\n                if (name.toLowerCase(Locale.ROOT).endsWith(".so")) libs = true;\n                int cap = isManifest ? 65536 : isDex ? MAX_DEX : MAX_EXPANDED;\n                ByteArrayOutputStream kept = isManifest || isDex ? new ByteArrayOutputStream() : null;\n                int size = 0, n;\n                while ((n = zip.read(buf)) != -1) {\n                    require(n > 0 && n <= cap - size && n <= MAX_EXPANDED - total, "Archive expansion limit exceeded");\n                    total += n; size += n;\n                    if (kept != null) kept.write(buf, 0, n);\n                }\n                zip.closeEntry();\n                if (isManifest) {\n                    require(!entry.isDirectory() && size > 0, "Missing manifest");\n                    manifest = new String(kept.toByteArray(), StandardCharsets.UTF_8);\n                } else if (isDex) {\n                    require(!entry.isDirectory() && ++dexCount <= 8, "Invalid DEX inventory");\n                    bundled |= inspectDex(kept.toByteArray(), classes, families);\n                }\n            }\n        }\n        require(manifest != null && names.contains("classes.dex") && dexCount > 0, "Expected manifest.json and classes.dex");\n        byte[] digest = MessageDigest.getInstance("SHA-256").digest(archive);\n        StringBuilder hex = new StringBuilder(64);\n        for (byte b : digest) hex.append(String.format(Locale.ROOT, "%02x", b & 255));\n        return new BranchNativePackageInventory(manifest, hex.toString(), families, dexCount, libs, bundled, classes);\n    }\n\n    private static boolean safePath(String name) {\n        if (name.length() == 0 || name.length() > 240 || name.startsWith("/") || name.contains("\\\\") || name.contains(":")) return false;\n        for (int i = 0; i < name.length(); i++) if (Character.isISOControl(name.charAt(i))) return false;\n        String[] parts = name.split("/", -1);\n        for (int i = 0; i < parts.length; i++)\n            if (parts[i].equals("..") || parts[i].equals(".") || (parts[i].isEmpty() && i != parts.length-1)) return false;\n        return true;\n    }\n\n    private static boolean inspectDex(byte[] dex, Set<String> classes, Set<String> families) throws IOException {\n        require(dex.length >= 112, "Truncated DEX");\n        String magic = new String(dex, 0, 7, StandardCharsets.US_ASCII);\n        require(dex[7] == 0 && magic.matches("dex\\n(035|037|038|039|040)"), "Unsupported DEX version");\n        ByteBuffer b = ByteBuffer.wrap(dex).order(ByteOrder.LITTLE_ENDIAN);\n        require(b.getInt(32) == dex.length && b.getInt(36) == 112 && b.getInt(40) == 0x12345678, "Invalid DEX header");\n        int strings = b.getInt(56), stringOff = b.getInt(60);\n        int types = b.getInt(64), typeOff = b.getInt(68);\n        int defs = b.getInt(96), defOff = b.getInt(100);\n        table(dex, strings, stringOff, 4, 200000);\n        table(dex, types, typeOff, 4, 65536);\n        table(dex, defs, defOff, 32, 20000);\n        String[] descriptors = new String[types];\n        int descriptorChars = 0;\n        for (int i = 0; i < types; i++) {\n            int idx = b.getInt(typeOff + i * 4);\n            require(idx >= 0 && idx < strings, "Invalid DEX string reference");\n            String descriptor = string(dex, b.getInt(stringOff + idx * 4));\n            descriptorChars += descriptor.length();\n            require(descriptorChars <= 2 * 1024 * 1024, "DEX type inventory too large");\n            descriptors[i] = descriptor;\n            int start = 0; while (start < descriptor.length() && descriptor.charAt(start) == \'[\') start++;\n            String family = family(descriptor.substring(start));\n            if (family != null) families.add(family);\n        }\n        boolean bundled = false;\n        for (int i = 0; i < defs; i++) {\n            int idx = b.getInt(defOff + i * 32);\n            require(idx >= 0 && idx < types && classes.size() < 20000, "Invalid or excessive class definitions");\n            String descriptor = descriptors[idx];\n            require(descriptor.startsWith("L") && descriptor.endsWith(";") && classes.add(descriptor), "Invalid or duplicate DEX class");\n            String family = family(descriptor);\n            bundled |= "CloudStream SDK".equals(family) || "Flixclusive SDK".equals(family);\n        }\n        return bundled;\n    }\n\n    private static String family(String d) {\n        if (d.startsWith("Lcom/lagradost/cloudstream3/")) return "CloudStream SDK";\n        if (d.startsWith("Lcom/flixclusive/")) return "Flixclusive SDK";\n        if (d.startsWith("Landroid/") || d.startsWith("Landroidx/")) return "Android APIs";\n        return null;\n    }\n\n    private static String string(byte[] dex, int off) throws IOException {\n        require(off >= 112 && off < dex.length, "Invalid DEX string offset");\n        int bytes = 0;\n        while (true) {\n            require(off < dex.length && ++bytes <= 5, "Invalid DEX string length");\n            int value = dex[off++] & 255;\n            if ((value & 128) == 0) break;\n        }\n        int end = off;\n        while (end < dex.length && dex[end] != 0 && end - off <= 1024) end++;\n        require(end < dex.length && dex[end] == 0 && end - off <= 1024, "Invalid DEX type descriptor");\n        return new String(dex, off, end - off, StandardCharsets.UTF_8);\n    }\n\n    private static void table(byte[] dex, int count, int offset, int stride, int max) throws IOException {\n        require(count >= 0 && count <= max && (count == 0 ? offset == 0 :\n                offset >= 112 && offset <= dex.length && (long)count * stride <= dex.length - offset), "Invalid DEX table");\n    }\n\n    private static void require(boolean condition, String message) throws IOException {\n        if (!condition) throw new IOException(message);\n    }\n}\n',encoding='utf-8')
    (common/'BranchNativeInspection.kt').write_text('package com.nuvio.app.features.addons\n\nimport androidx.compose.runtime.Composable\n\n@Composable\ninternal expect fun rememberBranchNativeInspector(onResult: (String) -> Unit): () -> Unit\n',encoding='utf-8')
    (android/'BranchNativeInspection.kt').write_text('package com.nuvio.app.features.addons\n\nimport androidx.activity.compose.rememberLauncherForActivityResult\nimport androidx.activity.result.contract.ActivityResultContracts\nimport androidx.compose.runtime.*\nimport androidx.compose.ui.platform.LocalContext\nimport com.nuvio.tv.core.universal.BranchNativePackageInventory\nimport kotlinx.coroutines.CancellationException\nimport kotlinx.coroutines.Dispatchers\nimport kotlinx.coroutines.launch\nimport kotlinx.coroutines.withContext\nimport org.json.JSONObject\n\ninternal fun describeBranchNativePackage(bytes: ByteArray): String {\n    val inventory = BranchNativePackageInventory.inspect(bytes)\n    val manifest = JSONObject(inventory.manifest)\n    val cloud = manifest.has("pluginClassName")\n    val flix = manifest.has("providerClassName")\n    require(cloud != flix) { "Unrecognized or ambiguous native extension manifest" }\n    val ecosystem = if (cloud) "CloudStream (.cs3)" else "Flixclusive (.flx)"\n    val entrypoint = manifest.optString(if (cloud) "pluginClassName" else "providerClassName")\n    require(entrypoint.length <= 240 && entrypoint.matches(Regex("[A-Za-z_$][A-Za-z0-9_$]*(\\\\.[A-Za-z_$][A-Za-z0-9_$]*)+"))) {\n        "Invalid native extension entrypoint"\n    }\n    require(inventory.definesEntrypoint(entrypoint)) { "Manifest entrypoint not found in package DEX" }\n    val name = manifest.opt("name")\n    require(name is String && name.isNotBlank() && name.length <= 200) { "Invalid extension name" }\n    if (cloud) {\n        require(manifest.opt("version") is Number) { "Missing CloudStream version" }\n    } else {\n        require(manifest.opt("id") is String && manifest.optString("id").isNotBlank() &&\n            manifest.opt("versionCode") is Number && manifest.opt("versionName") is String) { "Missing Flixclusive provider metadata" }\n    }\n    val version = manifest.optString(if (cloud) "version" else "versionName").take(80)\n    return buildString {\n        appendLine("$name · $version")\n        appendLine("Format: $ecosystem")\n        appendLine("Entrypoint: $entrypoint")\n        appendLine("DEX files: ${inventory.dexCount}")\n        appendLine("SDK references: ${inventory.sdkFamilies.joinToString().ifBlank { "None identified" }}")\n        appendLine("Resources requested: ${manifest.optBoolean("requiresResources")}")\n        appendLine("Native libraries: ${inventory.nativeLibraries}")\n        appendLine("SDK namespace definitions: ${inventory.bundledSdk}")\n        appendLine("SHA-256: ${inventory.sha256}")\n        append("Inspection only. Not installed or executed. A compatible, isolated SDK runtime is still required.")\n    }\n}\n\n@Composable\ninternal actual fun rememberBranchNativeInspector(onResult: (String) -> Unit): () -> Unit {\n    val context = LocalContext.current\n    val scope = rememberCoroutineScope()\n    val callback = rememberUpdatedState(onResult)\n    var busy by remember { mutableStateOf(false) }\n    val launcher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->\n        if (uri != null && !busy) {\n            busy = true\n            scope.launch {\n                try {\n                    val report = withContext(Dispatchers.IO) {\n                        val bytes = requireNotNull(context.contentResolver.openInputStream(uri)) { "Cannot open package" }.use { input ->\n                            val out = java.io.ByteArrayOutputStream()\n                            val buffer = ByteArray(8192)\n                            while (true) {\n                                val count = input.read(buffer)\n                                if (count == -1) break\n                                require(count > 0 && count <= BranchNativePackageInventory.MAX_PACKAGE - out.size()) { "Package exceeds 8 MiB inspection limit" }\n                                out.write(buffer, 0, count)\n                            }\n                            out.toByteArray()\n                        }\n                        describeBranchNativePackage(bytes)\n                    }\n                    callback.value(report)\n                } catch (e: CancellationException) { throw e }\n                catch (e: Exception) {\n                    callback.value("Inspection failed. Package was not installed.\\n" + (e.message ?: "Invalid package").take(200))\n                } finally { busy = false }\n            }\n        }\n    }\n    return { if (!busy) launcher.launch(arrayOf("*/*")) }\n}\n',encoding='utf-8')
    (ios/'BranchNativeInspection.kt').write_text('package com.nuvio.app.features.addons\n\nimport androidx.compose.runtime.Composable\n\n@Composable\ninternal actual fun rememberBranchNativeInspector(onResult: (String) -> Unit): () -> Unit =\n    { onResult("Native extension inspection is available only on Branch Mobile for Android.") }\n',encoding='utf-8')
    (tests/'BranchNativePackageInventoryTest.java').write_text('package com.nuvio.tv.core.universal;\n\nimport java.io.ByteArrayOutputStream;\nimport java.nio.ByteBuffer;\nimport java.nio.ByteOrder;\nimport java.nio.charset.StandardCharsets;\nimport java.util.zip.ZipEntry;\nimport java.util.zip.ZipOutputStream;\nimport java.io.IOException;\n\n/** Synthetic table inventory fixture, not executable bytecode. */\npublic final class BranchNativePackageInventoryTest {\n    static byte[] dex() {\n        String[] names = {"Lsample/Extension;", "Lcom/lagradost/cloudstream3/plugins/BasePlugin;"};\n        ByteBuffer b = ByteBuffer.allocate(256).order(ByteOrder.LITTLE_ENDIAN);\n        b.put("dex\\n035".getBytes(StandardCharsets.US_ASCII)).put((byte)0);\n        b.putInt(32,256).putInt(36,112).putInt(40,0x12345678);\n        b.putInt(56,2).putInt(60,112).putInt(64,2).putInt(68,120).putInt(96,1).putInt(100,128);\n        b.putInt(120,0).putInt(124,1).putInt(128,0);\n        int off=160;\n        for(int i=0;i<names.length;i++){\n            byte[] s=names[i].getBytes(StandardCharsets.US_ASCII);\n            b.putInt(112+i*4,off); b.position(off); b.put((byte)s.length).put(s).put((byte)0); off=b.position();\n        }\n        return b.array();\n    }\n    static byte[] zip(String name, byte[] d, boolean so) throws Exception {\n        ByteArrayOutputStream out = new ByteArrayOutputStream();\n        try(ZipOutputStream z=new ZipOutputStream(out)){\n            z.putNextEntry(new ZipEntry(name)); z.write("{}".getBytes(StandardCharsets.UTF_8)); z.closeEntry();\n            z.putNextEntry(new ZipEntry("classes.dex")); z.write(d); z.closeEntry();\n            if(so){z.putNextEntry(new ZipEntry("lib/arm64-v8a/libx.so"));z.write(1);z.closeEntry();}\n        }\n        return out.toByteArray();\n    }\n    static void check(boolean value) { if(!value) throw new AssertionError(); }\n    static void reject(byte[] bytes) throws Exception {\n        try { BranchNativePackageInventory.inspect(bytes); } catch(IOException e){return;}\n        throw new AssertionError("expected rejection");\n    }\n    @org.junit.Test public void inventoryChecks() throws Exception { main(new String[0]); }\n    public static void main(String[] args) throws Exception {\n        BranchNativePackageInventory a=BranchNativePackageInventory.inspect(zip("manifest.json",dex(),false));\n        check(a.definesEntrypoint("sample.Extension") && !a.definesEntrypoint("sample.Missing"));\n        check(a.dexCount==1 && a.sdkFamilies.contains("CloudStream SDK") && a.sha256.length()==64 && !a.bundledSdk);\n        check(BranchNativePackageInventory.inspect(zip("manifest.json",dex(),true)).nativeLibraries);\n        reject(zip("../manifest.json",dex(),false));\n        reject(zip("manifest.json",new byte[32],false));\n        byte[] invalid=dex(); ByteBuffer.wrap(invalid).order(ByteOrder.LITTLE_ENDIAN).putInt(60,Integer.MAX_VALUE);\n        reject(zip("manifest.json",invalid,false));\n        reject(zip("other.json",dex(),false));\n        reject(new byte[BranchNativePackageInventory.MAX_PACKAGE+1]);\n        System.out.println("Native inventory: 8 checks passed");\n    }\n}\n',encoding='utf-8')
    store=common/'BranchExtensionStore.kt'
    change(store,'    var repositoryInput by rememberSaveable { mutableStateOf("") }','''    var repositoryInput by rememberSaveable { mutableStateOf("") }
    var nativeInspection by remember { mutableStateOf<String?>(null) }
    val inspectNativePackage = rememberBranchNativeInspector { nativeInspection = it }''')
    change(store,'            "Import Source" -> {','''            "Import Source" -> {
                OutlinedButton(enabled = !installBusy, onClick = inspectNativePackage) {
                    Text("Inspect native extension (.cs3 / .flx)")
                }''')
    change(store,'    review?.let { entry ->','''    nativeInspection?.let { report ->
        AlertDialog(onDismissRequest = { nativeInspection = null },
            title = { Text("Native extension compatibility") },
            text = { Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) { Text(report) } },
            confirmButton = { TextButton(onClick = { nativeInspection = null }) { Text("Done") } })
    }
    review?.let { entry ->''')


def integrate_genesis_native_sdk_runtime(m):
    """Integrate isolated Android Native SDK runtime, CloudStream/Flixclusive shims, and provider adapters."""
    core=m/'branchEngine/src/main/java/com/nuvio/tv/core/universal'
    compat=m/'branchEngine/src/main/java'
    tests=m/'branchEngine/src/test/java/com/nuvio/tv/core/universal'
    common=m/'composeApp/src/commonMain/kotlin/com/nuvio/app'
    android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'
    ios=m/'composeApp/src/iosMain/kotlin/com/nuvio/app'

    # 1. Register isolated native SDK formats and shared capability list
    forms=core/'BranchUniversalCore.kt'
    change(forms,'        fun find(key: String?) = keys[key]','''        fun find(key: String?) = keys[key] ?: when(key) {
            "mangayomi-dart" -> BRANCH_DART
            "cloudstream" -> CLOUDSTREAM_NATIVE
            "flixclusive" -> FLIXCLUSIVE_NATIVE
            "luna" -> LUNA_HTTP
            else -> null
        }''')
    change(forms,'    CLOUDSTREAM_HTTP("cloudstream-http",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series"),null),','''    CLOUDSTREAM_NATIVE("cloudstream-native",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series"),null),
    FLIXCLUSIVE_NATIVE("flixclusive-native",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series"),null),
    CLOUDSTREAM_HTTP("cloudstream-http",BranchRuntimeFamily.EXTENSION_PROVIDER,setOf("movie","series"),null),''')

    (core/'BranchAuthorizedNativeSdk.kt').write_text('''package com.nuvio.tv.core.universal

internal object BranchAuthorizedNativeSdk {
    val formats = setOf(BranchNativeFormat.CLOUDSTREAM_NATIVE, BranchNativeFormat.FLIXCLUSIVE_NATIVE)

    fun label(format: BranchNativeFormat): String? = when (format) {
        BranchNativeFormat.CLOUDSTREAM_NATIVE -> "CloudStream Native SDK (Isolated)"
        BranchNativeFormat.FLIXCLUSIVE_NATIVE -> "Flixclusive Native SDK (Isolated)"
        else -> null
    }

    fun ecosystem(format: BranchNativeFormat): String? = when (format) {
        BranchNativeFormat.CLOUDSTREAM_NATIVE -> "cloudstream"
        BranchNativeFormat.FLIXCLUSIVE_NATIVE -> "flixclusive"
        else -> null
    }
}
''',encoding='utf-8')

    # 2. Extend BranchExtensionModule to validate and plan BRANCH-NATIVE-SDK-1 descriptors
    extension=core/'BranchExtensionRuntime.kt'
    change(extension,'        data class Stremio(val base:String,val catalog:String,val search:Boolean,val skip:Boolean):Adapter','''        data class Stremio(val base:String,val catalog:String,val search:Boolean,val skip:Boolean):Adapter
        data class NativeSdk(val ecosystem:String,val entrypoint:String,val sha256:String,val origins:List<String>,val type:String):Adapter''')
    change(extension,'            is Adapter.Stremio->if(op in supported(type,a))a.base else null','''            is Adapter.Stremio->if(op in supported(type,a))a.base else null
            is Adapter.NativeSdk->if(op in nativeOps(type))a.origins.firstOrNull() else null''')
    change(extension,'        fun origins()=adapters.flatMap{(_,a)->when(a){is Adapter.Rest->a.routes.values;is Adapter.Stremio->listOf(a.base)}}.map{BranchOriginPolicy.origin(BranchOriginPolicy.http(it))}.toSet()','        fun origins()=adapters.flatMap{(_,a)->when(a){is Adapter.Rest->a.routes.values;is Adapter.Stremio->listOf(a.base);is Adapter.NativeSdk->a.origins}}.map{BranchOriginPolicy.origin(BranchOriginPolicy.http(it))}.toSet()')
    change(extension,'        val operations get()=adapters.flatMap{(t,a)->when(a){is Adapter.Rest->a.routes.keys;is Adapter.Stremio->supported(t,a)}}.toSet()','        val operations get()=adapters.flatMap{(t,a)->when(a){is Adapter.Rest->a.routes.keys;is Adapter.Stremio->supported(t,a);is Adapter.NativeSdk->nativeOps(t)}}.toSet()')
    change(extension,'                is BranchExtensionModule.Adapter.Stremio->stremio(it,a,request)','''                is BranchExtensionModule.Adapter.Stremio->stremio(it,a,request)
                is BranchExtensionModule.Adapter.NativeSdk->error("Native SDK execution is handled by the isolated worker")''')
    change(extension,'    private fun supported(type:String,a:Adapter.Stremio)=setOf(BranchProviderOperation.CATALOG,BranchProviderOperation.META,BranchProviderOperation.STREAM)+','''    private fun nativeOps(type:String)=setOf(BranchProviderOperation.CATALOG,BranchProviderOperation.SEARCH,BranchProviderOperation.META,BranchProviderOperation.STREAM)+
        (if(type=="series")setOf(BranchProviderOperation.EPISODES)else emptySet())
    private fun supported(type:String,a:Adapter.Stremio)=setOf(BranchProviderOperation.CATALOG,BranchProviderOperation.META,BranchProviderOperation.STREAM)+''')
    change(extension,'        require(lines.first()==HEADER&&lines.size in 2..21)','''        if(lines.first()=="BRANCH-NATIVE-SDK-1"){
            require(lines.size in 5..16)
            var ecosystem="";var entrypoint="";var sha256=""
            val origins=linkedSetOf<String>();val mediaTypes=linkedSetOf<String>()
            for(line in lines.drop(1)){
                val p=line.split('\\t');require(p.size==2)
                when(p[0]){
                    "ecosystem"->{require(ecosystem.isEmpty()&&p[1] in setOf("cloudstream","flixclusive"));ecosystem=p[1]}
                    "entrypoint"->{require(entrypoint.isEmpty()&&p[1].length<=240&&p[1].matches(Regex("[A-Za-z_$][A-Za-z0-9_$]*(\\\\.[A-Za-z_$][A-Za-z0-9_$]*)+")));entrypoint=p[1]}
                    "sha256"->{require(sha256.isEmpty()&&p[1].matches(Regex("[0-9a-f]{64}")));sha256=p[1]}
                    "origin"->{val u=BranchOriginPolicy.http(p[1]);require(u.scheme=="https"&&p[1]==BranchOriginPolicy.origin(u)&&origins.size<8);origins.add(p[1])}
                    "type"->{require(p[1] in setOf("movie","series"));mediaTypes.add(p[1])}
                    else->error("Unknown native SDK descriptor field")
                }
            }
            require(ecosystem.isNotEmpty()&&entrypoint.isNotEmpty()&&sha256.isNotEmpty()&&origins.isNotEmpty()&&mediaTypes.isNotEmpty())
            val sdk=Adapter.NativeSdk(ecosystem,entrypoint,sha256,origins.toList(),"")
            return Module(mediaTypes.associateWith{t->sdk.copy(type=t)})
        }
        require(lines.first()==HEADER&&lines.size in 2..21)''')
    change(extension,'        if(m.format in BranchAuthorizedHttpBridge.formats && module.mediaTypes.any{module.adapter(it) !is Adapter.Rest})return false','''        if(m.format in BranchAuthorizedHttpBridge.formats && module.mediaTypes.any{module.adapter(it) !is Adapter.Rest})return false
        if(m.format in BranchAuthorizedNativeSdk.formats && module.mediaTypes.any{val a=module.adapter(it);a !is Adapter.NativeSdk||a.ecosystem!=BranchAuthorizedNativeSdk.ecosystem(m.format)})return false''')

    # 3. Bounded IPC wire protocol for Isolated Native SDK worker (Java for standalone unit verification + Kotlin interop)
    (core/'BranchIsolatedNativeSdkWire.java').write_text('''package com.nuvio.tv.core.universal;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;

/** Bounded binary IPC framing for the isolated native SDK worker process. */
public final class BranchIsolatedNativeSdkWire {
    public static final int MAX_PACKAGE = BranchNativePackageInventory.MAX_PACKAGE;
    public static final int MAX_START = MAX_PACKAGE + 8192;
    public static final int MAX_FETCH = 65536;
    public static final int MAX_REPLY = 4 * 1024 * 1024;
    public static final int MAX_RESULT = 2 * 1024 * 1024;
    private static final int MAGIC = 0x424E5331; // BNS1

    public static final class Start {
        public final UUID id;
        public final String ecosystem, entrypoint, operation, type, query, ref, episode;
        public final int page;
        public final byte[] packageBytes;
        public Start(UUID id, String ecosystem, String entrypoint, String operation, String type,
                String query, String ref, String episode, int page, byte[] packageBytes) {
            this.id = id; this.ecosystem = ecosystem; this.entrypoint = entrypoint;
            this.operation = operation; this.type = type; this.query = query;
            this.ref = ref; this.episode = episode; this.page = page; this.packageBytes = packageBytes;
        }
    }

    public static final class Fetch {
        public final UUID id;
        public final int seq;
        public final String url, method, body;
        public final Map<String, String> headers;
        public Fetch(UUID id, int seq, String url, String method, Map<String, String> headers, String body) {
            this.id = id; this.seq = seq; this.url = url; this.method = method;
            this.headers = Collections.unmodifiableMap(new LinkedHashMap<>(headers));
            this.body = body;
        }
    }

    public static final class Reply {
        public final UUID id;
        public final int seq, status;
        public final String url;
        public final Map<String, String> headers;
        public final byte[] body;
        public Reply(UUID id, int seq, int status, String url, Map<String, String> headers, byte[] body) {
            this.id = id; this.seq = seq; this.status = status; this.url = url;
            this.headers = Collections.unmodifiableMap(new LinkedHashMap<>(headers));
            this.body = body;
        }
    }

    public static final class Result {
        public final UUID id;
        public final boolean ok;
        public final String payloadJson, error;
        public Result(UUID id, boolean ok, String payloadJson, String error) {
            this.id = id; this.ok = ok; this.payloadJson = payloadJson; this.error = error;
        }
    }

    public static byte[] encodeStart(Start s) throws IOException {
        if (s.packageBytes == null || s.packageBytes.length == 0 || s.packageBytes.length > MAX_PACKAGE)
            throw new IOException("Package size out of range");
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (DataOutputStream d = new DataOutputStream(out)) {
            d.writeInt(MAGIC); d.writeByte(1);
            d.writeLong(s.id.getMostSignificantBits()); d.writeLong(s.id.getLeastSignificantBits());
            writeStr(d, s.ecosystem, 32); writeStr(d, s.entrypoint, 240);
            writeStr(d, s.operation, 32); writeStr(d, s.type, 16);
            writeStr(d, s.query, 256); writeStr(d, s.ref, 2048);
            writeStr(d, s.episode, 2048); d.writeInt(s.page);
            d.writeInt(s.packageBytes.length); d.write(s.packageBytes);
        }
        byte[] bytes = out.toByteArray();
        if (bytes.length > MAX_START) throw new IOException("Start frame too large");
        return bytes;
    }

    public static Start decodeStart(byte[] bytes) throws IOException {
        if (bytes == null || bytes.length > MAX_START) throw new IOException("Invalid start frame");
        try (DataInputStream d = new DataInputStream(new ByteArrayInputStream(bytes))) {
            if (d.readInt() != MAGIC || d.readByte() != 1) throw new IOException("Bad start header");
            UUID id = new UUID(d.readLong(), d.readLong());
            String eco = readStr(d, 32), entry = readStr(d, 240), op = readStr(d, 32), type = readStr(d, 16);
            String query = readStr(d, 256), ref = readStr(d, 2048), ep = readStr(d, 2048);
            int page = d.readInt();
            int len = d.readInt();
            if (len <= 0 || len > MAX_PACKAGE || len > d.available()) throw new IOException("Invalid package length");
            byte[] pkg = new byte[len]; d.readFully(pkg);
            if (d.read() != -1) throw new IOException("Trailing start bytes");
            return new Start(id, eco, entry, op, type, query, ref, ep, page, pkg);
        }
    }

    public static byte[] encodeFetch(Fetch f) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (DataOutputStream d = new DataOutputStream(out)) {
            d.writeInt(MAGIC); d.writeByte(2);
            d.writeLong(f.id.getMostSignificantBits()); d.writeLong(f.id.getLeastSignificantBits());
            d.writeInt(f.seq); writeStr(d, f.url, 4096); writeStr(d, f.method, 16);
            if (f.headers.size() > 32) throw new IOException("Too many headers");
            d.writeInt(f.headers.size());
            for (Map.Entry<String, String> e : f.headers.entrySet()) {
                writeStr(d, e.getKey(), 128); writeStr(d, e.getValue(), 2048);
            }
            writeStr(d, f.body == null ? "" : f.body, 32768);
        }
        byte[] bytes = out.toByteArray();
        if (bytes.length > MAX_FETCH) throw new IOException("Fetch frame too large");
        return bytes;
    }

    public static Fetch decodeFetch(byte[] bytes) throws IOException {
        if (bytes == null || bytes.length > MAX_FETCH) throw new IOException("Invalid fetch frame");
        try (DataInputStream d = new DataInputStream(new ByteArrayInputStream(bytes))) {
            if (d.readInt() != MAGIC || d.readByte() != 2) throw new IOException("Bad fetch header");
            UUID id = new UUID(d.readLong(), d.readLong());
            int seq = d.readInt();
            String url = readStr(d, 4096), method = readStr(d, 16);
            int hc = d.readInt();
            if (hc < 0 || hc > 32) throw new IOException("Invalid header count");
            Map<String, String> headers = new LinkedHashMap<>();
            for (int i = 0; i < hc; i++) headers.put(readStr(d, 128), readStr(d, 2048));
            String body = readStr(d, 32768);
            if (d.read() != -1) throw new IOException("Trailing fetch bytes");
            return new Fetch(id, seq, url, method, headers, body.isEmpty() ? null : body);
        }
    }

    public static byte[] encodeReply(Reply r) throws IOException {
        if (r.body == null || r.body.length > MAX_REPLY) throw new IOException("Reply body too large");
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (DataOutputStream d = new DataOutputStream(out)) {
            d.writeInt(MAGIC); d.writeByte(3);
            d.writeLong(r.id.getMostSignificantBits()); d.writeLong(r.id.getLeastSignificantBits());
            d.writeInt(r.seq); d.writeInt(r.status); writeStr(d, r.url, 4096);
            if (r.headers.size() > 64) throw new IOException("Too many reply headers");
            d.writeInt(r.headers.size());
            for (Map.Entry<String, String> e : r.headers.entrySet()) {
                writeStr(d, e.getKey(), 128); writeStr(d, e.getValue(), 2048);
            }
            d.writeInt(r.body.length); d.write(r.body);
        }
        return out.toByteArray();
    }

    public static Reply decodeReply(byte[] bytes) throws IOException {
        if (bytes == null || bytes.length > MAX_REPLY + 65536) throw new IOException("Invalid reply frame");
        try (DataInputStream d = new DataInputStream(new ByteArrayInputStream(bytes))) {
            if (d.readInt() != MAGIC || d.readByte() != 3) throw new IOException("Bad reply header");
            UUID id = new UUID(d.readLong(), d.readLong());
            int seq = d.readInt(), status = d.readInt();
            String url = readStr(d, 4096);
            int hc = d.readInt();
            if (hc < 0 || hc > 64) throw new IOException("Invalid reply header count");
            Map<String, String> headers = new LinkedHashMap<>();
            for (int i = 0; i < hc; i++) headers.put(readStr(d, 128), readStr(d, 2048));
            int len = d.readInt();
            if (len < 0 || len > MAX_REPLY || len > d.available()) throw new IOException("Invalid reply body length");
            byte[] body = new byte[len]; d.readFully(body);
            if (d.read() != -1) throw new IOException("Trailing reply bytes");
            return new Reply(id, seq, status, url, headers, body);
        }
    }

    public static byte[] encodeResult(Result r) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (DataOutputStream d = new DataOutputStream(out)) {
            d.writeInt(MAGIC); d.writeByte(4);
            d.writeLong(r.id.getMostSignificantBits()); d.writeLong(r.id.getLeastSignificantBits());
            d.writeBoolean(r.ok);
            writeStr(d, r.payloadJson == null ? "" : r.payloadJson, MAX_RESULT);
            writeStr(d, r.error == null ? "" : r.error, 512);
        }
        byte[] bytes = out.toByteArray();
        if (bytes.length > MAX_RESULT + 1024) throw new IOException("Result frame too large");
        return bytes;
    }

    public static Result decodeResult(byte[] bytes) throws IOException {
        if (bytes == null || bytes.length > MAX_RESULT + 1024) throw new IOException("Invalid result frame");
        try (DataInputStream d = new DataInputStream(new ByteArrayInputStream(bytes))) {
            if (d.readInt() != MAGIC || d.readByte() != 4) throw new IOException("Bad result header");
            UUID id = new UUID(d.readLong(), d.readLong());
            boolean ok = d.readBoolean();
            String payload = readStr(d, MAX_RESULT), err = readStr(d, 512);
            if (d.read() != -1) throw new IOException("Trailing result bytes");
            return new Result(id, ok, payload, err);
        }
    }

    private static void writeStr(DataOutputStream d, String s, int max) throws IOException {
        byte[] b = (s == null ? "" : s).getBytes(StandardCharsets.UTF_8);
        if (b.length > max) throw new IOException("String exceeds limit");
        d.writeInt(b.length); d.write(b);
    }

    private static String readStr(DataInputStream d, int max) throws IOException {
        int n = d.readInt();
        if (n < 0 || n > max || n > d.available()) throw new IOException("Invalid string length");
        byte[] b = new byte[n]; d.readFully(b);
        return new String(b, StandardCharsets.UTF_8);
    }
}
''',encoding='utf-8')

    # 4. CloudStream & Flixclusive SDK compatibility shims (loaded inside the isolated worker process)
    cs_dir=compat/'com/lagradost/cloudstream3'
    (cs_dir/'plugins').mkdir(parents=True,exist_ok=True)
    (cs_dir/'BranchCloudStreamCompat.kt').write_text('''package com.lagradost.cloudstream3

import android.util.Base64
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken
import com.nuvio.tv.core.universal.BranchNativeSdkHttpBridge
import java.net.URI
import java.net.URLEncoder
import java.util.EnumSet

enum class TvType { Movie, TvSeries, Anime, AnimeMovie, OVA, Cartoon, AsianDrama, Documentary, Live, Others }
enum class DubStatus { None, Subbed, Dubbed }
enum class ShowStatus { Completed, Ongoing }
enum class ExtractorLinkType { VIDEO, M3U8, DASH, TORRENT }
enum class Qualities(val value: Int) {
    Unknown(0), P144(144), P240(240), P360(360), P480(480), P720(720), P1080(1080), P1440(1440), P2160(2160)
}

data class NiceResponse(
    val code: Int,
    val url: String,
    val text: String,
    val headers: Map<String, String> = emptyMap()
) {
    val isSuccessful: Boolean get() = code in 200..299
    val body: String get() = text
    inline fun <reified T> parsed(): T = AppUtils.parseJson(text)
    inline fun <reified T> parsedSafe(): T? = AppUtils.tryParseJson(text)
}

object AppUtils {
    val gson = Gson()
    inline fun <reified T> parseJson(text: String): T =
        gson.fromJson(text, object : TypeToken<T>() {}.type)
    inline fun <reified T> tryParseJson(text: String): T? =
        runCatching { parseJson<T>(text) }.getOrNull()
}

fun base64Decode(str: String): String =
    String(Base64.decode(str, Base64.DEFAULT), Charsets.UTF_8)

fun base64Encode(bytes: ByteArray): String =
    Base64.encodeToString(bytes, Base64.NO_WRAP)

object app {
    private fun appendParams(url: String, params: Map<String, String>): String {
        if (params.isEmpty()) return url
        val q = params.entries.joinToString("&") { (k, v) ->
            URLEncoder.encode(k, "UTF-8") + "=" + URLEncoder.encode(v, "UTF-8")
        }
        return if ('?' in url) "$url&$q" else "$url?$q"
    }

    private fun mergeHeaders(headers: Map<String, String>, referer: String?, cookies: Map<String, String>): Map<String, String> {
        if (referer.isNullOrBlank() && cookies.isEmpty()) return headers
        return buildMap {
            putAll(headers)
            if (!referer.isNullOrBlank()) put("Referer", referer)
            if (cookies.isNotEmpty()) put("Cookie", cookies.entries.joinToString("; ") { "${it.key}=${it.value}" })
        }
    }

    fun get(
        url: String,
        headers: Map<String, String> = emptyMap(),
        referer: String? = null,
        params: Map<String, String> = emptyMap(),
        cookies: Map<String, String> = emptyMap(),
        allowRedirects: Boolean = true,
        timeout: Long = 15L
    ): NiceResponse = BranchNativeSdkHttpBridge.request("GET", appendParams(url, params), mergeHeaders(headers, referer, cookies), null)

    fun post(
        url: String,
        headers: Map<String, String> = emptyMap(),
        referer: String? = null,
        params: Map<String, String> = emptyMap(),
        cookies: Map<String, String> = emptyMap(),
        data: Map<String, String> = emptyMap(),
        json: Any? = null,
        timeout: Long = 15L
    ): NiceResponse {
        val hdrs = mergeHeaders(headers, referer, cookies).toMutableMap()
        val body = when {
            json != null -> {
                hdrs.putIfAbsent("Content-Type", "application/json")
                if (json is String) json else AppUtils.gson.toJson(json)
            }
            data.isNotEmpty() -> {
                hdrs.putIfAbsent("Content-Type", "application/x-www-form-urlencoded")
                data.entries.joinToString("&") { (k, v) ->
                    URLEncoder.encode(k, "UTF-8") + "=" + URLEncoder.encode(v, "UTF-8")
                }
            }
            else -> null
        }
        return BranchNativeSdkHttpBridge.request("POST", appendParams(url, params), hdrs, body)
    }
}

data class MainPageData(val name: String, val data: String, val isHorizontalImages: Boolean = false)
data class MainPageRequest(val name: String, val data: String, val isHorizontalImages: Boolean = false)
fun mainPageOf(vararg pairs: Pair<String, String>): List<MainPageData> =
    pairs.map { MainPageData(it.first, it.second) }

interface SearchResponse { val name: String; val url: String; val posterUrl: String?; val type: TvType? }
data class MovieSearchResponse(
    override val name: String, override val url: String, val apiName: String = "",
    override val type: TvType? = TvType.Movie, override var posterUrl: String? = null, var year: Int? = null
) : SearchResponse
data class TvSeriesSearchResponse(
    override val name: String, override val url: String, val apiName: String = "",
    override val type: TvType? = TvType.TvSeries, override var posterUrl: String? = null, var year: Int? = null
) : SearchResponse
data class AnimeSearchResponse(
    override val name: String, override val url: String, val apiName: String = "",
    override val type: TvType? = TvType.Anime, override var posterUrl: String? = null,
    var year: Int? = null, var dubStatus: EnumSet<DubStatus>? = null
) : SearchResponse
data class HomePageList(val name: String, val list: List<SearchResponse>, val isHorizontalImages: Boolean = false)
data class HomePageResponse(val items: List<HomePageList>, val hasNext: Boolean = false)
fun newHomePageResponse(list: HomePageList, hasNext: Boolean = false) = HomePageResponse(listOf(list), hasNext)
fun newHomePageResponse(items: List<HomePageList>, hasNext: Boolean = false) = HomePageResponse(items, hasNext)

interface LoadResponse {
    val name: String; val url: String; val posterUrl: String?; val plot: String?; val type: TvType
    companion object {
        fun LoadResponse.addTrailer(url: String?) {}
        fun LoadResponse.addActors(actors: List<String>?) {}
        fun LoadResponse.addDuration(duration: String?) {}
    }
}
data class Episode(
    var data: String, var name: String? = null, var season: Int? = null, var episode: Int? = null,
    var posterUrl: String? = null, var description: String? = null
)
data class MovieLoadResponse(
    override val name: String, override val url: String, val apiName: String = "",
    override val type: TvType = TvType.Movie, var dataUrl: String = url,
    override var posterUrl: String? = null, override var plot: String? = null,
    var year: Int? = null, var tags: List<String>? = null, var duration: Int? = null
) : LoadResponse
data class TvSeriesLoadResponse(
    override val name: String, override val url: String, val apiName: String = "",
    override val type: TvType = TvType.TvSeries, var episodes: List<Episode> = emptyList(),
    override var posterUrl: String? = null, override var plot: String? = null,
    var year: Int? = null, var tags: List<String>? = null, var showStatus: ShowStatus? = null
) : LoadResponse
data class AnimeLoadResponse(
    val engName: String? = null, val japName: String? = null,
    override val url: String, val apiName: String = "",
    override val type: TvType = TvType.Anime,
    val episodes: MutableMap<DubStatus, List<Episode>> = mutableMapOf(),
    override var posterUrl: String? = null, override var plot: String? = null,
    var year: Int? = null, var tags: List<String>? = null, var showStatus: ShowStatus? = null
) : LoadResponse {
    override val name: String get() = engName ?: japName ?: ""
    fun addEpisodes(status: DubStatus, list: List<Episode>) { episodes[status] = list }
}

data class ExtractorLink(
    val source: String, val name: String, val url: String,
    var referer: String = "", var quality: Int = Qualities.Unknown.value,
    var isM3u8: Boolean = false, var type: ExtractorLinkType = if (isM3u8) ExtractorLinkType.M3U8 else ExtractorLinkType.VIDEO,
    var headers: Map<String, String> = emptyMap()
)
data class SubtitleFile(val lang: String, val url: String)

abstract class ExtractorApi {
    open val name: String = "Extractor"
    open val mainUrl: String = ""
    open val requiresReferer: Boolean = false
    open suspend fun getUrl(url: String, referer: String? = null): List<ExtractorLink>? = null
    open suspend fun getUrl(url: String, referer: String? = null, subtitleCallback: (SubtitleFile) -> Unit, callback: (ExtractorLink) -> Unit) {
        getUrl(url, referer)?.forEach(callback)
    }
}

suspend fun loadExtractor(
    url: String,
    referer: String? = null,
    subtitleCallback: (SubtitleFile) -> Unit,
    callback: (ExtractorLink) -> Unit
): Boolean {
    val host = runCatching { URI(url).host?.lowercase() }.getOrNull() ?: return false
    val match = BranchNativeSdkHttpBridge.registeredCloudStreamExtractors().firstOrNull { ext ->
        val extHost = runCatching { URI(ext.mainUrl).host?.lowercase() }.getOrNull()
        extHost != null && (host == extHost || host.endsWith(".$extHost"))
    } ?: return false
    match.getUrl(url, referer, subtitleCallback, callback)
    return true
}

open class MainAPI {
    open var mainUrl: String = ""
    open var name: String = "CloudStream"
    open var lang: String = "en"
    open var hasMainPage: Boolean = false
    open val supportedTypes: Set<TvType> = setOf(TvType.Movie, TvType.TvSeries)
    open val mainPage: List<MainPageData> = emptyList()

    open suspend fun getMainPage(page: Int, request: MainPageRequest): HomePageResponse? = null
    open suspend fun search(query: String): List<SearchResponse>? = emptyList()
    open suspend fun load(url: String): LoadResponse? = null
    open suspend fun loadLinks(data: String, isCasting: Boolean, subtitleCallback: (SubtitleFile) -> Unit, callback: (ExtractorLink) -> Unit): Boolean = false

    fun fixUrl(url: String): String = fixUrlNull(url) ?: ""
    fun fixUrlNull(url: String?): String? {
        if (url.isNullOrBlank()) return null
        if (url.startsWith("http://") || url.startsWith("https://")) return url
        if (url.startsWith("//")) return "https:$url"
        val base = mainUrl.trimEnd('/')
        if (base.isBlank()) return url
        return if (url.startsWith("/")) "$base$url" else "$base/$url"
    }

    fun newMovieSearchResponse(name: String, url: String, type: TvType = TvType.Movie, fix: MovieSearchResponse.() -> Unit = {}) =
        MovieSearchResponse(name, url, this.name, type).apply(fix)
    fun newTvSeriesSearchResponse(name: String, url: String, type: TvType = TvType.TvSeries, fix: TvSeriesSearchResponse.() -> Unit = {}) =
        TvSeriesSearchResponse(name, url, this.name, type).apply(fix)
    fun newAnimeSearchResponse(name: String, url: String, type: TvType = TvType.Anime, fix: AnimeSearchResponse.() -> Unit = {}) =
        AnimeSearchResponse(name, url, this.name, type).apply(fix)
    fun newMovieLoadResponse(name: String, url: String, type: TvType = TvType.Movie, dataUrl: String = url, fix: MovieLoadResponse.() -> Unit = {}) =
        MovieLoadResponse(name, url, this.name, type, dataUrl).apply(fix)
    fun newTvSeriesLoadResponse(name: String, url: String, type: TvType = TvType.TvSeries, episodes: List<Episode> = emptyList(), fix: TvSeriesLoadResponse.() -> Unit = {}) =
        TvSeriesLoadResponse(name, url, this.name, type, episodes).apply(fix)
    fun newAnimeLoadResponse(name: String, url: String, type: TvType = TvType.Anime, fix: AnimeLoadResponse.() -> Unit = {}) =
        AnimeLoadResponse(engName = name, url = url, apiName = this.name, type = type).apply(fix)
    fun newEpisode(data: String, fix: Episode.() -> Unit = {}) = Episode(data).apply(fix)
    fun newExtractorLink(
        source: String, name: String, url: String,
        type: ExtractorLinkType = ExtractorLinkType.VIDEO,
        fix: ExtractorLink.() -> Unit = {}
    ) = ExtractorLink(source, name, url, isM3u8 = type == ExtractorLinkType.M3U8, type = type).apply(fix)
    fun newExtractorLink(source: String, name: String, url: String, fix: ExtractorLink.() -> Unit = {}) =
        ExtractorLink(source, name, url).apply(fix)
}
''',encoding='utf-8')
    (cs_dir/'plugins/Plugin.kt').write_text('''package com.lagradost.cloudstream3.plugins

import android.content.Context
import com.lagradost.cloudstream3.ExtractorApi
import com.lagradost.cloudstream3.MainAPI
import com.nuvio.tv.core.universal.BranchNativeSdkHttpBridge

open class Plugin {
    open fun load(context: Context?) {}
    open fun beforeUnload() {}
    fun registerMainAPI(api: MainAPI) { BranchNativeSdkHttpBridge.registerCloudStreamApi(api) }
    fun registerExtractorAPI(extractor: ExtractorApi) { BranchNativeSdkHttpBridge.registerCloudStreamExtractor(extractor) }
}
''',encoding='utf-8')

    flx_dir=compat/'com/flixclusive'
    for sub in ('provider','provider/filter','model/film','model/provider'): (flx_dir/sub).mkdir(parents=True,exist_ok=True)
    (flx_dir/'model/film/BranchFlixclusiveFilmCompat.kt').write_text('''package com.flixclusive.model.film

enum class FilmType {
    MOVIE, TV_SHOW;
    companion object {
        fun fromString(value: String?): FilmType =
            if (value.equals("tv", true) || value.equals("series", true) || value.equals("tv_show", true)) TV_SHOW else MOVIE
    }
}

interface Film {
    val identifier: String
    val title: String
    val posterImage: String?
    val filmType: FilmType
    val homePage: String? get() = null
    val imdbId: String? get() = null
    val tmdbId: Int? get() = null
    val year: Int? get() = null
    val providerId: String get() = ""
}
data class FilmSearchItem(
    override val identifier: String,
    override val title: String,
    override val posterImage: String? = null,
    override val filmType: FilmType = FilmType.MOVIE,
    override val homePage: String? = null,
    override val imdbId: String? = null,
    override val tmdbId: Int? = null,
    override val year: Int? = null,
    override val providerId: String = ""
) : Film
data class Season(val number: Int, val name: String = "Season $number", val episodes: List<Episode> = emptyList())
data class Episode(
    val number: Int,
    val season: Int = 1,
    val title: String = "Episode $number",
    val id: String = "$season:$number",
    val image: String? = null,
    val overview: String? = null
)
data class FilmDetails(
    override val identifier: String,
    override val title: String,
    override val posterImage: String? = null,
    val overview: String? = null,
    override val filmType: FilmType = FilmType.MOVIE,
    val backdropImage: String? = null,
    val genres: List<String> = emptyList(),
    val rating: Double? = null,
    val seasons: List<Season> = emptyList(),
    val episodes: List<Episode> = emptyList(),
    val recommendations: List<FilmSearchItem> = emptyList(),
    override val homePage: String? = null,
    override val imdbId: String? = null,
    override val tmdbId: Int? = null,
    override val year: Int? = null,
    override val providerId: String = ""
) : Film
data class SearchResponseData<T>(val page: Int = 1, val results: List<T> = emptyList(), val hasNextPage: Boolean = false)
''',encoding='utf-8')
    (flx_dir/'model/provider/BranchFlixclusiveProviderModelCompat.kt').write_text('''package com.flixclusive.model.provider

enum class SubtitleSource { ONLINE, LOCAL, EMBEDDED }
enum class Flag { Trusted, RequiresProxy }

sealed interface MediaLink { val name: String; val url: String }
data class Stream(
    override val name: String,
    override val url: String,
    val description: String? = null,
    val customHeaders: Map<String, String> = emptyMap(),
    val flags: Set<Flag> = emptySet()
) : MediaLink
data class Subtitle(
    override val url: String,
    val language: String,
    val type: SubtitleSource = SubtitleSource.ONLINE
) : MediaLink {
    override val name: String get() = language
}
data class ProviderCatalog(
    val name: String,
    val url: String,
    val canPaginate: Boolean = true,
    val image: String? = null
)
''',encoding='utf-8')
    (flx_dir/'provider/filter/BranchFlixclusiveFilterCompat.kt').write_text('''package com.flixclusive.provider.filter

open class Filter<T>(val name: String, var state: T)
class FilterList(val list: List<Filter<*>> = emptyList()) : List<Filter<*>> by list
''',encoding='utf-8')
    (flx_dir/'provider/BranchFlixclusiveProviderCompat.kt').write_text('''package com.flixclusive.provider

import android.content.Context
import com.flixclusive.model.film.Episode
import com.flixclusive.model.film.Film
import com.flixclusive.model.film.FilmDetails
import com.flixclusive.model.film.FilmSearchItem
import com.flixclusive.model.film.SearchResponseData
import com.flixclusive.model.provider.MediaLink
import com.flixclusive.model.provider.ProviderCatalog
import com.flixclusive.provider.filter.FilterList
import okhttp3.OkHttpClient

abstract class ProviderApi(val client: OkHttpClient) {
    open val baseUrl: String = ""
    open val name: String = "Flixclusive"
    open val catalogs: List<ProviderCatalog> = emptyList()
    open val filters: FilterList = FilterList()
    open suspend fun getCatalogItems(catalog: ProviderCatalog, page: Int = 1): SearchResponseData<FilmSearchItem> =
        SearchResponseData(page, emptyList(), false)
    open suspend fun search(title: String, page: Int = 1): SearchResponseData<FilmSearchItem> =
        SearchResponseData(page, emptyList(), false)
    open suspend fun search(
        title: String, page: Int = 1, id: String? = null, imdbId: String? = null,
        tmdbId: Int? = null, filters: FilterList = this.filters
    ): SearchResponseData<FilmSearchItem> = search(title, page)
    open suspend fun getFilmDetails(film: Film): FilmDetails? = null
    open suspend fun getLinks(watchId: String, film: FilmDetails, onLinkFound: (MediaLink) -> Unit) {}
    open suspend fun getLinks(watchId: String, film: FilmDetails, episode: Episode? = null, onLinkFound: (MediaLink) -> Unit) =
        getLinks(watchId, film, onLinkFound)
}

abstract class Provider {
    open fun getApi(context: Context?, client: OkHttpClient): ProviderApi? = null
}
''',encoding='utf-8')

    # 5. Provider adapters & package store
    (core/'BranchNativeSdkAdapters.kt').write_text('''package com.nuvio.tv.core.universal

import android.content.Context
import com.flixclusive.model.film.FilmSearchItem
import com.flixclusive.model.film.FilmType
import com.flixclusive.model.provider.MediaLink
import com.flixclusive.model.provider.Stream
import com.flixclusive.model.provider.Subtitle
import com.flixclusive.provider.Provider
import com.flixclusive.provider.ProviderApi
import com.google.gson.Gson
import com.lagradost.cloudstream3.AnimeLoadResponse
import com.lagradost.cloudstream3.ExtractorApi
import com.lagradost.cloudstream3.ExtractorLink
import com.lagradost.cloudstream3.MainAPI
import com.lagradost.cloudstream3.MainPageRequest
import com.lagradost.cloudstream3.NiceResponse
import com.lagradost.cloudstream3.SubtitleFile
import com.lagradost.cloudstream3.TvSeriesLoadResponse
import com.lagradost.cloudstream3.plugins.Plugin
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import java.io.File
import java.security.MessageDigest
import java.util.Locale

internal object BranchNativeSdkHttpBridge {
    interface Transport {
        fun fetch(url: String, method: String, headers: Map<String, String>, body: String?): NiceResponse
    }
    private val localTransport = ThreadLocal<Transport?>()
    private val localApis = ThreadLocal<MutableList<MainAPI>?>()
    private val localExtractors = ThreadLocal<MutableList<ExtractorApi>?>()
    fun <T> withBridge(transport: Transport, block: () -> T): T {
        localTransport.set(transport)
        localApis.set(mutableListOf())
        localExtractors.set(mutableListOf())
        return try { block() } finally { localTransport.remove(); localApis.remove(); localExtractors.remove() }
    }
    fun registerCloudStreamApi(api: MainAPI) { localApis.get()?.add(api) }
    fun registeredCloudStreamApis(): List<MainAPI> = localApis.get()?.toList().orEmpty()
    fun registerCloudStreamExtractor(extractor: ExtractorApi) { localExtractors.get()?.add(extractor) }
    fun registeredCloudStreamExtractors(): List<ExtractorApi> = localExtractors.get()?.toList().orEmpty()
    fun request(method: String, url: String, headers: Map<String, String>, body: String?): NiceResponse =
        requireNotNull(localTransport.get()) { "Isolated HTTP bridge inactive" }.fetch(url, method, headers, body)
    fun okHttpClient(): OkHttpClient = OkHttpClient.Builder().addInterceptor(Interceptor { chain ->
        val req = chain.request()
        val hdrs = req.headers.names().associateWith { req.headers[it].orEmpty() }
        val reqBody = req.body?.let { body ->
            val buf = okio.Buffer()
            body.writeTo(buf)
            buf.readUtf8()
        }
        val res = request(req.method, req.url.toString(), hdrs, reqBody)
        Response.Builder().request(req).protocol(Protocol.HTTP_1_1).code(res.code).message("Branch Isolated Bridge")
            .body(res.text.toResponseBody("application/octet-stream".toMediaType())).build()
    }).build()
}

internal object BranchCloudStreamSdkAdapter {
    private val gson = Gson()
    private const val SUB_PREFIX = "branchsub:"
    private fun encodeSubRef(index: Int, total: Int, ref: String): String =
        if (total <= 1) ref else "$SUB_PREFIX$index:$ref"
    private fun decodeSubRef(apis: List<MainAPI>, ref: String): Pair<MainAPI, String> {
        if (apis.size <= 1 || !ref.startsWith(SUB_PREFIX)) return apis.first() to ref
        val rest = ref.removePrefix(SUB_PREFIX)
        val sep = rest.indexOf(':')
        val idx = if (sep > 0) rest.substring(0, sep).toIntOrNull() else null
        return if (idx != null && idx in apis.indices) apis[idx] to rest.substring(sep + 1)
        else apis.first() to ref
    }

    suspend fun execute(classLoader: ClassLoader, start: BranchIsolatedNativeSdkWire.Start): String {
        val cls = classLoader.loadClass(start.entrypoint)
        val instance = cls.getDeclaredConstructor().newInstance()
        val apis: List<MainAPI> = when (instance) {
            is Plugin -> {
                instance.load(null)
                BranchNativeSdkHttpBridge.registeredCloudStreamApis().take(16).also {
                    if (it.isEmpty()) error("CloudStream plugin registered no MainAPI")
                }
            }
            is MainAPI -> listOf(instance)
            else -> error("Unsupported CloudStream entrypoint: ${start.entrypoint}")
        }
        val payload: Any = when (start.operation) {
            "CATALOG" -> {
                val out = mutableListOf<Map<String, Any?>>()
                val wantedMovie = start.type == "movie"
                val matchingApis = apis.withIndex().filter { (_, api) ->
                    if (wantedMovie) api.supportedTypes.any { it.name in setOf("Movie", "AnimeMovie", "Documentary", "Others") }
                    else api.supportedTypes.any { it.name in setOf("TvSeries", "Anime", "OVA", "Cartoon", "AsianDrama") }
                }.ifEmpty { apis.withIndex().toList() }
                for ((idx, api) in matchingApis) {
                    if (out.size >= 50) break
                    val pageDef = api.mainPage.firstOrNull()
                    val req = if (pageDef != null) MainPageRequest(pageDef.name, pageDef.data, pageDef.isHorizontalImages)
                              else MainPageRequest("", "", false)
                    val home = runCatching { api.getMainPage(start.page, req) }.getOrNull() ?: continue
                    val items = home.items.flatMap { it.list }
                        .filter { it.url.isNotBlank() && it.name.isNotBlank() }.distinctBy { it.url }
                    for (it in items) {
                        if (out.size >= 50) break
                        val label = if (apis.size > 1) "[${api.name}] ${it.name}" else it.name
                        out.add(mapOf("ref" to encodeSubRef(idx, apis.size, it.url), "name" to label, "poster" to api.fixUrlNull(it.posterUrl)))
                    }
                }
                out
            }
            "SEARCH" -> {
                val out = mutableListOf<Map<String, Any?>>()
                val wantedMovie = start.type == "movie"
                val matchingApis = apis.withIndex().filter { (_, api) ->
                    if (wantedMovie) api.supportedTypes.any { it.name in setOf("Movie", "AnimeMovie", "Documentary", "Others") }
                    else api.supportedTypes.any { it.name in setOf("TvSeries", "Anime", "OVA", "Cartoon", "AsianDrama") }
                }.ifEmpty { apis.withIndex().toList() }
                for ((idx, api) in matchingApis) {
                    if (out.size >= 50) break
                    val items = runCatching { api.search(start.query) }.getOrNull().orEmpty()
                        .filter { it.url.isNotBlank() && it.name.isNotBlank() }.distinctBy { it.url }
                    for (it in items) {
                        if (out.size >= 50) break
                        val label = if (apis.size > 1) "[${api.name}] ${it.name}" else it.name
                        out.add(mapOf("ref" to encodeSubRef(idx, apis.size, it.url), "name" to label, "poster" to api.fixUrlNull(it.posterUrl)))
                    }
                }
                out
            }
            "META" -> {
                val (api, rawRef) = decodeSubRef(apis, start.ref)
                val loaded = api.load(rawRef) ?: error("CloudStream load returned null")
                buildMap<String, Any?> {
                    put("ref", start.ref)
                    put("name", loaded.name)
                    put("poster", api.fixUrlNull(loaded.posterUrl))
                    put("description", loaded.plot)
                    val year = when (loaded) {
                        is com.lagradost.cloudstream3.MovieLoadResponse -> loaded.year
                        is TvSeriesLoadResponse -> loaded.year
                        is AnimeLoadResponse -> loaded.year
                        else -> null
                    }
                    val tags = when (loaded) {
                        is com.lagradost.cloudstream3.MovieLoadResponse -> loaded.tags
                        is TvSeriesLoadResponse -> loaded.tags
                        is AnimeLoadResponse -> loaded.tags
                        else -> null
                    }
                    year?.let { put("releaseInfo", it.toString()) }
                    tags?.take(10)?.takeIf { it.isNotEmpty() }?.let { put("genres", it) }
                }
            }
            "EPISODES" -> {
                val (api, rawRef) = decodeSubRef(apis, start.ref)
                val loaded = api.load(rawRef)
                val rawEps = when (loaded) {
                    is TvSeriesLoadResponse -> loaded.episodes
                    is AnimeLoadResponse -> loaded.episodes.values.flatten()
                    else -> emptyList()
                }
                val idx = apis.indexOf(api).coerceAtLeast(0)
                rawEps.take(500).mapIndexed { i, e ->
                    mapOf("ref" to encodeSubRef(idx, apis.size, e.data), "name" to (e.name ?: "Episode ${e.episode ?: (i + 1)}"),
                        "season" to (e.season ?: 1), "number" to (e.episode ?: (i + 1)))
                }
            }
            "STREAM" -> {
                val rawInput = if (start.type == "series" && start.episode.isNotBlank()) start.episode else start.ref
                val (api, data) = decodeSubRef(apis, rawInput)
                val links = mutableListOf<ExtractorLink>()
                val subs = mutableListOf<SubtitleFile>()
                api.loadLinks(data, false, { subs.add(it) }, { links.add(it) })
                val subList = subs.mapNotNull { s ->
                    val u = api.fixUrlNull(s.url)?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
                    mapOf("url" to u, "lang" to s.lang.ifBlank { "und" }, "label" to s.lang.ifBlank { "Subtitle" })
                }.distinctBy { it["url"] to it["lang"] }.take(20)
                links.mapNotNull { l ->
                    val u = api.fixUrlNull(l.url)?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
                    val fmt = when {
                        l.isM3u8 || l.type.name == "M3U8" || u.contains(".m3u8", true) -> "hls"
                        l.type.name == "DASH" || u.contains(".mpd", true) -> "dash"
                        else -> "video"
                    }
                    buildMap<String, Any> {
                        put("name", l.name.ifBlank { api.name })
                        put("title", l.source.ifBlank { api.name })
                        put("url", u)
                        put("format", fmt)
                        if (api.lang.isNotBlank()) put("audio", api.lang)
                        val info = listOfNotNull(
                            l.quality.takeIf { it > 0 }?.let { "${it}p" },
                            fmt.uppercase().takeIf { it != "VIDEO" },
                            api.lang.takeIf { it.isNotBlank() }?.uppercase()
                        ).joinToString(" · ")
                        if (info.isNotBlank()) put("description", info)
                        if (subList.isNotEmpty()) put("subtitles", subList)
                    }
                }.distinctBy { it["url"] }.take(20)
            }
            else -> error("Unsupported operation: ${start.operation}")
        }
        return gson.toJson(payload)
    }
}

internal object BranchFlixclusiveSdkAdapter {
    private val gson = Gson()
    suspend fun execute(classLoader: ClassLoader, start: BranchIsolatedNativeSdkWire.Start): String {
        val cls = classLoader.loadClass(start.entrypoint)
        val instance = cls.getDeclaredConstructor().newInstance()
        val client = BranchNativeSdkHttpBridge.okHttpClient()
        val api: ProviderApi = when (instance) {
            is Provider -> requireNotNull(instance.getApi(null, client)) { "Flixclusive Provider.getApi returned null" }
            is ProviderApi -> instance
            else -> error("Unsupported Flixclusive entrypoint: ${start.entrypoint}")
        }
        val filmType = if (start.type == "series") FilmType.TV_SHOW else FilmType.MOVIE
        val payload: Any = when (start.operation) {
            "CATALOG" -> {
                val data = api.catalogs.firstOrNull()?.let { api.getCatalogItems(it, start.page) }
                    ?: api.search("", start.page)
                val all = data.results.filter { it.identifier.isNotBlank() && it.title.isNotBlank() }
                val typed = all.filter { it.filmType == filmType }.ifEmpty { all }
                typed.distinctBy { it.identifier }.take(50).map {
                    mapOf("ref" to it.identifier, "name" to it.title, "poster" to it.posterImage)
                }
            }
            "SEARCH" -> {
                val all = api.search(start.query, start.page, null, null, null, api.filters).results
                    .filter { it.identifier.isNotBlank() && it.title.isNotBlank() }
                val typed = all.filter { it.filmType == filmType }.ifEmpty { all }
                typed.distinctBy { it.identifier }.take(50).map {
                    mapOf("ref" to it.identifier, "name" to it.title, "poster" to it.posterImage)
                }
            }
            "META" -> {
                val stub = FilmSearchItem(start.ref, start.ref, null, filmType)
                val details = api.getFilmDetails(stub) ?: error("Flixclusive getFilmDetails returned null")
                buildMap<String, Any?> {
                    put("ref", details.identifier)
                    put("name", details.title)
                    put("poster", details.posterImage)
                    put("description", details.overview)
                    details.backdropImage?.let { put("background", it) }
                    details.year?.let { put("releaseInfo", it.toString()) }
                    details.genres.take(10).takeIf { it.isNotEmpty() }?.let { put("genres", it) }
                }
            }
            "EPISODES" -> {
                val stub = FilmSearchItem(start.ref, start.ref, null, filmType)
                val details = api.getFilmDetails(stub) ?: error("Flixclusive getFilmDetails returned null")
                val eps = if (details.episodes.isNotEmpty()) details.episodes else details.seasons.flatMap { it.episodes }
                eps.take(500).map {
                    mapOf("ref" to it.id, "name" to it.title, "season" to it.season, "number" to it.number)
                }
            }
            "STREAM" -> {
                val stub = FilmSearchItem(start.ref, start.ref, null, filmType)
                val details = api.getFilmDetails(stub)
                    ?: com.flixclusive.model.film.FilmDetails(start.ref, start.ref, null, null, filmType)
                val watchId = if (start.type == "series" && start.episode.isNotBlank()) start.episode else start.ref
                val matchedEp = if (start.type == "series") {
                    (details.episodes + details.seasons.flatMap { it.episodes }).firstOrNull { it.id == watchId }
                } else null
                val links = mutableListOf<MediaLink>()
                api.getLinks(watchId, details, matchedEp) { links.add(it) }
                val subList = links.filterIsInstance<Subtitle>()
                    .filter { it.url.startsWith("https://", true) }
                    .distinctBy { it.url to it.language }
                    .take(20).map {
                        mapOf("url" to it.url, "lang" to it.language.ifBlank { "und" }, "label" to it.language.ifBlank { "Subtitle" })
                    }
                links.filterIsInstance<Stream>().filter { it.url.isNotBlank() }.distinctBy { it.url }.take(20).map { s ->
                    val fmt = when {
                        s.url.contains(".m3u8", true) -> "hls"
                        s.url.contains(".mpd", true) -> "dash"
                        else -> "video"
                    }
                    buildMap<String, Any> {
                        put("name", s.name.ifBlank { api.name })
                        put("title", s.description ?: api.name)
                        put("url", s.url)
                        put("format", fmt)
                        s.description?.takeIf { it.isNotBlank() }?.let { put("description", it) }
                        if (subList.isNotEmpty()) put("subtitles", subList)
                    }
                }
            }
            else -> error("Unsupported operation: ${start.operation}")
        }
        return gson.toJson(payload)
    }
}

/** Profile-scoped encrypted-at-rest-free local storage for verified .cs3/.flx archives. */
internal class BranchNativeSdkPackageStore(context: Context) {
    private val root = File(context.applicationContext.filesDir, "branch_native_sdk_packages").apply { mkdirs() }
    private fun profileDir(profile: Int) = File(root, profile.toString())
    private fun packageFile(profile: Int, sha256: String): File {
        require(profile > 0 && sha256.matches(Regex("[0-9a-f]{64}")))
        return File(profileDir(profile), "$sha256.pkg")
    }
    fun save(profile: Int, sha256: String, bytes: ByteArray) {
        require(bytes.size in 1..BranchNativePackageInventory.MAX_PACKAGE)
        val actual = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(Locale.ROOT, it) }
        require(actual == sha256)
        profileDir(profile).mkdirs()
        packageFile(profile, sha256).writeBytes(bytes)
    }
    fun load(profile: Int, sha256: String): ByteArray? {
        val f = packageFile(profile, sha256)
        if (!f.isFile || f.length() > BranchNativePackageInventory.MAX_PACKAGE) return null
        val bytes = f.readBytes()
        val actual = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(Locale.ROOT, it) }
        return bytes.takeIf { actual == sha256 }
    }
    fun remove(profile: Int, sha256: String) { runCatching { packageFile(profile, sha256).delete() } }
    fun removeProfile(profile: Int) { runCatching { profileDir(profile).deleteRecursively() } }
}
''',encoding='utf-8')

    # 6. Isolated Android Service (:branch_native_sdk_worker)
    (core/'BranchIsolatedNativeSdkService.kt').write_text('''package com.nuvio.tv.core.universal

import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import android.os.Parcel
import com.lagradost.cloudstream3.NiceResponse
import dalvik.system.InMemoryDexClassLoader
import kotlinx.coroutines.runBlocking
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.util.concurrent.Executors
import java.util.zip.ZipInputStream

/** Unexported isolated UID worker for CloudStream (.cs3) and Flixclusive (.flx) DEX execution.
 * Never executes inside the main application process and never accesses network or app storage directly. */
class BranchIsolatedNativeSdkService : Service() {
    companion object {
        internal const val START = 1
        internal const val RESULT = 2
        internal const val CANCEL = 3
        internal const val FETCH = IBinder.FIRST_CALL_TRANSACTION
        internal const val FRAME = "branch.nativesdk.frame"
        internal const val HOST = "branch.nativesdk.host"
        internal const val TOKEN = "branch.nativesdk.token"
    }

    private val main = Handler(Looper.getMainLooper())
    private val executor = Executors.newSingleThreadExecutor()
    private val dexCacheLock = Any()
    private val dexCache = object : LinkedHashMap<String, ClassLoader>(4, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, ClassLoader>?): Boolean = size > 2
    }
    private var running: String? = null
    private var ownerUid = -1
    private val messenger = Messenger(Handler(Looper.getMainLooper()) { message -> handle(message) })

    override fun onBind(intent: Intent?): IBinder = messenger.binder

    private fun killWorker() {
        if (android.os.Process.myUid() % 100000 in 90000..99999) {
            android.os.Process.killProcess(android.os.Process.myPid())
        }
    }

    private fun send(to: Messenger, frame: ByteArray) {
        runCatching { to.send(Message.obtain(null, RESULT).apply { data = Bundle().apply { putByteArray(FRAME, frame) } }) }
    }

    private fun handle(message: Message): Boolean {
        if (android.os.Process.myUid() % 100000 !in 90000..99999) return true
        if (message.what == CANCEL) {
            if (message.sendingUid == ownerUid && message.data.getString(TOKEN) == running) killWorker()
            return true
        }
        if (message.what != START || message.replyTo == null || message.sendingUid < 0 ||
            message.sendingUid == android.os.Process.myUid()) return true
        val target = message.replyTo
        val packet = runCatching { message.data.getByteArray(FRAME) }.getOrNull() ?: return true
        val start = runCatching { BranchIsolatedNativeSdkWire.decodeStart(packet) }.getOrNull() ?: return true
        val host = message.data.getBinder(HOST) ?: return true
        if (running != null) {
            send(target, BranchIsolatedNativeSdkWire.encodeResult(
                BranchIsolatedNativeSdkWire.Result(start.id, false, "", "Worker busy")))
            return true
        }
        val token = start.id.toString(); running = token; ownerUid = message.sendingUid
        val watchdog = Runnable { if (running == token) killWorker() }
        main.postDelayed(watchdog, 18500)
        executor.execute {
            val frame = try {
                val json = runBlocking { evaluate(start, host) }
                BranchIsolatedNativeSdkWire.encodeResult(
                    BranchIsolatedNativeSdkWire.Result(start.id, true, json, ""))
            } catch (e: Exception) {
                BranchIsolatedNativeSdkWire.encodeResult(
                    BranchIsolatedNativeSdkWire.Result(start.id, false, "", (e.message ?: "Execution failed").take(200)))
            }
            main.post {
                if (running == token) {
                    main.removeCallbacks(watchdog); running = null; ownerUid = -1
                    send(target, frame)
                }
            }
        }
        return true
    }

    private suspend fun evaluate(start: BranchIsolatedNativeSdkWire.Start, host: IBinder): String {
        if (Build.VERSION.SDK_INT < 27) error("In-memory isolated DEX requires Android 8.1+")
        val inventory = BranchNativePackageInventory.inspect(start.packageBytes)
        require(!inventory.nativeLibraries) { "Packages with native .so libraries are blocked in isolated runtime" }
        require(inventory.definesEntrypoint(start.entrypoint)) { "Entrypoint missing from package DEX" }
        val dexLoader = synchronized(dexCacheLock) { dexCache[inventory.sha256] } ?: run {
            val dexBuffers = extractDex(start.packageBytes)
            val filteredParent = ShimOnlyClassLoader(javaClass.classLoader!!)
            InMemoryDexClassLoader(dexBuffers, filteredParent).also { loader ->
                synchronized(dexCacheLock) { dexCache[inventory.sha256] = loader }
            }
        }
        var seq = 0
        val transport = object : BranchNativeSdkHttpBridge.Transport {
            override fun fetch(url: String, method: String, headers: Map<String, String>, body: String?): NiceResponse {
                val req = BranchIsolatedNativeSdkWire.encodeFetch(
                    BranchIsolatedNativeSdkWire.Fetch(start.id, ++seq, url, method, headers, body))
                val data = Parcel.obtain(); val reply = Parcel.obtain()
                try {
                    data.writeByteArray(req)
                    check(host.transact(FETCH, data, reply, 0)); reply.readException()
                    require(reply.dataAvail() <= BranchIsolatedNativeSdkWire.MAX_REPLY + 65536)
                    val received = BranchIsolatedNativeSdkWire.decodeReply(requireNotNull(reply.createByteArray()))
                    require(received.id == start.id && received.seq == seq)
                    return NiceResponse(received.status, received.url, received.body.toString(Charsets.UTF_8), received.headers)
                } finally { data.recycle(); reply.recycle() }
            }
        }
        return BranchNativeSdkHttpBridge.withBridge(transport) {
            runBlocking {
                when (start.ecosystem) {
                    "cloudstream" -> BranchCloudStreamSdkAdapter.execute(dexLoader, start)
                    "flixclusive" -> BranchFlixclusiveSdkAdapter.execute(dexLoader, start)
                    else -> error("Unsupported native SDK ecosystem")
                }
            }
        }
    }

    private fun extractDex(archive: ByteArray): Array<ByteBuffer> {
        val list = mutableListOf<ByteBuffer>()
        ZipInputStream(ByteArrayInputStream(archive)).use { zip ->
            var entry = zip.nextEntry
            val buf = ByteArray(8192)
            while (entry != null) {
                if (!entry.isDirectory && entry.name.matches(Regex("classes([2-9]|[1-9][0-9]+)?[.]dex"))) {
                    val out = ByteArrayOutputStream()
                    var n = zip.read(buf)
                    while (n != -1) { out.write(buf, 0, n); n = zip.read(buf) }
                    list.add(ByteBuffer.wrap(out.toByteArray()))
                }
                zip.closeEntry()
                entry = zip.nextEntry
            }
        }
        require(list.isNotEmpty()) { "No DEX bytecode found" }
        return list.toTypedArray()
    }

    /** Restricts plugin class resolution to SDK shims and safe platform packages. */
    private class ShimOnlyClassLoader(private val hostLoader: ClassLoader) : ClassLoader(getSystemClassLoader()) {
        override fun loadClass(name: String, resolve: Boolean): Class<*> {
            if (name.startsWith("com.lagradost.cloudstream3.") || name.startsWith("com.flixclusive.") ||
                name.startsWith("kotlin.") || name.startsWith("kotlinx.") || name.startsWith("okhttp3.") ||
                name.startsWith("org.json.") || name.startsWith("org.jsoup.") || name.startsWith("com.google.gson.")) {
                return hostLoader.loadClass(name)
            }
            if (name.startsWith("com.nuvio.") || name.startsWith("com.branch.")) {
                throw ClassNotFoundException("Restricted internal class: $name")
            }
            return super.loadClass(name, resolve)
        }
    }

    override fun onTrimMemory(level: Int) {
        if (level >= TRIM_MEMORY_BACKGROUND || level == TRIM_MEMORY_RUNNING_CRITICAL || level == TRIM_MEMORY_UI_HIDDEN) {
            synchronized(dexCacheLock) { dexCache.clear() }
        }
        super.onTrimMemory(level)
    }

    override fun onLowMemory() {
        synchronized(dexCacheLock) { dexCache.clear() }
        super.onLowMemory()
    }

    override fun onDestroy() {
        synchronized(dexCacheLock) { dexCache.clear() }
        if (running != null) killWorker()
        executor.shutdownNow()
        super.onDestroy()
    }
}
''',encoding='utf-8')

    # 7. Host-side isolated service transport + BranchSignedNativeSdkSession
    (core/'BranchAndroidIsolatedNativeSdk.kt').write_text('''package com.nuvio.tv.core.universal

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Binder
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import android.os.Parcel
import android.os.RemoteException
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference

internal class BranchAndroidNativeSdkTransport(context: Context) {
    private val app = context.applicationContext

    fun execute(startBytes: ByteArray, onFetch: (BranchIsolatedNativeSdkWire.Fetch) -> BranchIsolatedNativeSdkWire.Reply,
                timeoutMillis: Long, active: () -> Boolean): BranchIsolatedNativeSdkWire.Result? {
        if (Looper.myLooper() == Looper.getMainLooper() || startBytes.size > BranchIsolatedNativeSdkWire.MAX_START) return null
        val id = runCatching { BranchIsolatedNativeSdkWire.decodeStart(startBytes).id.toString() }.getOrNull() ?: return null
        val result = AtomicReference<BranchIsolatedNativeSdkWire.Result?>()
        val failed = AtomicReference(false)
        val workerUid = AtomicInteger(-1)
        val remote = AtomicReference<Messenger?>()
        val signal = CountDownLatch(1)

        fun acceptUid(uid: Int): Boolean {
            if (uid < 0 || uid == android.os.Process.myUid()) return false
            return workerUid.compareAndSet(-1, uid) || workerUid.get() == uid
        }

        val callback = object : Binder() {
            override fun onTransact(code: Int, data: Parcel, reply: Parcel?, flags: Int): Boolean {
                if (code != BranchIsolatedNativeSdkService.FETCH || reply == null) return super.onTransact(code, data, reply, flags)
                if (!acceptUid(Binder.getCallingUid()) || result.get() != null || !active() ||
                    data.dataAvail() > BranchIsolatedNativeSdkWire.MAX_FETCH + 16) {
                    reply.writeNoException(); reply.writeByteArray(null); return true
                }
                val respBytes = runCatching {
                    val fetch = BranchIsolatedNativeSdkWire.decodeFetch(requireNotNull(data.createByteArray()))
                    BranchIsolatedNativeSdkWire.encodeReply(onFetch(fetch))
                }.getOrNull()
                reply.writeNoException(); reply.writeByteArray(respBytes)
                return true
            }
        }

        val recipient = Messenger(Handler(Looper.getMainLooper()) { msg ->
            if (msg.what == BranchIsolatedNativeSdkService.RESULT) {
                val frame = runCatching { msg.data.getByteArray(BranchIsolatedNativeSdkService.FRAME) }.getOrNull()
                if (acceptUid(msg.sendingUid) && frame != null && frame.size <= BranchIsolatedNativeSdkWire.MAX_RESULT + 1024) {
                    runCatching { BranchIsolatedNativeSdkWire.decodeResult(frame) }.onSuccess {
                        result.compareAndSet(null, it); signal.countDown()
                    }.onFailure { failed.set(true); signal.countDown() }
                } else {
                    failed.set(true); signal.countDown()
                }
            }
            true
        })

        val connection = object : ServiceConnection {
            override fun onServiceConnected(name: ComponentName, binder: IBinder) {
                if (result.get() != null || !active()) return
                try {
                    val m = Messenger(binder); remote.set(m)
                    m.send(Message.obtain(null, BranchIsolatedNativeSdkService.START).apply {
                        replyTo = recipient
                        data = Bundle().apply {
                            putByteArray(BranchIsolatedNativeSdkService.FRAME, startBytes)
                            putBinder(BranchIsolatedNativeSdkService.HOST, callback)
                        }
                    })
                } catch (_: RemoteException) { failed.set(true); signal.countDown() }
                catch (_: Exception) { failed.set(true); signal.countDown() }
            }
            override fun onServiceDisconnected(name: ComponentName) { failed.set(true); signal.countDown() }
            override fun onBindingDied(name: ComponentName) { failed.set(true); signal.countDown() }
            override fun onNullBinding(name: ComponentName) { failed.set(true); signal.countDown() }
        }

        val began = System.nanoTime(); var bound = false
        return try {
            if (!active()) return null
            bound = app.bindService(Intent(app, BranchIsolatedNativeSdkService::class.java), connection, Context.BIND_AUTO_CREATE)
            if (!bound) return null
            while (true) {
                val left = timeoutMillis - TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - began)
                if (left <= 0 || !active() || failed.get()) return null
                if (signal.await(minOf(left, 25), TimeUnit.MILLISECONDS)) return result.get()
            }
            @Suppress("UNREACHABLE_CODE") null
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt(); null
        } finally {
            if (result.get() == null) runCatching {
                remote.get()?.send(Message.obtain(null, BranchIsolatedNativeSdkService.CANCEL).apply {
                    data = Bundle().apply { putString(BranchIsolatedNativeSdkService.TOKEN, id) }
                })
            }
            if (bound) runCatching { app.unbindService(connection) }
        }
    }
}

internal class BranchSignedNativeSdkSession(
    private val parent: BranchParentEngine,
    private val http: BranchHttpRuntime,
    private val packages: BranchNativeSdkPackageStore,
    private val transport: BranchAndroidNativeSdkTransport
) {
    fun executeLease(lease: BranchProviderLease, request: BranchProviderRequest): BranchTaskResult<String> {
        if (lease.format !in BranchAuthorizedNativeSdk.formats || lease.operation != request.operation) return BranchTaskResult.Unavailable
        val module = BranchExtensionModule.parse(lease.artifact())
        val adapter = module.adapter(request.type) as? BranchExtensionModule.Adapter.NativeSdk ?: return BranchTaskResult.Unavailable
        val pkgBytes = packages.load(lease.profileId, adapter.sha256) ?: return BranchTaskResult.Unavailable
        return parent.execute(lease.profileId, lease.format, lease::active) {
            val id = UUID.randomUUID()
            val start = BranchIsolatedNativeSdkWire.encodeStart(
                BranchIsolatedNativeSdkWire.Start(
                    id, adapter.ecosystem, adapter.entrypoint, request.operation.name, request.type,
                    request.args.query, request.args.ref, request.args.episode, request.args.page, pkgBytes
                )
            )
            val res = transport.execute(start, { fetch ->
                val broker = lease.brokerForAbsoluteUrl(BranchIsolatedNativeSdkWire.MAX_REPLY.toLong())
                val reqBody = if (fetch.method.equals("POST", true)) fetch.body.orEmpty() else ""
                val r = http.exchange(broker, fetch.url, fetch.method, emptyMap(), fetch.headers, reqBody)
                BranchIsolatedNativeSdkWire.Reply(fetch.id, fetch.seq, r.status, r.url, r.headers, r.body)
            }, 18000L, lease::active) ?: error("Isolated native SDK worker failed or timed out")
            require(res.ok) { res.error.ifBlank { "Native SDK execution failed" } }
            res.payloadJson
        }
    }
}
''',encoding='utf-8')

    # 8. Register isolated service in branchEngine AndroidManifest.xml
    manifest=m/'branchEngine/src/main/AndroidManifest.xml'
    change(manifest,'</application>',
        '<service android:name="com.nuvio.tv.core.universal.BranchIsolatedNativeSdkService" android:exported="false" android:isolatedProcess="true" android:process=":branch_native_sdk_worker" /></application>')

    # 9. Wire BranchSignedNativeSdkSession into BranchSignedCatalogRouter, BranchUniversalEngine, BranchMobileHost
    router=core/'BranchSignedCatalogRouter.kt'
    change(router,'    private val extension:BranchSignedExtensionSession?=null',
        '    private val extension:BranchSignedExtensionSession?=null,\n    private val nativeSdk:BranchSignedNativeSdkSession?=null')
    change(router,'    private data class Title(val ref:String,val name:String,val poster:String?,val description:String?)',
        '    private data class Title(val ref:String,val name:String,val poster:String?,val description:String?,val background:String?=null,val releaseInfo:String?=null,val genres:List<String> = emptyList())')
    change(router,'private fun weight(t:Title)=256L+2L*(t.ref.length+t.name.length+(t.poster?.length?:0)+(t.description?.length?:0))',
        'private fun weight(t:Title)=256L+2L*(t.ref.length+t.name.length+(t.poster?.length?:0)+(t.description?.length?:0)+(t.background?.length?:0)+(t.releaseInfo?.length?:0)+t.genres.sumOf{it.length})')
    change(router,'''    private fun title(x:Any?,lease:BranchProviderLease):Title {
        val o=row(x)
        return Title(ref(o["ref"]),requireNotNull(safeText(o["name"],256)),
            allowedUrl(o["poster"],lease),safeText(o["description"],4096))
    }
    private fun meta(key:TitleKey,t:Title)=buildMap<String,Any>{
        put("id",id(key));put("type",key.scope.type);put("name",t.name)
        t.poster?.let{put("poster",it)};t.description?.let{put("description",it)}
    }''','''    private fun title(x:Any?,lease:BranchProviderLease):Title {
        val o=row(x)
        val genres=(o["genres"] as? List<*>)?.take(10)?.mapNotNull{safeText(it,48)}.orEmpty()
        return Title(ref(o["ref"]),requireNotNull(safeText(o["name"],256)),
            allowedUrl(o["poster"],lease),safeText(o["description"],4096),
            allowedUrl(o["background"],lease),safeText(o["releaseInfo"],32),genres)
    }
    private fun meta(key:TitleKey,t:Title)=buildMap<String,Any>{
        put("id",id(key));put("type",key.scope.type);put("name",t.name)
        t.poster?.let{put("poster",it)};t.description?.let{put("description",it)}
        t.background?.let{put("background",it)};t.releaseInfo?.let{put("releaseInfo",it)}
        if(t.genres.isNotEmpty())put("genres",t.genres)
    }''')
    change(router,'''        if(selected==BranchProviderAdapter.EXTENSION){
            val result=extension?.executeLease(lease,request)?:BranchTaskResult.Unavailable''','''        if(selected==BranchProviderAdapter.EXTENSION && lease.format in BranchAuthorizedNativeSdk.formats){
            val result=nativeSdk?.executeLease(lease,request)?:BranchTaskResult.Unavailable
            val text=when(result){is BranchTaskResult.Success->result.value;BranchTaskResult.Busy->throw Busy()
                BranchTaskResult.Failed->error("Native SDK execution failed");else->throw Missing()}
            if(!lease.active())throw Missing()
            return BranchBoundedJson.parse(text)
        }
        if(selected==BranchProviderAdapter.EXTENSION){
            val result=extension?.executeLease(lease,request)?:BranchTaskResult.Unavailable''')
    change(router,'access.format.importFormat?.label?:BranchAuthorizedHttpBridge.label(access.format)?:when(access.format)',
        'access.format.importFormat?.label?:BranchAuthorizedHttpBridge.label(access.format)?:BranchAuthorizedNativeSdk.label(access.format)?:when(access.format)')
    change(router,'val provider=BranchAuthorizedHttpBridge.label(access.format)?:"Branch · ${scope.provider}"',
        'val provider=BranchAuthorizedHttpBridge.label(access.format)?:BranchAuthorizedNativeSdk.label(access.format)?:"Branch · ${scope.provider}"')

    engine=core/'BranchUniversalEngine.kt'
    change(engine,'    private val signedCatalogDelegate=lazy { BranchSignedCatalogRouter(signedVault.store,signedHttpSession(),signedJsSession(),memory,BranchSignedWasmSession(parent,httpRuntime),BranchSignedLuaSession(parent,httpRuntime),BranchSignedPythonSession(parent,httpRuntime),BranchSignedDartSession(parent,httpRuntime),BranchSignedNativeSession(parent,httpRuntime,runtimes.nativeKernel),BranchSignedExtensionSession(parent,httpRuntime)).also{it.setMemoryPressure(parent.memoryPressure())} }',
        '''    internal val nativeSdkPackages = BranchNativeSdkPackageStore(context)
    private val nativeSdkTransport by lazy { BranchAndroidNativeSdkTransport(context) }
    private val signedCatalogDelegate=lazy { BranchSignedCatalogRouter(signedVault.store,signedHttpSession(),signedJsSession(),memory,BranchSignedWasmSession(parent,httpRuntime),BranchSignedLuaSession(parent,httpRuntime),BranchSignedPythonSession(parent,httpRuntime),BranchSignedDartSession(parent,httpRuntime),BranchSignedNativeSession(parent,httpRuntime,runtimes.nativeKernel),BranchSignedExtensionSession(parent,httpRuntime),BranchSignedNativeSdkSession(parent,httpRuntime,nativeSdkPackages,nativeSdkTransport)).also{it.setMemoryPressure(parent.memoryPressure())} }''')
    change(engine,'    internal fun prepareDirectJs(profile:Int,draft:BranchDirectJsImport.Draft,active:()->Boolean):BranchPluginReview {','''    internal fun prepareNativePackage(profile:Int,bytes:ByteArray,originOverride:String="",active:()->Boolean):BranchPluginReview {
        require(active())
        val inv=BranchNativePackageInventory.inspect(bytes)
        require(!inv.nativeLibraries) { "Packages containing native .so libraries cannot be installed in the isolated runtime" }
        val json=org.json.JSONObject(inv.manifest)
        val cloud=json.has("pluginClassName");val flix=json.has("providerClassName")
        require(cloud!=flix) { "Unrecognized native extension manifest" }
        val format=if(cloud)BranchNativeFormat.CLOUDSTREAM_NATIVE else BranchNativeFormat.FLIXCLUSIVE_NATIVE
        val eco=BranchAuthorizedNativeSdk.ecosystem(format)!!
        val entry=json.optString(if(cloud)"pluginClassName" else "providerClassName")
        require(inv.definesEntrypoint(entry)) { "Manifest entrypoint not found in package DEX" }
        val origins=linkedSetOf<String>()
        for(raw in listOf(originOverride.trim(),json.optString("repositoryUrl"),json.optString("website"),json.optString("baseUrl"),json.optString("url"))){
            if(raw.isNotBlank()) runCatching{ BranchOriginPolicy.http(raw).also{require(it.scheme=="https")} }.getOrNull()?.let{origins.add(BranchOriginPolicy.origin(it))}
        }
        require(origins.isNotEmpty()) { "Provide a valid HTTPS origin (e.g. https://example.com) for this native extension" }
        val types=listOf("movie","series")
        val artifact=("BRANCH-NATIVE-SDK-1\\necosystem\\t$eco\\nentrypoint\\t$entry\\nsha256\\t${inv.sha256}\\n"+
            origins.joinToString("\\n"){"origin\\t$it"}+"\\n"+types.joinToString("\\n"){"type\\t$it"}+"\\n").toByteArray(Charsets.UTF_8)
        val hash=BranchProviderPackage.sha256(artifact)
        val ops=setOf(BranchProviderOperation.CATALOG,BranchProviderOperation.SEARCH,BranchProviderOperation.META,BranchProviderOperation.EPISODES,BranchProviderOperation.STREAM)
        val manifest=BranchProviderManifest(1,"${BranchDirectJsImport.ID_PREFIX}${format.key}.${inv.sha256}","1.0.0",
            format,BranchRuntimeComponent.HTTP_JSON,1,1,BranchExtensionModule.ENTRYPOINT,origins.toList(),ops,hash,BranchDirectJsImport.KEY_ID)
        val packageWasStored = nativeSdkPackages.load(profile,inv.sha256) != null
        nativeSdkPackages.save(profile,inv.sha256,bytes)
        val draft=BranchDirectJsImport.Draft(format,origins.first(),origins.first(),"movie")
        return try {
            installer.prepareLocal(profile,BranchDirectJsImport.Prepared(draft,manifest,artifact),localImportKey(),active)
        } catch (e: Exception) {
            if (!packageWasStored) nativeSdkPackages.remove(profile,inv.sha256)
            throw e
        }
    }
    internal fun prepareDirectJs(profile:Int,draft:BranchDirectJsImport.Draft,active:()->Boolean):BranchPluginReview {''')
    change(engine,'''        BranchSignedCatalogRouter.providerFromBase(base)?.let { provider->
            signedVault.store.remove(profileId,provider)
            signedCatalog.evict(profileId,provider)
            return
        }''','''        BranchSignedCatalogRouter.providerFromBase(base)?.let { provider->
            signedVault.store.remove(profileId,provider)
            signedCatalog.evict(profileId,provider)
            if(provider.startsWith("${BranchDirectJsImport.ID_PREFIX}cloudstream-native.")||provider.startsWith("${BranchDirectJsImport.ID_PREFIX}flixclusive-native.")){
                nativeSdkPackages.remove(profileId,provider.substringAfterLast('.'))
            }
            return
        }''')

    host=core/'BranchMobileHost.kt'
    change(host,'    fun removeProfile(profile: Int) { m3u.removeProfile(profile); personal.removeProfile(profile); vault.removeProfile(profile) }',
        '''    fun prepareNativePackage(profile: Int, bytes: ByteArray, originOverride: String = "", active: () -> Boolean): SignedPreview {
        signedReview = null
        val review = engine.prepareNativePackage(profile, bytes, originOverride, active)
        val token = java.util.UUID.randomUUID().toString()
        signedReview = token to review
        val manifest = review.manifest
        return SignedPreview(token, listOf(
            "Provider: ${manifest.providerId}",
            "Format: ${BranchAuthorizedNativeSdk.label(manifest.format) ?: manifest.format.key}",
            "Allowed origins: ${manifest.origins.joinToString()}"
        ).joinToString("\\n"), review.updateCandidate != null)
    }
    fun cleanupNativePackage(profile: Int, sha256: String) { engine.nativeSdkPackages.remove(profile, sha256) }
    fun removeProfile(profile: Int) { m3u.removeProfile(profile); personal.removeProfile(profile); vault.removeProfile(profile); engine.nativeSdkPackages.removeProfile(profile) }''')

    # 10. Wire Mobile Runtime, Inspection UI & Source Filtering
    origins=common/'features/streams/BranchGenesisSources.kt'
    change(origins,'        "cloudstream", "cloudstream-cs3", "cloudstream-http" -> "CloudStream"','        "cloudstream", "cloudstream-cs3", "cloudstream-http", "cloudstream-native" -> "CloudStream"')
    change(origins,'        "flixclusive", "flixclusive-http" -> "Flixclusive"','        "flixclusive", "flixclusive-http", "flixclusive-native" -> "Flixclusive"')

    runtime=android/'core/network/BranchMobileRuntime.kt'
    change(runtime,'    suspend fun approveSigned(token: String, allowUpdates: Boolean): AddAddonResult = installMutex.withLock {',
        '''    suspend fun installNativePackage(bytes: ByteArray, originOverride: String = ""): AddAddonResult {
        val engine = host ?: return AddAddonResult.Error("Branch Giant Engine not ready")
        val id = profile(true) ?: return AddAddonResult.Error("Sign in and select a profile first")
        val sha256 = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        return try {
            val preview = installMutex.withLock {
                withContext(Dispatchers.IO) { engine.prepareNativePackage(id, bytes, originOverride) { profile() == id } }
            }
            // Never delete the stored package here: the same sha may belong to an
            // already-installed provider (reinstall/update or tracking consent).
            approveSigned(preview.token, false)
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            AddAddonResult.Error(e.message ?: "Native package installation failed")
        }
    }
    suspend fun approveSigned(token: String, allowUpdates: Boolean): AddAddonResult = installMutex.withLock {''')

    # Update BranchNativeInspection to support optional isolated install of eligible packages
    (common/'features/addons/BranchNativeInspection.kt').write_text('''package com.nuvio.app.features.addons

import androidx.compose.runtime.Composable

internal data class BranchNativeInspectionResult(
    val report: String,
    val installableBytes: ByteArray? = null,
    val defaultOrigin: String = ""
)

@Composable
internal expect fun rememberBranchNativeInspector(onResult: (BranchNativeInspectionResult) -> Unit): () -> Unit

internal expect suspend fun installBranchNativePackage(bytes: ByteArray, originOverride: String = ""): AddAddonResult
''',encoding='utf-8')

    (ios/'features/addons/BranchNativeInspection.kt').write_text('''package com.nuvio.app.features.addons

import androidx.compose.runtime.Composable

@Composable
internal actual fun rememberBranchNativeInspector(onResult: (BranchNativeInspectionResult) -> Unit): () -> Unit =
    { onResult(BranchNativeInspectionResult("Native extension inspection is available only on Branch Mobile for Android.")) }

internal actual suspend fun installBranchNativePackage(bytes: ByteArray, originOverride: String): AddAddonResult =
    AddAddonResult.Error("Native extension runtime is available only on Branch Mobile for Android.")
''',encoding='utf-8')

    android_insp=android/'features/addons/BranchNativeInspection.kt'
    change(android_insp,'internal fun describeBranchNativePackage(bytes: ByteArray): String {','internal fun describeBranchNativePackage(bytes: ByteArray): BranchNativeInspectionResult {')
    change(android_insp,'''    return buildString {
        appendLine("$name · $version")
        appendLine("Format: $ecosystem")
        appendLine("Entrypoint: $entrypoint")
        appendLine("DEX files: ${inventory.dexCount}")
        appendLine("SDK references: ${inventory.sdkFamilies.joinToString().ifBlank { "None identified" }}")
        appendLine("Resources requested: ${manifest.optBoolean("requiresResources")}")
        appendLine("Native libraries: ${inventory.nativeLibraries}")
        appendLine("SDK namespace definitions: ${inventory.bundledSdk}")
        appendLine("SHA-256: ${inventory.sha256}")
        append("Inspection only. Not installed or executed. A compatible, isolated SDK runtime is still required.")
    }''','''    val eligible = !inventory.nativeLibraries
    val detectedOrigin = listOf(
        manifest.optString("repositoryUrl"),
        manifest.optString("website"),
        manifest.optString("baseUrl"),
        manifest.optString("url")
    ).firstOrNull { it.startsWith("https://") }.orEmpty()
    val report = buildString {
        appendLine("$name · $version")
        appendLine("Format: $ecosystem")
        appendLine("Entrypoint: $entrypoint")
        appendLine("DEX files: ${inventory.dexCount}")
        appendLine("SDK references: ${inventory.sdkFamilies.joinToString().ifBlank { "None identified" }}")
        appendLine("Resources requested: ${manifest.optBoolean("requiresResources")}")
        appendLine("Native libraries: ${inventory.nativeLibraries}")
        appendLine("SDK namespace definitions: ${inventory.bundledSdk}")
        appendLine("SHA-256: ${inventory.sha256}")
        append(if (eligible) "Eligible for Isolated Native SDK Runtime (:branch_native_sdk_worker). Real-world plugin compatibility is not yet device-verified."
               else "Blocked: packages with native .so libraries are not permitted in the isolated runtime.")
    }
    return BranchNativeInspectionResult(report, if (eligible) bytes else null, detectedOrigin)''')
    change(android_insp,'internal actual fun rememberBranchNativeInspector(onResult: (String) -> Unit): () -> Unit {','internal actual fun rememberBranchNativeInspector(onResult: (BranchNativeInspectionResult) -> Unit): () -> Unit {')
    change(android_insp,'                    callback.value("Inspection failed. Package was not installed.\\n" + (e.message ?: "Invalid package").take(200))',
        '                    callback.value(BranchNativeInspectionResult("Inspection failed. Package was not installed.\\n" + (e.message ?: "Invalid package").take(200)))')
    with android_insp.open('a',encoding='utf-8') as f:
        f.write('''
internal actual suspend fun installBranchNativePackage(bytes: ByteArray, originOverride: String): AddAddonResult =
    com.nuvio.app.core.network.BranchMobileRuntime.installNativePackage(bytes, originOverride)
''')

    store=common/'features/addons/BranchExtensionStore.kt'
    change(store,'    var nativeInspection by remember { mutableStateOf<String?>(null) }',
        '    var nativeInspection by remember { mutableStateOf<BranchNativeInspectionResult?>(null) }')
    change(store,'''    nativeInspection?.let { report ->
        AlertDialog(onDismissRequest = { nativeInspection = null },
            title = { Text("Native extension compatibility") },
            text = { Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) { Text(report) } },
            confirmButton = { TextButton(onClick = { nativeInspection = null }) { Text("Done") } })
    }''','''    nativeInspection?.let { result ->
        var originInput by remember(result) { mutableStateOf(result.defaultOrigin) }
        AlertDialog(onDismissRequest = { nativeInspection = null },
            title = { Text("Native extension compatibility") },
            text = {
                Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState())) {
                    Text(result.report)
                    if (result.installableBytes != null) {
                        Spacer(Modifier.height(12.dp))
                        OutlinedTextField(
                            value = originInput,
                            onValueChange = { originInput = it },
                            label = { Text("Allowed HTTPS origin") },
                            placeholder = { Text("https://example.com") },
                            singleLine = true,
                            modifier = Modifier.fillMaxWidth()
                        )
                    }
                }
            },
            dismissButton = result.installableBytes?.let { pkgBytes ->
                {
                    TextButton(enabled = !installBusy, onClick = {
                        val origin = originInput.trim()
                        nativeInspection = null
                        installBusy = true
                        scope.launch {
                            try {
                                val res = installBranchNativePackage(pkgBytes, origin)
                                message = if (res is AddAddonResult.Success) "Installed in Isolated Native SDK Runtime"
                                          else (res as? AddAddonResult.Error)?.message ?: "Native install failed"
                            } finally { installBusy = false }
                        }
                    }) { Text("Install in Isolated Runtime") }
                }
            },
            confirmButton = { TextButton(onClick = { nativeInspection = null }) { Text("Done") } })
    }''')

    # 11. Unit test for bounded IPC wire framing
    (tests/'BranchIsolatedNativeSdkWireTest.java').write_text('''package com.nuvio.tv.core.universal;

import java.io.IOException;
import java.util.Collections;
import java.util.UUID;

/** Unit checks for bounded IPC framing in BranchIsolatedNativeSdkWire. */
public final class BranchIsolatedNativeSdkWireTest {
    static void check(boolean v) { if (!v) throw new AssertionError(); }
    static void reject(RunnableWithIo r) throws Exception {
        try { r.run(); } catch (IOException e) { return; }
        throw new AssertionError("Expected IOException");
    }
    interface RunnableWithIo { void run() throws IOException; }

    @org.junit.Test public void wireChecks() throws Exception { main(new String[0]); }

    public static void main(String[] args) throws Exception {
        UUID id = UUID.randomUUID();
        byte[] pkg = new byte[] { 1, 2, 3, 4 };
        byte[] startBytes = BranchIsolatedNativeSdkWire.encodeStart(
            new BranchIsolatedNativeSdkWire.Start(id, "cloudstream", "sample.Plugin", "SEARCH", "movie", "matrix", "", "", 1, pkg));
        BranchIsolatedNativeSdkWire.Start s = BranchIsolatedNativeSdkWire.decodeStart(startBytes);
        check(s.id.equals(id) && "cloudstream".equals(s.ecosystem) && "sample.Plugin".equals(s.entrypoint) && s.page == 1 && s.packageBytes.length == 4);

        byte[] fetchBytes = BranchIsolatedNativeSdkWire.encodeFetch(
            new BranchIsolatedNativeSdkWire.Fetch(id, 7, "https://example.com/api", "GET", Collections.singletonMap("Accept", "application/json"), null));
        BranchIsolatedNativeSdkWire.Fetch f = BranchIsolatedNativeSdkWire.decodeFetch(fetchBytes);
        check(f.id.equals(id) && f.seq == 7 && "https://example.com/api".equals(f.url) && f.body == null);

        byte[] replyBytes = BranchIsolatedNativeSdkWire.encodeReply(
            new BranchIsolatedNativeSdkWire.Reply(id, 7, 200, "https://example.com/api", Collections.emptyMap(), "{}".getBytes()));
        BranchIsolatedNativeSdkWire.Reply r = BranchIsolatedNativeSdkWire.decodeReply(replyBytes);
        check(r.id.equals(id) && r.seq == 7 && r.status == 200 && r.body.length == 2);

        byte[] resultBytes = BranchIsolatedNativeSdkWire.encodeResult(
            new BranchIsolatedNativeSdkWire.Result(id, true, "[]", ""));
        BranchIsolatedNativeSdkWire.Result res = BranchIsolatedNativeSdkWire.decodeResult(resultBytes);
        check(res.id.equals(id) && res.ok && "[]".equals(res.payloadJson));

        reject(() -> BranchIsolatedNativeSdkWire.decodeStart(new byte[] { 0, 1, 2 }));
        reject(() -> BranchIsolatedNativeSdkWire.encodeStart(
            new BranchIsolatedNativeSdkWire.Start(id, "cloudstream", "a.B", "SEARCH", "movie", "", "", "", 1, new byte[BranchIsolatedNativeSdkWire.MAX_PACKAGE + 1])));
        System.out.println("Native SDK wire: 6 checks passed");
    }
}
''',encoding='utf-8')

    (tests/'BranchNativeSdkIntegrationTest.java').write_text('''package com.nuvio.tv.core.universal;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.UUID;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** End-to-end Java integration checks across inventory inspection and isolated IPC framing. */
public final class BranchNativeSdkIntegrationTest {
    static byte[] dex(String entrypoint, String sdkDescriptor) {
        String[] names = {"L" + entrypoint.replace('.', '/') + ";", sdkDescriptor};
        ByteBuffer b = ByteBuffer.allocate(320).order(ByteOrder.LITTLE_ENDIAN);
        b.put("dex\\n035".getBytes(StandardCharsets.US_ASCII)).put((byte) 0);
        b.putInt(32, 320).putInt(36, 112).putInt(40, 0x12345678);
        b.putInt(56, 2).putInt(60, 112).putInt(64, 2).putInt(68, 120).putInt(96, 1).putInt(100, 128);
        b.putInt(120, 0).putInt(124, 1).putInt(128, 0);
        int off = 160;
        for (int i = 0; i < names.length; i++) {
            byte[] s = names[i].getBytes(StandardCharsets.US_ASCII);
            b.putInt(112 + i * 4, off); b.position(off); b.put((byte) s.length).put(s).put((byte) 0); off = b.position();
        }
        return b.array();
    }

    static byte[] pkg(String manifestJson, byte[] dexBytes) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (ZipOutputStream z = new ZipOutputStream(out)) {
            z.putNextEntry(new ZipEntry("manifest.json"));
            z.write(manifestJson.getBytes(StandardCharsets.UTF_8));
            z.closeEntry();
            z.putNextEntry(new ZipEntry("classes.dex"));
            z.write(dexBytes);
            z.closeEntry();
        }
        return out.toByteArray();
    }

    static void check(boolean v) { if (!v) throw new AssertionError(); }

    @org.junit.Test public void integrationChecks() throws Exception { main(new String[0]); }

    public static void main(String[] args) throws Exception {
        byte[] cs3 = pkg("{\\"name\\":\\"CS Sample\\",\\"version\\":1,\\"pluginClassName\\":\\"sample.CsPlugin\\"}",
            dex("sample.CsPlugin", "Lcom/lagradost/cloudstream3/MainAPI;"));
        BranchNativePackageInventory csInv = BranchNativePackageInventory.inspect(cs3);
        check(csInv.definesEntrypoint("sample.CsPlugin") && csInv.sdkFamilies.contains("CloudStream SDK") && !csInv.nativeLibraries);

        byte[] flx = pkg("{\\"id\\":\\"fx1\\",\\"name\\":\\"FX Sample\\",\\"versionCode\\":1,\\"versionName\\":\\"1.0\\",\\"providerClassName\\":\\"sample.FxProvider\\"}",
            dex("sample.FxProvider", "Lcom/flixclusive/provider/Provider;"));
        BranchNativePackageInventory flxInv = BranchNativePackageInventory.inspect(flx);
        check(flxInv.definesEntrypoint("sample.FxProvider") && flxInv.sdkFamilies.contains("Flixclusive SDK") && !flxInv.nativeLibraries);

        String[] ops = {"CATALOG", "SEARCH", "META", "EPISODES", "STREAM"};
        for (String op : ops) {
            UUID id = UUID.randomUUID();
            byte[] start = BranchIsolatedNativeSdkWire.encodeStart(
                new BranchIsolatedNativeSdkWire.Start(id, "cloudstream", "sample.CsPlugin", op, "series", "q", "r", "e", 1, cs3));
            BranchIsolatedNativeSdkWire.Start decoded = BranchIsolatedNativeSdkWire.decodeStart(start);
            check(op.equals(decoded.operation) && decoded.packageBytes.length == cs3.length);
        }

        UUID id = UUID.randomUUID();
        byte[] postFetch = BranchIsolatedNativeSdkWire.encodeFetch(
            new BranchIsolatedNativeSdkWire.Fetch(id, 1, "https://example.invalid/api", "POST",
                Collections.singletonMap("Content-Type", "application/json"), "{\\"k\\":\\"v\\"}"));
        BranchIsolatedNativeSdkWire.Fetch decodedFetch = BranchIsolatedNativeSdkWire.decodeFetch(postFetch);
        check("POST".equals(decodedFetch.method) && "{\\"k\\":\\"v\\"}".equals(decodedFetch.body));
        System.out.println("Native SDK integration: 4 checks passed");
    }
}
''',encoding='utf-8')


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--branch-source',type=Path,required=True)
    ap.add_argument('--mobile-source',type=Path,required=True)
    ap.add_argument('--rust-static-root',type=Path,required=True)
    ap.add_argument('--badges',type=Path,required=True)
    ap.add_argument('--badges-license',type=Path,required=True)
    a=ap.parse_args(); b=a.branch_source.resolve(); m=a.mobile_source.resolve()
    assert 'GNU GENERAL PUBLIC LICENSE' in (m/'LICENSE').read_text()
    assert (a.rust_static_root/'arm64-v8a/libbranch_provider_rust.a').is_file()
    assert a.badges.is_file() and hashlib.sha1(b'blob '+str(a.badges.stat().st_size).encode()+b'\0'+a.badges.read_bytes()).hexdigest()=='2126b49cf03ce5a685bb34618a1f6dff682e49d1'
    assert hashlib.sha1(b'blob '+str(a.badges_license.stat().st_size).encode()+b'\0'+a.badges_license.read_bytes()).hexdigest()=='e3fff8e1fb8ae4127f74f49ce641ba4452cedf31'
    original=b/'app/src/main/java/com/nuvio/tv/core'; module=m/'branchEngine'; assert not module.exists()
    core=module/'src/main/java/com/nuvio/tv/core'; core.mkdir(parents=True)
    inventory={}
    def copy(src,dst):
        dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
        inventory[str(dst.relative_to(m))]=hashlib.sha256(src.read_bytes()).hexdigest()
    for directory in ('universal','m3u','personal','moviebox'):
        for file in sorted((original/directory).iterdir()):
            if file.suffix in ('.kt','.java'): copy(file,core/directory/file.name)
    for rel in ('addon/BridgeSourceFormat.kt','profile/ProfileScopedCredentialStore.kt','profile/ProtectedProfilePreferences.kt','plugin/NativeExtensionSource.kt'):
        copy(original/rel,core/rel)
    full=b/'app/src/full/java/com/nuvio/tv/core'
    for rel in ('universal/BranchAndroidIsolatedJs.kt','universal/BranchIsolatedJsService.kt','plugin/NativeExtensionRuntime.kt'):
        copy(full/rel,core/rel)
    # Old TV interceptor depended on TV ProfileManager and AddonPreferences. Keep the existing
    # source engine; the mobile host below supplies the equivalent profile/registration checks.
    p=core/'m3u/NativeM3uSource.kt'; s=p.read_text(); s=s[:s.index('/** Reserved virtual host intercepted before networking')]
    s=s.replace('import com.nuvio.tv.core.profile.ProfileManager\n',''); p.write_text(s)
    # The new Android app constructs the same engine by hand instead of Hilt-generated injection.
    for p in core.rglob('*.kt'):
        s=p.read_text(); s=s.replace('import dagger.hilt.android.qualifiers.ApplicationContext\n','').replace('@ApplicationContext ','')
        s=s.replace('com.nuvio.tv.BuildConfig.FLAVOR == "full"','true').replace('com.nuvio.tv.BuildConfig.FLAVOR=="full"','true')
        p.write_text(s)
    cpp=module/'src/main/cpp'; cpp.mkdir(); copy(b/'app/src/main/cpp/CMakeLists.txt',cpp/'CMakeLists.txt')
    for file in (b/'app/src/main/cpp/branch_native').rglob('*'):
        if file.is_file() and 'target' not in file.parts: copy(file,cpp/'branch_native'/file.relative_to(b/'app/src/main/cpp/branch_native'))
    # Reuse the upstream app's own QuickJS runtime at run time, and its actual API at compile time.
    aar=m/'composeApp/libs/quickjs-kt-android-1.0.5-nuvio.aar'; assert aar.is_file(),aar
    (module/'libs').mkdir();
    with zipfile.ZipFile(aar) as z: (module/'libs/quickjs-api.jar').write_bytes(z.read('classes.jar'))
    (module/'build.gradle.kts').write_text('''plugins { alias(libs.plugins.androidLibrary) }
android {
    namespace = "com.branch.engine"
    compileSdk = libs.versions.android.compileSdk.get().toInt()
    compileSdkMinor = libs.versions.android.compileSdkMinor.get().toInt()
    defaultConfig {
        minSdk = libs.versions.android.minSdk.get().toInt()
        ndk { abiFilters += "arm64-v8a" }
        externalNativeBuild { cmake { arguments += listOf("-DBRANCH_RUST_STATIC_ROOT=" + providers.gradleProperty("branch.rustStaticRoot").get(), "-DBRANCH_ENABLE_DOVI=OFF") } }
    }
    ndkVersion = "29.0.14206865"
    externalNativeBuild { cmake { path = file("src/main/cpp/CMakeLists.txt"); version = "3.22.1" } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_11; targetCompatibility = JavaVersion.VERSION_11 }
}
dependencies {
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.google.code.gson:gson:2.11.0")
    implementation("com.hierynomus:smbj:0.14.0")
    implementation("javax.inject:javax.inject:1")
    implementation(libs.kotlinx.coroutines.core)
    compileOnly(files("libs/quickjs-api.jar"))
}
''')
    (module/'src/main/AndroidManifest.xml').write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application><service android:name="com.nuvio.tv.core.universal.BranchIsolatedJsService" android:exported="false" android:isolatedProcess="true" android:process=":branch_js_worker" /></application></manifest>''')
    (core/'universal/BranchMobileHost.kt').write_text('''package com.nuvio.tv.core.universal

import android.content.Context
import com.google.gson.Gson
import com.nuvio.tv.core.m3u.NativeM3uSource
import com.nuvio.tv.core.personal.NativePersonalSource
import okhttp3.Interceptor
import okhttp3.Response
import okhttp3.Protocol
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody

/** Android host for the original Branch engine. Never forwards virtual hosts to the network. */
class BranchMobileHost(context: Context) {
    private val ctx = context.applicationContext
    private val m3u = NativeM3uSource(ctx)
    private val personal = NativePersonalSource(ctx)
    private val vault = BranchSignedProviderVault(ctx)
    private val engine = BranchUniversalEngine(m3u, personal, vault, ctx)
    fun runtimeCapabilities() = engine.runtimeCapabilities()
    fun install(profile: Int, format: BranchNativeFormat, input: String) = engine.install(profile, format, input)
    fun remove(profile: Int, base: String) = engine.remove(profile, base)
    fun removeProfile(profile: Int) { m3u.removeProfile(profile); personal.removeProfile(profile); vault.removeProfile(profile) }
    fun interceptor(profile: () -> Int?, allowed: (Int, String) -> Boolean): Interceptor = Interceptor { chain ->
        val request = chain.request()
        val url = request.url
        if (url.host != NativeM3uSource.HOST) return@Interceptor chain.proceed(request)
        val id = profile()
        val parts = url.pathSegments
        val base = if (parts.size >= 3) "https://${NativeM3uSource.HOST}/${parts[0]}/${parts[1]}" else ""
        val valid = id != null && base.isNotEmpty() && allowed(id, base) && url.scheme == "https" && url.port == 443 && url.encodedUsername.isEmpty() && url.encodedPassword.isEmpty() && url.encodedQuery == null && url.encodedFragment == null
        val result = if (valid && id != null) engine.resolve(id,request.method,parts,url.encodedPath) { profile()==id && allowed(id,base) } else BranchEngineResult.Unavailable
        val (code,body) = when(result) {
            is BranchEngineResult.Success -> try { 200 to Gson().toJson(result.payload) } catch (_: Exception) { 502 to "{}" }
            BranchEngineResult.Unavailable -> 404 to "{}"
            BranchEngineResult.AdapterFailure -> 502 to "{}"
            BranchEngineResult.Busy -> 503 to "{}"
        }
        Response.Builder().request(request).protocol(Protocol.HTTP_1_1).code(code).message("Branch Giant Engine").header("Cache-Control", "no-store").body(body.toResponseBody("application/json".toMediaType())).build()
    }
}
''')
    settings=m/'settings.gradle.kts'
    change(settings,'rootProject.name = "Nuvio"','rootProject.name = "Branch-Mobile"')
    settings.write_text(settings.read_text()+'\ninclude(":branchEngine")\n')
    change(m/'composeApp/build.gradle.kts','implementation("com.squareup.okhttp3:okhttp:4.12.0")','implementation("com.squareup.okhttp3:okhttp:4.12.0")\n                implementation(project(":branchEngine"))')
    # Original mobile views, routes, player and resources are untouched.
    android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'
    network=android/'core/network/SharedOkHttpClient.kt'
    change(network,'OkHttpClient.Builder().dns(NuvioDns).build()','OkHttpClient.Builder().dns(NuvioDns).addInterceptor(BranchMobileRuntime.interceptor).build()')
    app=android/'NuvioApplication.kt'
    change(app,'        DnsPlatform.initialize(this)','''        val process = if (android.os.Build.VERSION.SDK_INT >= 28) Application.getProcessName() else runCatching { java.io.File("/proc/self/cmdline").readText().substringBefore('\\u0000') }.getOrDefault("")
        if (process == packageName) {
            DnsPlatform.initialize(this)
            com.nuvio.app.core.network.BranchMobileRuntime.initialize(this)
        }''')
    # Match the existing installed Branch mobile app identity. Signature continuity is still required.
    gradle=m/'androidApp/build.gradle.kts'
    change(gradle,'applicationId = "com.nuvio.media"','applicationId = "tv.branch.mobile"')
    change(gradle,'variant.applicationId.set("com.nuviodebug.com")','variant.applicationId.set("tv.branch.mobile.debug")')
    # Debug builds do not enable the upstream release-only ABI splits. Filter the app
    # itself, not just branchEngine; exclude non-ARM64 prebuilt AAR/Usenet JNI entries.
    change(gradle,'applicationId = "tv.branch.mobile"','applicationId = "tv.branch.mobile"\n        ndk { abiFilters += "arm64-v8a" }')
    change(gradle,'            useLegacyPackaging = true','            useLegacyPackaging = true\n            excludes += listOf("lib/armeabi-v7a/**", "lib/x86/**", "lib/x86_64/**")')
    change(gradle,'include("armeabi-v7a", "arm64-v8a", "x86", "x86_64")','include("arm64-v8a")')
    change(gradle,'abis = listOf("arm64-v8a", "armeabi-v7a", "x86", "x86_64")','abis = listOf("arm64-v8a")')
    change(gradle,'namespace = "com.nuvio.android"','namespace = "com.nuvio.android"\n    ndkVersion = "29.0.14206865"')
    change(gradle,'versionCode = releaseAppVersionCode','versionCode = providers.gradleProperty("branch.versionCode").get().toInt()')
    change(gradle,'versionName = releaseAppVersionName','versionName = releaseAppVersionName + "-Branch.Build" + providers.gradleProperty("branch.buildNumber").get()')
    res=m/'androidApp/src/main/res/mipmap-xxxhdpi'; res.mkdir(parents=True,exist_ok=True)
    manifest=m/'androidApp/src/main/AndroidManifest.xml'; s=manifest.read_text().replace('@string/app_name','Branch Mobile'); import re
    s=re.sub(r'(@mipmap/ic_launcher(?:_[a-z_]+)?)', '@mipmap/branch_mobile',s); manifest.write_text(s)
    assets=m/'androidApp/src/main/assets/branch'; assets.mkdir(parents=True,exist_ok=True)
    copy(a.badges,assets/'branch_fr_badges.json')
    copy(a.badges_license,assets/'FR-Badges-LICENSE.txt')
    copy(m/'LICENSE',assets/'NuvioMobile-Enhanced-GPL-3.0.txt')
    (assets/'credits.txt').write_text('Branch Mobile\nMade by Dhananjay\nBranch Giant Engine\nMobile base: NuvioMobile-Enhanced, GPL-3.0, '+REF+'\n')
    integrate_supabase_config(m,b,copy)
    integrate_remaining(m)
    integrate_signed(m)
    integrate_signed_file(m)
    integrate_branding(m,b)
    integrate_mobile_cleanup(m,b)
    integrate_branch_logos(m,Path(__file__).resolve().parent/'logos')
    integrate_mobile_video_splash(m,Path(__file__).resolve().parent/'splash'/'branch_mobile_splash.mp4')
    integrate_extension_store(m)
    integrate_repository_store(m)
    integrate_genesis_scheduler(m)
    integrate_genesis_sources(m)
    integrate_genesis_media(m)
    integrate_genesis_origins(m)
    integrate_genesis_catalog_keys(m)
    integrate_genesis_signed_pagination(m)
    integrate_genesis_playback(m)
    integrate_genesis_recovery(m)
    integrate_genesis_network(m)
    integrate_genesis_provider_bridges(m)
    integrate_genesis_native_inspection(m)
    integrate_genesis_native_sdk_runtime(m)
    (m/'branch-source-inventory.json').write_text(json.dumps({'reference':REF,'source_sha256':inventory,'status':'SOURCE INTEGRATED: existing engine, signed installer, FR-Badges, Branch branding, nine selectable logos, offline video splash, mobile email login layout and Extension Store; repository preview, Miru directory, signed update bridge, ranked playback recovery and network budget, CloudStream/Flixclusive/Luna author-provided HTTP bridge routes; bounded local .cs3/.flx package inspection and isolated native SDK runtime (:branch_native_sdk_worker) with CloudStream/Flixclusive compat shims; Android compile, real native extension device verification and signing continuity pending'},indent=2))
    print('Native mobile base integrated; copied',len(inventory),'verified source/assets. Not a release.')

if __name__=='__main__': main()

