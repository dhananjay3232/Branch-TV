#!/usr/bin/env python3
"""Original NuvioMobile-Enhanced visual port for Branch. GPL-3.0 source.
Only UI presentation is adapted; Branch search calls and playback remain unchanged.
This is deliberately partial until all reference screen mappings are implemented.
"""
from pathlib import Path
import argparse
import shutil

UPSTREAM_REF = "cb565881e59ea8b144bb4e5a9be34c2659dc8167"
UPSTREAM_UI = Path("composeApp/src/commonMain/kotlin/com/nuvio/app/core/ui")
UPSTREAM_FONTS = Path("composeApp/src/commonMain/composeResources/font")
FONTS = ("jetbrains_sans_regular", "jetbrains_sans_semibold", "jetbrains_sans_bold")

def replace(s, old, new):
    assert s.count(old) == 1, (old[:100], s.count(old))
    return s.replace(old, new, 1)

def port_search_input(screen: Path):
    s = screen.read_text(encoding="utf-8")
    s = replace(s, "import androidx.compose.material.icons.filled.Search\n", """import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.rounded.Close
import com.nuvio.app.core.ui.NuvioTokens as OriginalMobileTokens
import com.nuvio.app.core.ui.originalMobileTokens
import com.nuvio.app.core.ui.originalMobileBodyStyle
""")
    s = replace(s, "val cinemaSearch = LocalCinemaStyle.current",
        'val cinemaSearch = LocalCinemaStyle.current && com.nuvio.tv.BuildConfig.BRANCH_TARGET != "mobile"')
    s = replace(s, "    var isDiscoverButtonFocused by remember { mutableStateOf(false) }",
        '''    val originalMobileUi = com.nuvio.tv.BuildConfig.BRANCH_TARGET == "mobile"
    val originalTokens = originalMobileTokens()
    val originalBody = originalMobileBodyStyle()
    var isDiscoverButtonFocused by remember { mutableStateOf(false) }''')
    s = replace(s, ".padding(horizontal = NuvioTheme.spacing.xxxl)\n            .focusGroup(),",
        ".padding(horizontal = if (originalMobileUi) 16.dp else NuvioTheme.spacing.xxxl)\n            .focusGroup(),")
    old = '''            shape = RoundedCornerShape(NuvioTheme.radii.md),
            placeholder = {
                Text(
                    text = stringResource(R.string.search_placeholder),
                    color = NuvioTheme.colors.TextTertiary
                )
            },
            textStyle = TextStyle(
                textDirection = TextDirection.Content
            ),
            colors = TextFieldDefaults.colors('''
    new = '''            shape = RoundedCornerShape(if (originalMobileUi) OriginalMobileTokens.Radius.xl else NuvioTheme.radii.md),
            placeholder = {
                if (originalMobileUi) {
                    androidx.compose.material3.Text(
                        text = stringResource(R.string.search_placeholder),
                        color = originalTokens.colors.textMuted,
                        style = originalBody
                    )
                } else {
                    Text(
                        text = stringResource(R.string.search_placeholder),
                        color = NuvioTheme.colors.TextTertiary
                    )
                }
            },
            textStyle = if (originalMobileUi) originalBody.copy(
                textDirection = TextDirection.Content, color = originalTokens.colors.textPrimary
            ) else TextStyle(textDirection = TextDirection.Content),
            trailingIcon = if (originalMobileUi && query.isNotBlank()) {
                {
                    androidx.compose.material3.IconButton(onClick = {
                        runCatching { searchFocusRequester.requestFocus() }
                        onQueryCleared()
                    }) {
                        androidx.compose.material3.Icon(
                            imageVector = Icons.Rounded.Close,
                            contentDescription = stringResource(R.string.cd_clear_search),
                            tint = originalTokens.colors.textMuted
                        )
                    }
                }
            } else null,
            colors = if (originalMobileUi) androidx.compose.material3.OutlinedTextFieldDefaults.colors(
                focusedBorderColor = originalTokens.colors.borderFocus,
                unfocusedBorderColor = originalTokens.colors.borderDefault,
                focusedContainerColor = originalTokens.colors.surfaceCard,
                unfocusedContainerColor = originalTokens.colors.surfaceCard,
                cursorColor = originalTokens.colors.accent
            ) else TextFieldDefaults.colors('''
    s = replace(s, old, new)
    s = replace(s, "        if (query.isNotEmpty()) {\n            var isClearButtonFocused",
        "        if (!originalMobileUi && query.isNotEmpty()) {\n            var isClearButtonFocused")
    screen.write_text(s, encoding="utf-8")

