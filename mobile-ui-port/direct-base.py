#!/usr/bin/env python3
"""Stage Branch's real Android engine in the pinned original mobile app.
No TV activity or skin is copied. This is source integration, not a completed release.
"""
from pathlib import Path
import argparse, hashlib, json, shutil, zipfile

REF = 'cb565881e59ea8b144bb4e5a9be34c2659dc8167'

def change(p, old, new):
    s=p.read_text(encoding='utf-8')
    assert s.count(old)==1, (str(p),old[:100],s.count(old))
    p.write_text(s.replace(old,new,1),encoding='utf-8')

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
    settings=m/'settings.gradle.kts'; settings.write_text(settings.read_text()+'\ninclude(":branchEngine")\n')
    change(m/'composeApp/build.gradle.kts','implementation("com.squareup.okhttp3:okhttp:4.12.0")','implementation("com.squareup.okhttp3:okhttp:4.12.0")\n                implementation(project(":branchEngine"))')
    # Original mobile views, routes, player and resources are untouched.
    android=m/'composeApp/src/androidMain/kotlin/com/nuvio/app'
    network=android/'core/network/SharedOkHttpClient.kt'
    change(network,'OkHttpClient.Builder().dns(NuvioDns).build()','OkHttpClient.Builder().dns(NuvioDns).addInterceptor(BranchMobileRuntime.interceptor).build()')
    (network.parent/'BranchMobileRuntime.kt').write_text('''package com.nuvio.app.core.network
import android.content.Context
import com.nuvio.tv.core.universal.BranchMobileHost
import com.nuvio.app.features.profiles.ProfileRepository
import com.nuvio.app.features.addons.AddonRepository
import okhttp3.Interceptor
import okhttp3.Response
import okhttp3.Protocol
import okhttp3.ResponseBody.Companion.toResponseBody

internal object BranchMobileRuntime {
    @Volatile private var host: BranchMobileHost? = null
    fun initialize(context: Context) { synchronized(this) { if (host == null) host = BranchMobileHost(context) } }
    private fun profile(): Int? = ProfileRepository.state.value.activeProfile?.let { if (it.usesPrimaryAddons) 1 else it.profileIndex }
    private fun allowed(profileId: Int, base: String): Boolean = profile() == profileId && AddonRepository.uiState.value.addons.any { it.enabled && it.manifestUrl.trimEnd('/') == "$base/manifest.json" }
    val interceptor = Interceptor { chain ->
        if (chain.request().url.host != "branch-local.invalid") chain.proceed(chain.request()) else {
            val engine = host
            if (engine == null) Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1).code(503).message("Branch engine not ready").body("{}".toResponseBody()).build()
            else engine.interceptor(::profile,::allowed).intercept(chain)
        }
    }
}
''')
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
    change(gradle,'include("armeabi-v7a", "arm64-v8a", "x86", "x86_64")','include("arm64-v8a")')
    change(gradle,'abis = listOf("arm64-v8a", "armeabi-v7a", "x86", "x86_64")','abis = listOf("arm64-v8a")')
    change(gradle,'namespace = "com.nuvio.android"','namespace = "com.nuvio.android"\n    ndkVersion = "29.0.14206865"')
    change(gradle,'versionCode = releaseAppVersionCode','versionCode = providers.gradleProperty("branch.versionCode").get().toInt()')
    change(gradle,'versionName = releaseAppVersionName','versionName = releaseAppVersionName + "-Branch.Build" + providers.gradleProperty("branch.buildNumber").get()')
    res=m/'androidApp/src/main/res/mipmap-xxxhdpi'; res.mkdir(parents=True,exist_ok=True)
    copy(b/'app/src/main/res/mipmap-xxxhdpi/ic_launcher_cinema.png',res/'branch_mobile.png')
    manifest=m/'androidApp/src/main/AndroidManifest.xml'; s=manifest.read_text().replace('@string/app_name','Branch Mobile'); import re
    s=re.sub(r'(@mipmap/ic_launcher(?:_[a-z_]+)?)', '@mipmap/branch_mobile',s); manifest.write_text(s)
    assets=m/'androidApp/src/main/assets/branch'; assets.mkdir(parents=True,exist_ok=True)
    copy(a.badges,assets/'branch_fr_badges.json')
    copy(a.badges_license,assets/'FR-Badges-LICENSE.txt')
    copy(m/'LICENSE',assets/'NuvioMobile-Enhanced-GPL-3.0.txt')
    (assets/'credits.txt').write_text('Branch Mobile\nMade by Dhananjay\nBranch Giant Engine\nMobile base: NuvioMobile-Enhanced, GPL-3.0, '+REF+'\n')
    (m/'branch-source-inventory.json').write_text(json.dumps({'reference':REF,'source_sha256':inventory,'status':'ENGINE SOURCE STAGED; installer, FR-Badges binding, lifecycle and compiled/device verification pending'},indent=2))
    print('Native mobile base staged; copied',len(inventory),'verified source/assets. Not a release.')

if __name__=='__main__': main()
