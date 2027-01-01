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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--branch-source", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    apply_foundation(args.branch_source, args.reference)
    port_search_input(args.branch_source / "app/src/main/java/com/nuvio/tv/ui/screens/search/SearchScreen.kt")
    port_navigation(args.branch_source, args.reference)
    print("Original visual foundation, search input and upstream floating navigation applied. Other screens remain; not final.")

if __name__ == "__main__":
    main()