def apply_foundation(branch: Path, reference: Path):
    upstream = reference / UPSTREAM_UI
    assert "GNU GENERAL PUBLIC LICENSE" in (reference / "LICENSE").read_text()
    components = (upstream / "Components.kt").read_text()
    theme = (upstream / "Theme.kt").read_text()
    # Ensure our Android adapter comes from the pinned reference's actual field and type scale.
    for anchor in ("fun NuvioInputField(", "focusedBorderColor = tokens.colors.borderFocus",
                   "focusedContainerColor = containerColor", "cursorColor = tokens.colors.accent"):
        assert anchor in components, anchor
    for anchor in ("fontSize = NuvioTokens.Type.bodyApp", "lineHeight = NuvioTokens.LineHeight.bodyApp"):
        assert anchor in theme, anchor
    target = branch / "app/src/main/java/com/nuvio/app/core/ui"
    target.mkdir(parents=True, exist_ok=True)
    for filename in ("Tokens.kt", "ThemeColors.kt", "CustomThemeColors.kt", "CustomThemePalette.kt", "ThemeAccent.kt"):
        shutil.copyfile(upstream / filename, target / filename)
    # Keep the palette enum, but translate platform-specific resource labels at the call site.
    app_theme = (upstream / "AppTheme.kt").read_text(encoding="utf-8")
    enum_start = app_theme.index("enum class AppTheme {")
    enum_end = app_theme.index("\n}", enum_start) + 2
    (target / "AppTheme.kt").write_text("package com.nuvio.app.core.ui\n\n" + app_theme[enum_start:enum_end] + "\n", encoding="utf-8")
    fonts = branch / "app/src/main/res/font"
    fonts.mkdir(parents=True, exist_ok=True)
    for name in FONTS:
        p = reference / UPSTREAM_FONTS / f"{name}.ttf"
        assert p.is_file() and p.stat().st_size > 1000, p
        shutil.copyfile(p, fonts / f"branch_original_{name}.ttf")
    # Android resource bindings replace only Compose Multiplatform's generated font access.
    (target / "BranchOriginalMobileStyle.kt").write_text("""package com.nuvio.app.core.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import com.nuvio.tv.R

// Source: NuvioMobile-Enhanced, GPL-3.0, pinned commit cb565881e59ea8b144bb4e5a9be34c2659dc8167.
private val originalFont = FontFamily(
    Font(R.font.branch_original_jetbrains_sans_bold, FontWeight.Bold),
    Font(R.font.branch_original_jetbrains_sans_semibold, FontWeight.SemiBold),
    Font(R.font.branch_original_jetbrains_sans_regular, FontWeight.Normal)
)

internal fun originalMobileTokens() = defaultNuvioThemeTokens(
    ThemeColors.White, amoled = false, colorScheme = null
)

@Composable
internal fun originalMobileBodyStyle() = TextStyle(
    fontFamily = originalFont,
    fontSize = NuvioTokens.Type.bodyApp,
    lineHeight = NuvioTokens.LineHeight.bodyApp,
    fontWeight = FontWeight.Normal
)
""", encoding="utf-8")
    # Reuse the reference's full typography and color definitions, with Android font binding.
    style_file = target / "BranchOriginalMobileStyle.kt"
    style = style_file.read_text(encoding="utf-8")
    scheme = theme[theme.index("private fun contentColorFor("):theme.index("private val JetBrainsSans:")]
    typography = theme[theme.index("private val NuvioTypography:"):theme.index("private val NuvioTypeTokens:")]
    typography = typography.replace("JetBrainsSans", "originalFont")
    style_file.write_text(style + "\n" + scheme + typography + """
private val originalPalette = staticCompositionLocalOf { ThemeColors.White }
val MaterialTheme.themePalette: ThemeColorPalette
    @Composable
    @ReadOnlyComposable
    get() = originalPalette.current

@Composable
internal fun OriginalMobileTheme(content: @Composable () -> Unit) {
    val palette = ThemeColors.White
    val scheme = buildColorScheme(palette, amoled = false)
    CompositionLocalProvider(
        LocalNuvioThemeTokens provides defaultNuvioThemeTokens(palette, false, scheme),
        originalPalette provides palette
    ) {
        MaterialTheme(colorScheme = scheme, typography = NuvioTypography, content = content)
    }
}
""", encoding="utf-8")
    # Preserve upstream license and attribution in the reconstructed source.
    notices = branch / "app/src/main/assets/licenses"
    notices.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(reference / "LICENSE", notices / "NuvioMobile-Enhanced-GPL-3.0.txt")

