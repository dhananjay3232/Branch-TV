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
    for filename in ("Tokens.kt", "ThemeColors.kt"):
        shutil.copyfile(upstream / filename, target / filename)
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
    # Preserve upstream license and attribution in the reconstructed source.
    notices = branch / "app/src/main/assets/licenses"
    notices.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(reference / "LICENSE", notices / "NuvioMobile-Enhanced-GPL-3.0.txt")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--branch-source", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    apply_foundation(args.branch_source, args.reference)
    port_search_input(args.branch_source / "app/src/main/java/com/nuvio/tv/ui/screens/search/SearchScreen.kt")
    print("Original mobile visual tokens, fonts and search input applied. Other screens remain to be ported; not final.")

if __name__ == "__main__":
    main()
