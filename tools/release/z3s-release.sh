#!/usr/bin/env bash
# Publish only the z3s installer and restore package from this workflow run.
set -euo pipefail
shopt -s nullglob
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
tag="v$VERSION"
repo="$GITHUB_REPOSITORY"
dirs=(packages/jesvi-ios-z3s-"$GITHUB_RUN_ID"-*)
(( ${#dirs[@]} > 0 ))
dir=$(printf '%s\n' "${dirs[@]}" | sort -V | tail -1)
artifact=$(gh api "repos/$repo/actions/runs/$GITHUB_RUN_ID/artifacts?name=${dir##*/}" --jq '.artifacts[0].id')
[[ "$artifact" =~ ^[0-9]+$ ]]
url="$GITHUB_SERVER_URL/$repo/actions/runs/$GITHUB_RUN_ID/artifacts/$artifact"
cd "$dir"
installers=(Jesvi-iOS_"${VERSION}"_????????_fresh_z3s.zip)
restores=(Jesvi-iOS-Restore_"${VERSION}"_????????_z3s.zip)
(( ${#installers[@]} == 1 && ${#restores[@]} == 1 ))
rom=${installers[0]}
restore=${restores[0]}
mkdir assets
verify() {
  local zip=$1 action=$2 mode=$3 hash
  hash=$(sha256sum "$zip" | cut -d' ' -f1)
  [[ "$hash" == "$(awk 'NR == 1 {print $1}' "$zip.sha256")" ]]
  jq -e --arg sha "$GITHUB_SHA" --arg hash "$hash" --arg action "$action" --arg mode "$mode" '
      .source_commit == $sha and .source_dirty == false and .device == "z3s" and
      .action == $action and .mode == $mode and .writes_enabled == true and
      .zip_sha256 == $hash' "$zip.build.json" >/dev/null
  printf '%s  %s\n' "$hash" "$zip" >> assets/SHA256SUMS
}
verify "$rom" install fresh
verify "$restore" restore restore
cp "$restore" assets/
cat > notes.md <<EOF
Jesvi iOS $tag for **Galaxy S20 Ultra SM-G988B (z3s)**.

**Back up your files off the phone. Both the fresh installer and Restore erase user data.**
Restore prepares the Android partition layout. It does not install Android or recover data.

## Changes

- The Wi-Fi scan worker sleeps between radio checks. While disconnected with the screen off, it can reuse matching passive results for up to 30 seconds. Named scans still run live.
- The governor reduces CPU boosts at 40°C battery temperature. At 42°C it also limits GPU and memory clocks. These limits ease as the battery cools.
- The z3s image leaves out the launch entry for the repeatedly crashing wallpaper gallery service. The still wallpaper picker remains in Settings → Tweaks.
- Tweaks shows device readings captured when the page opens. Settings skips Cask3 table animations to reduce the risk of crashes during navigation. Other apps can still use Cask3.

## Known issues

Calls and SMS had no service in earlier testing. This release has no cellular fix. Do not rely on this ROM for emergency calls. System sleep remains limited. Battery life, heat, Wi-Fi reconnection, Settings stability and frame pacing need device verification. The lock-screen wallpaper gallery remains disabled.

## Download

[Full Actions package]($url) (GitHub sign-in, retained for 90 days). Extract it once to find **$rom** and **$restore**.
EOF
# The raw installer exceeds GitHub's 2 GiB per-asset limit. Preserve it byte for byte.
bundle="Jesvi-iOS-$tag-z3s-extract-first.zip"
zip -q -6 "$bundle" "$rom"
unzip -p "$bundle" "$rom" | cmp - "$rom"
if (( $(stat -c %s "$bundle") < 2147483648 )); then
  mv "$bundle" assets/
  echo "For the permanent download, extract **$bundle** once and use **$rom** in recovery." >> notes.md
else
  split -b 1900M -d -a 3 --numeric-suffixes=1 "$bundle" "assets/$bundle."
  cat assets/"$bundle".* | cmp - "$bundle"
  echo "For the permanent download, keep all parts together and open **$bundle.001** with 7-Zip to extract **$rom**." >> notes.md
fi
(cd assets && sha256sum "$bundle"* >> SHA256SUMS)
cat >> notes.md <<EOF

Flash only the extracted installer ZIP, never the outer archive or its parts. Verify the installer against **SHA256SUMS**.

[Install guide]($GITHUB_SERVER_URL/$repo/blob/$GITHUB_SHA/docs/release/install.md) · [Android restore guide]($GITHUB_SERVER_URL/$repo/blob/$GITHUB_SHA/docs/release/rollback.md)
EOF
gh release create "$tag" -R "$repo" --target "$GITHUB_SHA" --draft \
  --title "Jesvi iOS $tag · Galaxy S20 Ultra" --notes-file notes.md assets/*
gh release edit "$tag" -R "$repo" --draft=false --latest