def port_navigation(branch: Path, reference: Path):
    upstream = reference / UPSTREAM_UI
    target = branch / "app/src/main/java/com/nuvio/app/core/ui"
    # Original Android floating pill, refraction, motion and gestures. The sole
    # resource adapter replaces KMP DrawableResource with Android resource IDs.
    for filename in (
        "FloatingNavigationBar.kt",
        "glass/LiquidGlass.kt", "glass/LiquidGlassEffectSettings.kt", "glass/LiquidGlassNavigationSurfaces.kt",
        "jelly/JellyDrawing.kt", "jelly/JellyMotion.kt", "jelly/JellySpring.kt", "jelly/JellyTabs.kt",
    ):
        content = (upstream / filename).read_text(encoding="utf-8")
        if filename == "FloatingNavigationBar.kt":
            content = replace(content, "import org.jetbrains.compose.resources.DrawableResource\n", "")
            content = replace(content, "val drawable: DrawableResource? = null,", "val drawable: Int? = null,")
            content = replace(content, "internal expect val floatingNavigationGlowSupported: Boolean",
                "internal val floatingNavigationGlowSupported: Boolean\n    get() = android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.TIRAMISU")
        if filename == "jelly/JellyTabs.kt":
            content = replace(content, "import org.jetbrains.compose.resources.painterResource",
                "import androidx.compose.ui.res.painterResource")
        dest = target / filename
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    nav_source = (upstream / "NavigationBar.kt").read_text()
    nav_state = nav_source[nav_source.index("@Stable\nclass NuvioNavBarScrollState"):nav_source.index("/** Beyond this")]
    (target / "OriginalNavigationState.kt").write_text("""package com.nuvio.app.core.ui
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Stable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp

internal val nuvioBottomNavigationExtraVerticalPadding: Dp = 6.dp
@Composable
internal fun nuvioBottomNavigationBarInsets(): WindowInsets = WindowInsets.navigationBars

""" + nav_state, encoding="utf-8")
    bg = target / "background"
    bg.mkdir(exist_ok=True)
    # Exact upstream default when no custom glass image is configured. The live
    # navigation backdrop still uses the upstream Android blur and refraction.
    (bg / "BranchDefaultGlass.kt").write_text("""package com.nuvio.app.core.ui.background
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Shape
@Composable
internal fun Modifier.appGlassBackdrop(shape: Shape): Modifier = this
""", encoding="utf-8")
    drawable = branch / "app/src/main/res/drawable"
    drawable.mkdir(parents=True, exist_ok=True)
    for name in ("sidebar_search", "sidebar_library"):
        shutil.copyfile(reference / "composeApp/src/commonMain/composeResources/drawable" / f"{name}.xml",
            drawable / f"branch_original_{name}.xml")
    gradle = branch / "app/build.gradle.kts"
    s = gradle.read_text()
    if 'implementation("io.github.kyant0:backdrop:2.0.1")' not in s:
        s = replace(s, '    implementation("androidx.compose.material3:material3")',
            '    implementation("androidx.compose.material3:material3")\n    implementation("io.github.kyant0:backdrop:2.0.1")')
        gradle.write_text(s)
    port_navigation_host(branch / "app/src/main/java/com/nuvio/tv/MainActivity.kt")

def port_navigation_host(main: Path):
    s = main.read_text(encoding="utf-8")
    s = replace(s, "import androidx.compose.material.icons.filled.Home\n", """import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Tv
import androidx.compose.ui.input.nestedscroll.nestedScroll
import com.nuvio.app.core.ui.FloatingNavigationBar
import com.nuvio.app.core.ui.FloatingNavigationItem
import com.nuvio.app.core.ui.OriginalMobileTheme
import com.nuvio.app.core.ui.rememberNuvioNavBarScrollState
import com.nuvio.app.core.ui.glass.rememberNuvioBackdrop
import com.nuvio.app.core.ui.glass.nuvioBackdropSource
""")
    s = replace(s, """                                if (modernSidebarEnabled) {
                                    ModernSidebarScaffold(""", """                                if (BuildConfig.BRANCH_TARGET == "mobile") {
                                    BranchOriginalMobileScaffold(
                                        navController = navController,
                                        startDestination = startDestination,
                                        currentRoute = currentRoute,
                                        rootRoutes = rootRoutes,
                                        drawerItems = drawerItems,
                                        activeProfileName = activeProfile?.name ?: "",
                                        activeProfileColor = activeProfile?.avatarColorHex ?: "#1E88E5",
                                        activeProfileAvatar = activeProfileAvatarImageUrl,
                                        showProfileSelector = profiles.size > 1,
                                        onSwitchProfile = handleSwitchProfile,
                                        onNavigate = { optimisticRoute = it }
                                    )
                                } else if (modernSidebarEnabled) {
                                    ModernSidebarScaffold(""")
    s = replace(s, "@Composable\nprivate fun LegacySidebarScaffold(", '''@Composable
private fun BranchOriginalMobileScaffold(
    navController: NavHostController,
    startDestination: String,
    currentRoute: String?,
    rootRoutes: Set<String>,
    drawerItems: List<DrawerItem>,
    activeProfileName: String,
    activeProfileColor: String,
    activeProfileAvatar: String?,
    showProfileSelector: Boolean,
    onSwitchProfile: () -> Unit,
    onNavigate: (String) -> Unit
) {
    val primaryRoutes = listOf(Screen.Home.route, Screen.Search.route, Screen.Library.route,
        Screen.LiveTv.route, Screen.Settings.route)
    val primary = primaryRoutes.mapNotNull { route -> drawerItems.firstOrNull { it.route == route } }
    val secondary = drawerItems.filter { it.route !in primaryRoutes }
    val showNavigation = currentRoute in rootRoutes
    val requester = remember { FocusRequester() }
    val navScroll = rememberNuvioNavBarScrollState()
    val backdrop = rememberNuvioBackdrop()
    var destinationsOpen by remember { mutableStateOf(false) }
    LaunchedEffect(currentRoute) { destinationsOpen = false }
    fun choose(route: String) {
        destinationsOpen = false
        navigateToDrawerRoute(navController, currentRoute, route)
        onNavigate(route)
    }
    OriginalMobileTheme {
        Box(Modifier.fillMaxSize()) {
            Box(
                Modifier.fillMaxSize().nuvioBackdropSource(backdrop)
                    .nestedScroll(navScroll.nestedScrollConnection)
                    .then(if (showNavigation) Modifier.padding(bottom = 70.dp) else Modifier)
            ) {
                CompositionLocalProvider(
                    LocalSidebarExpanded provides false,
                    LocalRootContentInset provides 0.dp,
                    LocalContentFocusRequester provides requester
                ) {
                    NuvioNavHost(
                        navController = navController,
                        startDestination = startDestination,
                        hideBuiltInHeaders = false,
                        discoverIsRoot = Screen.Discover.route in rootRoutes
                    )
                }
            }
            if (showNavigation) {
                val items = primary.map { item ->
                    val profile = item.route == Screen.Settings.route
                    FloatingNavigationItem(
                        selected = currentRoute == item.route || (profile && secondary.any { it.route == currentRoute }),
                        onClick = {
                            if (profile && (currentRoute == item.route || secondary.any { it.route == currentRoute })) {
                                destinationsOpen = !destinationsOpen
                            } else choose(item.route)
                        },
                        label = if (profile) "Profile" else item.label,
                        icon = when (item.route) {
                            Screen.Home.route -> Icons.Filled.Home
                            Screen.LiveTv.route -> Icons.Filled.Tv
                            else -> null
                        },
                        drawable = when (item.route) {
                            Screen.Search.route -> R.drawable.branch_original_sidebar_search
                            Screen.Library.route -> R.drawable.branch_original_sidebar_library
                            else -> null
                        },
                        content = if (profile) { _, _ ->
                            ProfileAvatarCircle(
                                name = activeProfileName,
                                colorHex = activeProfileColor,
                                size = 26.dp,
                                avatarImageUrl = activeProfileAvatar
                            )
                        } else null
                    )
                }
                FloatingNavigationBar(
                    items = items,
                    modifier = Modifier.align(Alignment.BottomCenter),
                    scrollState = navScroll,
                    backdrop = backdrop
                )
                // Keep non-reference Branch destinations reachable without changing the five-tab layout.
                Box(Modifier.align(Alignment.BottomEnd).padding(bottom = 72.dp)) {
                    androidx.compose.material3.DropdownMenu(
                        expanded = destinationsOpen,
                        onDismissRequest = { destinationsOpen = false }
                    ) {
                        secondary.forEach { item ->
                            androidx.compose.material3.DropdownMenuItem(
                                text = { androidx.compose.material3.Text(item.label) },
                                onClick = { choose(item.route) }
                            )
                        }
                        if (showProfileSelector) {
                            androidx.compose.material3.DropdownMenuItem(
                                text = { androidx.compose.material3.Text("Switch profile") },
                                onClick = { destinationsOpen = false; onSwitchProfile() }
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun LegacySidebarScaffold(''')
    main.write_text(s, encoding="utf-8")



def restore_mobile_touch(branch: Path):
    # Preserve previously developed mobile touch repairs.
    root = branch
    src = root / "app/src/main/java/com/nuvio/tv"
    helper = src / "ui/components/BranchMobileTap.kt"
    helper.write_text('''package com.nuvio.tv.ui.components

import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.input.pointer.pointerInput
import com.nuvio.tv.BuildConfig

/**
 * Touch fallback for TV-oriented controls on the dedicated phone build.
 * Consumed gestures (including native clicks and scroll gestures) are not
 * handled again. Key handling and existing appearance remain unchanged.
 */
internal fun Modifier.branchMobileTap(
    enabled: Boolean = true,
    onLongClick: (() -> Unit)? = null,
    onClick: () -> Unit
): Modifier {
    if (BuildConfig.BRANCH_TARGET != "mobile" || !enabled) return this
    return composed {
        val click = rememberUpdatedState(onClick)
        val longClick = rememberUpdatedState(onLongClick)
        Modifier.pointerInput(onLongClick != null) {
            detectTapGestures(
                onLongPress = if (onLongClick != null) { { longClick.value?.invoke(); Unit } } else null,
                onTap = { click.value.invoke() }
            )
        }
    }
}
''', encoding="utf-8")

    def patch(file, changes):
        p = src / file
        s = p.read_text(encoding="utf-8")
        assert "import com.nuvio.tv.ui.components.branchMobileTap" not in s, file
        first_import = s.index("\nimport ")
        s = s[:first_import] + "\nimport com.nuvio.tv.ui.components.branchMobileTap" + s[first_import:]
        for old, new, count in changes:
            actual = s.count(old)
            if actual != count:
                raise RuntimeError(f"{file}: expected {count}, found {actual}: {old[:100]!r}")
            s = s.replace(old, new)
        p.write_text(s, encoding="utf-8")
        print(f"Touch fallback applied: {file}")

    patch("ui/screens/account/AuthQrSignInScreen.kt", [
        ("modifier = if (focusMainAction) Modifier.focusRequester(initialFocusRequester) else Modifier,", 
         "modifier = (if (focusMainAction) Modifier.focusRequester(initialFocusRequester) else Modifier).branchMobileTap(enabled = !uiState.isLoading, onClick = onRefreshOrSignOut),", 1),
        ("""modifier = if (!focusEmail && !focusMainAction) {
                    Modifier.focusRequester(initialFocusRequester)
                } else {
                    Modifier
                },""",
         """modifier = (if (!focusEmail && !focusMainAction) {
                    Modifier.focusRequester(initialFocusRequester)
                } else {
                    Modifier
                }).branchMobileTap(onClick = onBackOrContinue),""", 1),
        ("""onClick = submit,
            enabled = canSignIn,
            modifier = Modifier.fillMaxWidth(),""",
         """onClick = submit,
            enabled = canSignIn,
            modifier = Modifier.fillMaxWidth().branchMobileTap(enabled = canSignIn, onClick = submit),""", 1),
        ("""    Button(
        onClick = {
            val target = url ?: return@Button
            openError = runCatching {
                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target)))
            }.isFailure
        },
        enabled = url != null && !uiState.isLoading,
        modifier = Modifier.fillMaxWidth()
    )""",
         """    // This screen is only reached in the dedicated mobile APK. Use a
    // standard phone button so browser authorization is not key-dependent.
    androidx.compose.material3.Button(
        onClick = {
            val target = url
            if (target != null) {
                openError = runCatching {
                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(target)))
                }.isFailure
            }
        },
        enabled = url != null && !uiState.isLoading,
        modifier = Modifier.fillMaxWidth(),
        colors = androidx.compose.material3.ButtonDefaults.buttonColors(
            containerColor = AuthSecondaryButtonBackground,
            contentColor = AuthTextPrimary,
            disabledContainerColor = AuthSecondaryButtonBackground.copy(alpha = 0.45f),
            disabledContentColor = AuthTextSecondary
        )
    )""", 1),
    ])
    patch("ui/screens/settings/CinemaSettingsShell.kt", [
        ("Card(onClick = onClick, modifier = modifier, colors = colors", "Card(onClick = onClick, modifier = modifier.branchMobileTap(onClick = onClick), colors = colors", 1),
        ("onClick = onClick,\n        modifier = modifier,\n        colors = CardDefaults.colors(", "onClick = onClick,\n        modifier = modifier.branchMobileTap(onClick = onClick),\n        colors = CardDefaults.colors(", 1),
    ])
    patch("ui/screens/settings/SettingsDesignSystem.kt", [
        ("onClick = onClick,\n        modifier = appliedModifier\n", "onClick = onClick,\n        modifier = appliedModifier.branchMobileTap(onClick = onClick)\n", 2),
        ("onClick = onClick,\n        enabled = enabled,\n        modifier = modifier,\n", "onClick = onClick,\n        enabled = enabled,\n        modifier = modifier.branchMobileTap(enabled = enabled, onClick = onClick),\n", 1),
        ("onClick = onClick,\n        modifier = modifier.onFocusChanged", "onClick = onClick,\n        modifier = modifier.branchMobileTap(onClick = onClick).onFocusChanged", 1),
    ])
    patch("MainActivity.kt", [
        ("onClick = onClick,\n        modifier = modifier\n            .height(NuvioComponents.tokens.sidebar.itemHeight)", "onClick = onClick,\n        modifier = modifier.branchMobileTap(onClick = onClick)\n            .height(NuvioComponents.tokens.sidebar.itemHeight)", 1),
    ])
    patch("ui/screens/detail/HeroSection.kt", [
        ("modifier = modifier\n            .then(if (cinema) Modifier.height(33.dp).buttonBlur", "modifier = modifier.branchMobileTap(enabled = enabled, onLongClick = onLongPress, onClick = onClick)\n            .then(if (cinema) Modifier.height(33.dp).buttonBlur", 1),
        ("modifier = Modifier\n            .then(if (focusRequester != null) Modifier.focusRequester(focusRequester) else Modifier)\n            .size(if (cinema) 33.dp else NuvioTheme.spacing.xxxl)", "modifier = Modifier.branchMobileTap(enabled = enabled, onLongClick = onLongPress, onClick = onClick)\n            .then(if (focusRequester != null) Modifier.focusRequester(focusRequester) else Modifier)\n            .size(if (cinema) 33.dp else NuvioTheme.spacing.xxxl)", 1),
    ])
    patch("ui/screens/player/CinemaPlayerControls.kt", [
        ("interactionSource = interactions,\n        modifier = modifier\n            .height(33.dp).widthIn", "interactionSource = interactions,\n        modifier = modifier.branchMobileTap(onLongClick = onLongClick, onClick = onClick)\n            .height(33.dp).widthIn", 1),
    ])
    print("Existing mobile UI touch repair complete; TV modifier is a no-op.")

    src = root / "app/src/main/java/com/nuvio/tv"
    res = root / "app/src/main/res"

    def change(p, old, new):
        s = p.read_text(encoding="utf-8")
        assert s.count(old) == 1, (str(p), old[:100], s.count(old))
        p.write_text(s.replace(old, new, 1), encoding="utf-8")

    def add_touch_import(p):
        s = p.read_text(encoding="utf-8")
        if "import com.nuvio.tv.ui.components.branchMobileTap\n" not in s:
            i = s.index("\nimport ")
            p.write_text(s[:i] + "\nimport com.nuvio.tv.ui.components.branchMobileTap" + s[i:], encoding="utf-8")

    p = src / "ui/screens/stream/StreamScreen.kt"
    add_touch_import(p)
    change(p, "streams = uiState.filteredStreams,\n                    availableAddons", "streams = uiState.filteredStreams,\n                    allStreams = uiState.allStreams,\n                    availableAddons")
    change(p, "streams: List<Stream>,\n    availableAddons: List<String>,", "streams: List<Stream>,\n    allStreams: List<Stream>,\n    availableAddons: List<String>,")
    change(p, "    var enter by remember { mutableStateOf(false) }\n    var firstStreamFocusRequestId", '''    val isMobile = com.nuvio.tv.BuildConfig.BRANCH_TARGET == "mobile"
    var streamQuery by rememberSaveable { mutableStateOf("") }
    val searching = isMobile && streamQuery.isNotBlank()
    val displayedStreams = remember(streams, allStreams, selectedAddonFilter, streamQuery, isMobile) {
        if (!isMobile || streamQuery.isBlank()) streams
        else {
            val terms = streamQuery.trim().split(Regex("\\\\s+"))
            allStreams.filter { stream ->
                val searchable = listOfNotNull(
                    stream.name, stream.title, stream.description, stream.addonName,
                    stream.pluginSourceName, stream.quality, stream.badges.joinToString(" ") { it.name }
                ).joinToString(" ")
                (selectedAddonFilter == null || stream.addonGroupName == selectedAddonFilter) &&
                    terms.all { searchable.contains(it, ignoreCase = true) }
            }
        }
    }
    var enter by remember { mutableStateOf(false) }
    var firstStreamFocusRequestId''')
    change(p, "val firstStreamKey = streams.firstOrNull()?.stableKey(0)", "val firstStreamKey = if (isMobile) null else streams.firstOrNull()?.stableKey(0)")
    change(p, "    LaunchedEffect(shouldRestoreFocusedStream) {\n        if (shouldRestoreFocusedStream) {\n            userMovedFromFirstResult = true", """    LaunchedEffect(shouldRestoreFocusedStream) {
        if (shouldRestoreFocusedStream && isMobile) onRestoreFocusedStreamHandled()
        if (shouldRestoreFocusedStream) {
            userMovedFromFirstResult = true""")
    change(p, "                // Addon filter chips\n", '''                if (isMobile) {
                    androidx.compose.material3.OutlinedTextField(
                        value = streamQuery,
                        onValueChange = { streamQuery = it },
                        modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp),
                        singleLine = true,
                        label = { androidx.compose.material3.Text(stringResource(R.string.branch_stream_search)) },
                        trailingIcon = {
                            if (streamQuery.isNotEmpty()) {
                                androidx.compose.material3.TextButton(onClick = { streamQuery = "" }) {
                                    androidx.compose.material3.Text(stringResource(R.string.branch_stream_search_clear))
                                }
                            }
                        },
                        colors = androidx.compose.material3.OutlinedTextFieldDefaults.colors(
                            focusedTextColor = NuvioTheme.colors.TextPrimary,
                            unfocusedTextColor = NuvioTheme.colors.TextPrimary,
                            focusedBorderColor = Color(0xFF68E6B5),
                            unfocusedBorderColor = NuvioTheme.colors.Border,
                            focusedLabelColor = Color(0xFF68E6B5),
                            unfocusedLabelColor = NuvioTheme.colors.TextPrimary,
                            cursorColor = Color(0xFF68E6B5)
                        )
                    )
                }

                // Addon filter chips
''')
    change(p, """                        sharedStream == null && streams.isEmpty() -> {
                            EmptyState()
                        }""", """                        sharedStream == null && displayedStreams.isEmpty() -> {
                            if (searching && allStreams.isNotEmpty()) {
                                Text(stringResource(R.string.branch_stream_search_empty), color = NuvioTheme.colors.TextPrimary)
                            } else EmptyState()
                        }""")
    change(p, "                            StreamsList(\n                                streams = streams,", "                            StreamsList(\n                                streams = displayedStreams,")
    change(p, "shouldRestoreFocusedStream = shouldRestoreFocusedStream,\n                                onRestoreFocusedStreamHandled", "shouldRestoreFocusedStream = shouldRestoreFocusedStream && !isMobile,\n                                onRestoreFocusedStreamHandled")
    change(p, "                                onExpandStreams = onExpandStreams\n", "                                onExpandStreams = { if (!searching) onExpandStreams() }\n")
    change(p, "        onClick = onClick,\n        modifier = Modifier\n            .fillMaxWidth()\n            .then(if (focusRequester", "        onClick = onClick,\n        modifier = Modifier\n            .fillMaxWidth()\n            .branchMobileTap(onClick = onClick)\n            .then(if (focusRequester")
    p = src / "ui/screens/player/PlayerScreen.kt"
    add_touch_import(p)
    change(p, "        onLongClick = onLongClick,\n        enabled = enabled,\n        modifier = Modifier\n            .size(NuvioTheme.spacing.xxxl)", """        onLongClick = onLongClick,
        enabled = enabled,
        modifier = Modifier
            .size(if (com.nuvio.tv.BuildConfig.BRANCH_TARGET == "mobile") 48.dp else NuvioTheme.spacing.xxxl)
            .branchMobileTap(enabled = enabled, onLongClick = onLongClick, onClick = onClick)""")
    for folder, strings in {
        "values": ("Search streams", "Clear", "No matching streams"),
        "values-hi": ("स्ट्रीम खोजें", "हटाएँ", "कोई मिलती-जुलती स्ट्रीम नहीं मिली"),
        "values-mr": ("स्ट्रीम शोधा", "काढा", "जुळणारी स्ट्रीम सापडली नाही"),
    }.items():
        d = res / folder
        d.mkdir(parents=True, exist_ok=True)
        f = d / "branch_stream_search.xml"
        assert not f.exists(), str(f)
        keys = ["branch_stream_search", "branch_stream_search_clear", "branch_stream_search_empty"]
        f.write_text('<resources>\n' + ''.join(f'    <string name="{key}">{value}</string>\n' for key, value in zip(keys, strings)) + '</resources>\n', encoding="utf-8")
    print("Mobile stream search and player touch patch applied.")

    src = root / "app/src/main/java/com/nuvio/tv"
    res = root / "app/src/main/res"

    def change(p, old, new):
        s = p.read_text(encoding="utf-8")
        assert s.count(old) == 1, (str(p), old[:100], s.count(old))
        p.write_text(s.replace(old, new, 1), encoding="utf-8")

    def add_touch_import(p):
        s = p.read_text(encoding="utf-8")
        if "import com.nuvio.tv.ui.components.branchMobileTap\n" not in s:
            i = s.index("\nimport ")
            p.write_text(s[:i] + "\nimport com.nuvio.tv.ui.components.branchMobileTap" + s[i:], encoding="utf-8")

    # Use native touch and IME semantics in the existing account form on phones.
    p = src / "ui/screens/account/InputField.kt"
    change(p, "    val textFieldFocusRequester = remember { FocusRequester() }", '''    if (com.nuvio.tv.BuildConfig.BRANCH_TARGET == "mobile") {
        val focusManager = androidx.compose.ui.platform.LocalFocusManager.current
        val keyboard = LocalSoftwareKeyboardController.current
        androidx.compose.material3.OutlinedTextField(
            value = value,
            onValueChange = onValueChange,
            modifier = modifier.fillMaxWidth(),
            singleLine = true,
            label = { androidx.compose.material3.Text(placeholder) },
            shape = RoundedCornerShape(NuvioTheme.radii.md),
            keyboardOptions = KeyboardOptions(keyboardType = keyboardType, imeAction = imeAction),
            keyboardActions = KeyboardActions(
                onDone = { onImeAction(); keyboard?.hide() },
                onNext = { onImeAction(); focusManager.moveFocus(androidx.compose.ui.focus.FocusDirection.Next) }
            ),
            visualTransformation = if (isPassword) PasswordVisualTransformation() else androidx.compose.ui.text.input.VisualTransformation.None,
            colors = androidx.compose.material3.OutlinedTextFieldDefaults.colors(
                focusedTextColor = NuvioTheme.colors.TextPrimary,
                unfocusedTextColor = NuvioTheme.colors.TextPrimary,
                focusedBorderColor = Color(0xFF68E6B5),
                unfocusedBorderColor = NuvioTheme.colors.Border,
                focusedLabelColor = Color(0xFF68E6B5),
                unfocusedLabelColor = NuvioTheme.colors.TextSecondary,
                cursorColor = Color(0xFF68E6B5)
            )
        )
        return
    }
    val textFieldFocusRequester = remember { FocusRequester() }''')
    p = src / "ui/screens/account/AuthQrSignInScreen.kt"
    change(p, 'var password by rememberSaveable { mutableStateOf("") }', 'var password by remember { mutableStateOf("") }')
    p = src / "ui/screens/account/AccountSettingsContent.kt"
    for part in ("title", "subtitle"):
        change(p, f"if (viewModel.usesEmailPasswordLogin) R.string.account_signin_email_{part} else R.string.account_signin_qr_{part}",
            f'''when {{
                                    viewModel.usesEmailPasswordLogin -> R.string.account_signin_email_{part}
                                    com.nuvio.tv.BuildConfig.BRANCH_TARGET == "mobile" -> R.string.branch_mobile_signin_{part}
                                    else -> R.string.account_signin_qr_{part}
                                }}''')
    # Preserve the existing format-specific installers and validation. Make their controls tappable.
    p = src / "ui/screens/addon/AddonManagerScreen.kt"
    add_touch_import(p)
    change(p, '''onClick = { isEditing = true },
                                    modifier = Modifier
                                        .weight(1f)''', '''onClick = { isEditing = true },
                                    modifier = Modifier
                                        .weight(1f)
                                        .branchMobileTap(onClick = { isEditing = true })''')
    change(p, '''enabled = !uiState.isInstalling,
                                    modifier = Modifier
                                        .focusRequester(installButtonFocusRequester)''', '''enabled = !uiState.isInstalling,
                                    modifier = Modifier
                                        .branchMobileTap(enabled = !uiState.isInstalling, onClick = {
                                            viewModel.installAddon()
                                            isEditing = false
                                            keyboardController?.hide()
                                            runCatching { installButtonFocusRequester.requestFocus() }
                                        })
                                        .focusRequester(installButtonFocusRequester)''')
    p = src / "ui/screens/plugin/PluginScreen.kt"
    add_touch_import(p)
    change(p, '''onClick = { isEditing = true },
                    modifier = Modifier.weight(1f),''', '''onClick = { isEditing = true },
                    modifier = Modifier.weight(1f).branchMobileTap(onClick = { isEditing = true }),''')
    change(p, '''enabled = !isLoading && url.isNotBlank(),
                    modifier = Modifier
                        .focusRequester(submitFocusRequester)''', '''enabled = !isLoading && url.isNotBlank(),
                    modifier = Modifier
                        .branchMobileTap(enabled = !isLoading && url.isNotBlank(), onClick = {
                            onConfirm()
                            isEditing = false
                            keyboardController?.hide()
                            runCatching { submitFocusRequester.requestFocus() }
                        })
                        .focusRequester(submitFocusRequester)''')
    for folder, strings in {
        "values": ("Sign in", "Sign in securely on this phone"),
        "values-hi": ("लॉगिन करें", "इसी मोबाइल में सुरक्षित लॉगिन करें"),
        "values-mr": ("लॉगिन करा", "याच मोबाइलवर सुरक्षित लॉगिन करा"),
    }.items():
        d = res / folder
        d.mkdir(parents=True, exist_ok=True)
        f = d / "branch_mobile_signin.xml"
        assert not f.exists()
        f.write_text(f'<resources>\n    <string name="branch_mobile_signin_title">{strings[0]}</string>\n    <string name="branch_mobile_signin_subtitle">{strings[1]}</string>\n</resources>\n', encoding="utf-8")
    print("Native mobile account inputs, account labels and source installer touch controls prepared.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--branch-source", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    apply_foundation(args.branch_source, args.reference)
    port_search_input(args.branch_source / "app/src/main/java/com/nuvio/tv/ui/screens/search/SearchScreen.kt")
    port_navigation(args.branch_source, args.reference)
    restore_mobile_touch(args.branch_source)
    print("Original visual foundation, search input and upstream floating navigation applied. Other screens remain; not final.")

if __name__ == "__main__":
    main()
